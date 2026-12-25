import datetime
import io
import zipfile
from pathlib import Path

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import User
from cases.models import HistoryEntry
from documents import checks, pdf, workflow
from documents.generation import GenerationError, generate
from documents.models import Document, GeneratedFile, Template

from .factories import PERSONAL_RECORD_BODY, add_template, make_case, personal_record, staff, translator
from .office import para

pytestmark = pytest.mark.django_db


@pytest.fixture
def approved(tmp_path):
    document = personal_record(make_case())
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, translator())
    return document


@pytest.fixture
def no_libreoffice(monkeypatch):
    monkeypatch.setattr(pdf, "available", lambda: False)


@pytest.fixture
def fake_libreoffice(monkeypatch):
    def convert(src, outdir):
        made = Path(outdir) / (Path(src).stem + ".pdf")
        made.write_bytes(b"%PDF-1.7 fake")
        return made

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", convert)


def document_text(generated):
    with generated.office_file.open("rb") as handle, zipfile.ZipFile(handle) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_generates_the_office_file_from_the_record(approved, no_libreoffice):
    user = staff()

    generated = generate(approved, user)

    text = document_text(generated)
    assert "Name: TEST PERSON ONE" in text
    assert "<w:t>2003</w:t>" in text and "<w:t>05</w:t>" in text
    assert "TEST PERSON TWO" in text and "FATHER" in text and "1969/Y 02/M 11/D" in text
    assert "Test University" in text and "2022 / Y 03/M" in text
    assert "{{" not in text
    assert generated.office_file.name == f"generated/{approved.student_id}/{approved.pk}/personal-record-{approved.pk}.docx"
    assert (generated.created_by, generated.template) == (user, approved.variant.templates.first())
    assert approved.state == "generated"


def test_without_libreoffice_the_pdf_is_skipped_and_said_so(approved, no_libreoffice):
    generated = generate(approved, staff())

    assert not generated.pdf_file
    assert "skipped" in generated.pdf_note


def test_with_libreoffice_the_pdf_is_stored_too(approved, fake_libreoffice):
    generated = generate(approved, staff())

    assert generated.pdf_file.name.endswith(f"personal-record-{approved.pk}.pdf")
    assert generated.pdf_file.read() == b"%PDF-1.7 fake"
    assert generated.pdf_note == ""


def test_a_failed_conversion_still_keeps_the_office_file(approved, monkeypatch):
    def fail(src, outdir):
        raise pdf.ConversionError("no")

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", fail)

    generated = generate(approved, staff())

    assert generated.pk and not generated.pdf_file
    assert "could not be made" in generated.pdf_note


def test_the_newest_template_is_used(approved, no_libreoffice, tmp_path):
    add_template(approved.variant, tmp_path, para("Version two: {{applicant_name}}"))

    generated = generate(approved, staff())

    assert generated.template.version == 2
    assert "Version two: TEST PERSON ONE" in document_text(generated)


def test_a_document_that_is_not_approved_is_refused(approved, no_libreoffice):
    workflow.send_back(approved, approved.approved_by)

    with pytest.raises(GenerationError, match="Only an approved document"):
        generate(approved, staff())


def test_a_blocking_check_stops_generation(approved, no_libreoffice):
    approved.student.people.update(is_sponsor=False)

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == ["The case must have exactly one sponsor; it has 0."]
    assert approved.generated_files.count() == 0


def test_no_template_is_refused(no_libreoffice):
    document = personal_record(make_case())
    workflow.approve(document, translator())

    with pytest.raises(GenerationError, match="no template yet"):
        generate(document, staff())


def test_a_warning_does_not_stop_generation(approved, no_libreoffice):
    student = approved.student
    student.passport_expiry_date = timezone.localdate() + datetime.timedelta(days=30)
    student.save()
    assert [r.code for r in checks.run(approved)] == ["passport_expiry"]

    assert generate(approved, staff()).pk


# --- the approval the file is made under ---

NO_APPROVER = (
    "This document has no approving translator. "
    "A translator has to send it back and approve it again."
)
NO_PRINTED_NAME = (
    "The translator who approved this document has no printed name. "
    "An administrator sets the name on the translator's account."
)


def test_an_approval_without_an_approver_is_refused(approved, no_libreoffice):
    Document.objects.filter(pk=approved.pk).update(approved_by=None)
    approved.refresh_from_db()

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == [NO_APPROVER]
    assert approved.generated_files.count() == 0


def test_an_approver_without_a_printed_name_is_refused(approved, no_libreoffice):
    User.objects.filter(pk=approved.approved_by_id).update(printed_name="  ")
    approved.refresh_from_db()

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == [NO_PRINTED_NAME]
    assert approved.generated_files.count() == 0


def test_a_field_list_that_is_not_valid_is_a_message(approved, no_libreoffice):
    variant = approved.variant
    variant.field_list = [{"label": "A field with no name"}]
    variant.save()  # as a script or the shell would, without clean()

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == [
        "This form's field list is not valid. An administrator has to correct it."
    ]


