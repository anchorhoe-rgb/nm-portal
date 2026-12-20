import datetime
import zipfile
from pathlib import Path

import pytest
from django.conf import settings

from accounts.models import User
from cases.models import HistoryEntry
from documents import pdf, workflow
from documents.generation import GenerationError, generate
from documents.models import Document, GeneratedFile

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


# --- the approval the file is made under ---


def test_an_approval_without_an_approver_is_refused(approved, no_libreoffice):
    Document.objects.filter(pk=approved.pk).update(approved_by=None)
    approved.refresh_from_db()

    with pytest.raises(GenerationError, match="no translator with a printed name"):
        generate(approved, staff())
    assert approved.generated_files.count() == 0


def test_an_approver_without_a_printed_name_is_refused(approved, no_libreoffice):
    User.objects.filter(pk=approved.approved_by_id).update(printed_name="  ")
    approved.refresh_from_db()

    with pytest.raises(GenerationError, match="no translator with a printed name"):
        generate(approved, staff())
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