def stored_files(document):
    """The names of the files in the document's folder of generated files."""
    folder = Path(settings.MEDIA_ROOT) / "generated" / str(document.student_id) / str(document.pk)
    return sorted(path.name for path in folder.rglob("*") if path.is_file())


def withdraw_approval(document):
    """What a change on the case record does, from another request."""
    workflow.reopen(Document.objects.get(pk=document.pk))


def assert_nothing_was_kept(document):
    assert GeneratedFile.objects.filter(document=document).count() == 0
    assert document.current_file() is None
    assert stored_files(document) == []


def test_an_approval_withdrawn_while_the_file_is_made_keeps_nothing(approved, monkeypatch):
    def available():
        withdraw_approval(approved)
        return False

    monkeypatch.setattr(pdf, "available", available)

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == [
        "The document changed while the file was being made, so no file was kept. "
        "It has to be approved again."
    ]
    assert_nothing_was_kept(approved)
    assert approved.status == "entered"


def test_an_approval_withdrawn_during_the_conversion_removes_the_pdf_too(approved, monkeypatch):
    def convert(src, outdir):
        withdraw_approval(approved)
        made = Path(outdir) / (Path(src).stem + ".pdf")
        made.write_bytes(b"%PDF-1.7 fake")
        return made

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", convert)

    with pytest.raises(GenerationError, match="changed while the file was being made"):
        generate(approved, staff())

    assert_nothing_was_kept(approved)


def test_a_new_approval_made_meanwhile_is_not_the_one_the_file_was_made_under(approved, monkeypatch):
    other = User.objects.create(
        email="translator.two@school.test", role="translator", printed_name="TEST TRANSLATOR TWO"
    )

    def available():
        fresh = Document.objects.get(pk=approved.pk)
        workflow.send_back(fresh, fresh.approved_by)
        workflow.approve(fresh, other)
        return False

    monkeypatch.setattr(pdf, "available", available)

    with pytest.raises(GenerationError, match="changed while the file was being made"):
        generate(approved, staff())

    assert_nothing_was_kept(approved)


def test_an_unexpected_failure_leaves_no_file_behind(approved, monkeypatch):
    def explode(src, outdir):
        raise RuntimeError("made up")

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", explode)

    with pytest.raises(RuntimeError):
        generate(approved, staff())

    assert_nothing_was_kept(approved)


def test_a_refusal_after_an_earlier_success_leaves_the_earlier_file_current(approved, no_libreoffice):
    user = staff()
    first = generate(approved, user)
    kept = stored_files(approved)
    approved.student.people.update(is_sponsor=False)

    with pytest.raises(GenerationError, match="exactly one sponsor"):
        generate(approved, user)

    first.refresh_from_db()
    assert first.out_of_date is False
    assert list(approved.generated_files.all()) == [first]
    assert approved.current_file() == first
    assert stored_files(approved) == kept == [f"personal-record-{approved.pk}.docx"]
    assert "Name: TEST PERSON ONE" in document_text(first)


# --- a template that cannot be read ---

UNREADABLE = "This document's template file cannot be read. An administrator has to upload it again."


def assert_the_template_cannot_be_read(document):
    with pytest.raises(GenerationError) as error:
        generate(document, staff())

    assert error.value.messages == [UNREADABLE]
    assert error.value.__cause__ is None and error.value.__suppress_context__
    assert_nothing_was_kept(document)


def unchecked_template(document, content):
    """A template stored as a script or the shell would, without clean()."""
    Template.objects.create(variant=document.variant, file=SimpleUploadedFile("template.docx", content))


def test_a_template_missing_from_storage_is_a_message(approved, no_libreoffice):
    stored = approved.variant.templates.first().file
    stored.storage.delete(stored.name)

    assert_the_template_cannot_be_read(approved)


def test_a_template_that_is_not_an_office_file_is_a_message(approved, no_libreoffice):
    unchecked_template(approved, b"made up bytes, not a zip")

    assert_the_template_cannot_be_read(approved)


def test_a_template_with_a_part_that_is_not_text_is_a_message(approved, no_libreoffice):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("word/document.xml", b"\xff\xfe not UTF-8")
    unchecked_template(approved, packed.getvalue())

    assert_the_template_cannot_be_read(approved)


# --- something recorded with the file ---


def test_on_saved_is_called_once_with_the_saved_row(approved, no_libreoffice):
    seen = []

    def on_saved(generated):
        seen.append((generated, generated.pk, GeneratedFile.objects.filter(pk=generated.pk).exists()))

    generated = generate(approved, staff(), on_saved=on_saved)

    assert seen == [(generated, generated.pk, True)]
    assert generated.pk is not None


class MadeUpFailure(Exception):
    pass


def failing(generated):
    raise MadeUpFailure("made up")


def test_a_failure_in_on_saved_keeps_nothing(approved, fake_libreoffice):
    with pytest.raises(MadeUpFailure) as error:
        generate(approved, staff(), on_saved=failing)

    assert str(error.value) == "made up"
    assert_nothing_was_kept(approved)


def test_a_failure_in_on_saved_leaves_the_earlier_file_current(approved, fake_libreoffice):
    user = staff()
    first = generate(approved, user)
    kept = stored_files(approved)

    with pytest.raises(MadeUpFailure):
        generate(approved, user, on_saved=failing)

    first.refresh_from_db()
    assert first.out_of_date is False
    assert list(approved.generated_files.all()) == [first]
    assert approved.current_file() == first
    assert stored_files(approved) == kept


def test_generating_again_leaves_one_current_file(approved, no_libreoffice):
    user = staff()

    first = generate(approved, user)
    second = generate(approved, user)

    first.refresh_from_db()
    assert first.out_of_date is True
    assert list(approved.generated_files.filter(out_of_date=False)) == [second]
    assert approved.current_file() == second
    assert approved.state == "generated"


# --- rows the template has no room for ---


def add_education(student, count):
    for number in range(1, count + 1):
        HistoryEntry.objects.create(
            student=student, kind="education", place_name=f"Test School {number}",
            start_date=datetime.date(2022, number, 1), end_date=datetime.date(2022, number + 1, 1),
        )


def numbered(group, rows, field="place_name"):
    return "".join(para(f"{{{{{group}.{number}.{field}}}}}") for number in range(1, rows + 1))


def test_more_rows_than_the_template_numbers_are_refused(no_libreoffice, tmp_path):
    student = make_case()
    add_education(student, 2)  # four with the two of the made-up case
    document = personal_record(student)
    add_template(document.variant, tmp_path, numbered("education", 3))
    workflow.approve(document, translator())

    with pytest.raises(GenerationError) as error:
        generate(document, staff())

    assert error.value.messages == [
        "There are more rows than the template has room for: education. "
        "An administrator has to upload a template with more rows."
    ]
    assert_nothing_was_kept(document)


def test_as_many_rows_as_the_template_numbers_are_printed(no_libreoffice, tmp_path):
    student = make_case()
    add_education(student, 1)
    document = personal_record(student)
    add_template(document.variant, tmp_path, numbered("education", 3))
    workflow.approve(document, translator())

    text = document_text(generate(document, staff()))

    assert "Test High School" in text and "Test University" in text and "Test School 1" in text


def test_blank_rows_past_the_numbered_ones_are_not_refused(no_libreoffice, tmp_path):
    # The form always prints two lines for past entries into Japan. This
    # applicant has none, so the second line holds nothing to leave out.
    document = personal_record(make_case())
    add_template(document.variant, tmp_path, para("{{applicant_name}}") + numbered("japan_entries", 1))
    workflow.approve(document, translator())

    assert generate(document, staff()).pk


# --- numbered rows that are not consistent ---
# add_template stores the file as a script or the shell would, without clean().

INCONSISTENT_ROWS = (
    "This template's numbered rows are not consistent. "
    "An administrator has to upload a corrected template."
)
GAP = para("{{education.1.place_name}}") + para("{{education.3.place_name}}")
UNEVEN = para("{{education.1.place_name}} {{education.1.end_text}}") + para("{{education.2.place_name}}")


@pytest.mark.parametrize("body", [GAP, UNEVEN])
def test_numbered_rows_that_are_not_consistent_are_refused(no_libreoffice, tmp_path, body):
    # Two education rows: GAP has no row 2, UNEVEN would print row 2 without its end.
    document = personal_record(make_case())
    add_template(document.variant, tmp_path, body)
    workflow.approve(document, translator())

    with pytest.raises(GenerationError) as error:
        generate(document, staff())

    assert error.value.messages == [INCONSISTENT_ROWS]
    assert_nothing_was_kept(document)


def test_a_skipped_row_past_the_last_filled_one_is_refused_all_the_same(no_libreoffice, tmp_path):
    student = make_case()
    student.history.filter(place_name="Test University").delete()
    document = personal_record(student)
    add_template(document.variant, tmp_path, GAP)
    workflow.approve(document, translator())

    with pytest.raises(GenerationError) as error:
        generate(document, staff())

    assert error.value.messages == [INCONSISTENT_ROWS]
    assert_nothing_was_kept(document)


def test_a_repeating_row_has_room_for_every_row(no_libreoffice, tmp_path):
    student = make_case()
    add_education(student, 2)
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, translator())

    text = document_text(generate(document, staff()))

    assert "Test School 1" in text and "Test School 2" in text


# --- the stored name ---


def test_stored_names_hold_no_name_of_a_person_or_of_the_upload(fake_libreoffice, tmp_path):
    document = personal_record(make_case())
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY, name="Test Person Nine form.DOCX")
    workflow.approve(document, translator())

    generated = generate(document, staff())

    folder = f"generated/{document.student_id}/{document.pk}"
    assert generated.office_file.name == f"{folder}/personal-record-{document.pk}.docx"
    assert generated.pdf_file.name == f"{folder}/personal-record-{document.pk}.pdf"
    assert stored_files(document) == [
        f"personal-record-{document.pk}.docx", f"personal-record-{document.pk}.pdf"
    ]
