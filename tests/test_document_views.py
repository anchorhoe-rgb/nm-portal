import datetime
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models.fields.files import FieldFile
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from cases.models import Application, HistoryEntry, Person, School
from documents import display, pdf, workflow
from documents.forms import SchoolFormStartForm
from documents.models import Document, DocumentType, GeneratedFile, Variant

from .factories import (
    PERSONAL_RECORD_BODY,
    add_template,
    make_case,
    personal_record,
    personal_record_variant,
    staff,
    translator,
)

pytestmark = pytest.mark.django_db

CHANGED_SINCE_OPENED = b"This document changed since you opened it. Review it again."
DO_NOT_FIT = b"The values stored for this document do not fit its field list."


@pytest.fixture(autouse=True)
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


@pytest.fixture
def student():
    return make_case()


@pytest.fixture
def as_staff(client):
    user = staff()
    client.force_login(user)
    return client


@pytest.fixture
def as_translator(client):
    user = translator()
    client.force_login(user)
    return client


def last_log():
    return AuditLog.objects.first()


def detail_url(document):
    return reverse("documents:detail", args=[document.pk])


def seen_on_page(client, document):
    """What the review screen puts in its Approve form."""
    found = re.search(rb'name="seen" value="([0-9a-f]{64})"', client.get(detail_url(document)).content)
    assert found, "the review screen has no Approve form"
    return found.group(1).decode()


def approve(client, document, **extra):
    """Open the review screen, then press Approve on what it showed."""
    data = {"seen": seen_on_page(client, document)}
    return client.post(reverse("documents:approve", args=[document.pk]), data, **extra)


def approved_with_template(student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, User.objects.filter(role="translator").first() or translator())
    return document


def stored_files(document):
    """The names of the files in the document's folder of generated files."""
    folder = Path(settings.MEDIA_ROOT) / "generated" / str(document.student_id) / str(document.pk)
    return sorted(path.name for path in folder.rglob("*") if path.is_file())


def failing_record(*args, **kwargs):
    raise RuntimeError("made up: the audit row failed")


def test_every_screen_requires_sign_in(client, student):
    document = personal_record(student)

    for url in [
        reverse("documents:start_school_form", args=[student.pk]),
        reverse("documents:detail", args=[document.pk]),
        reverse("documents:approval_queue"),
        reverse("documents:download", args=[1, "office"]),
    ]:
        response = client.get(url)
        assert response.status_code == 302
        assert response["Location"].startswith("/accounts/google/login/")
    for name in ["approve", "send_back", "generate"]:
        response = client.post(reverse(f"documents:{name}", args=[document.pk]))
        assert response.status_code == 302
        assert response["Location"].startswith("/accounts/google/login/")
    document.refresh_from_db()
    assert document.status == "entered"
    assert not AuditLog.objects.exists()


def test_the_case_record_lists_documents_and_offers_to_start_one(as_staff, student):
    personal_record(student)

    response = as_staff.get(reverse("cases:student_detail", args=[student.pk]))

    assert "Personal record (履歴書)".encode() in response.content
    assert b"Entered" in response.content
    assert reverse("documents:start_school_form", args=[student.pk]).encode() in response.content


# --- starting a school form ---


def start_url(student):
    return reverse("documents:start_school_form", args=[student.pk])


def test_starting_a_school_form_creates_an_entered_document(as_staff, student):
    start = start_url(student)
    data = {"application": student.applications.get().pk, "variant": personal_record_variant().pk}

    response = as_staff.post(start, data)

    document = Document.objects.get()
    assert response["Location"] == reverse("documents:detail", args=[document.pk])
    assert (document.status, document.application, document.scan.name) == (
        "entered", student.applications.get(), "",
    )
    assert (document.student, document.variant) == (student, personal_record_variant())
    assert (last_log().action, last_log().target, last_log().document) == ("create", "document", document)
    assert last_log().detail == ""

    again = as_staff.post(start, data)
    assert again.status_code == 200
    assert b"This application already has this form." in again.content
    assert Document.objects.count() == 1


def test_a_form_of_another_school_is_refused(as_staff, student):
    other = Application.objects.create(student=student, school=School.objects.create(name="Second School"))

    response = as_staff.post(
        start_url(student), {"application": other.pk, "variant": personal_record_variant().pk}
    )

    assert b"This form belongs to a different school." in response.content
    assert Document.objects.count() == 0


def test_a_variant_of_another_school_is_refused(as_staff, student):
    edo = personal_record_variant()
    second = Variant.objects.create(
        document_type=edo.document_type, name="Second School",
        school=School.objects.create(name="Second School"), field_list=edo.field_list,
    )

    response = as_staff.post(
        start_url(student), {"application": student.applications.get().pk, "variant": second.pk}
    )

    assert b"This form belongs to a different school." in response.content
    assert Document.objects.count() == 0


def test_the_application_of_another_student_is_refused(as_staff, student):
    other_student = make_case()
    theirs = other_student.applications.get()

    response = as_staff.post(
        start_url(student), {"application": theirs.pk, "variant": personal_record_variant().pk}
    )

    assert response.status_code == 200
    assert b"Select a valid choice" in response.content
    assert Document.objects.count() == 0
    # The form's own rule says the same when the list of choices does not.
    form = SchoolFormStartForm(student=student)
    form.cleaned_data = {"application": theirs, "variant": personal_record_variant()}
    with pytest.raises(ValidationError, match="This application belongs to another student."):
        form.clean()


def test_an_application_is_required(as_staff, student):
    response = as_staff.post(start_url(student), {"variant": personal_record_variant().pk})

    assert response.status_code == 200
    assert b"This field is required." in response.content
    assert Document.objects.count() == 0


def test_a_variant_that_is_not_a_school_form_is_refused(as_staff, student):
    translation = DocumentType.objects.create(code="made-up-paper", name="Made-up paper", kind="translation")
    variant = Variant.objects.create(document_type=translation, name="standard", field_list=[])

    response = as_staff.post(
        start_url(student), {"application": student.applications.get().pk, "variant": variant.pk}
    )

    assert response.status_code == 200
    assert b"Select a valid choice" in response.content
    assert Document.objects.count() == 0
    form = SchoolFormStartForm(student=student)
    form.cleaned_data = {"application": student.applications.get(), "variant": variant}
    with pytest.raises(ValidationError, match="This is not a school form."):
        form.clean()


def test_a_form_started_twice_at_the_same_moment_is_a_form_error(as_staff, student, monkeypatch):
    personal_record(student)  # the other request's document, saved after this one's check
    really_started = SchoolFormStartForm.already_started
    answers = iter([False])  # what the check saw, a moment too early

    def already_started(self, application, variant):
        return next(answers, really_started(self, application, variant))

    monkeypatch.setattr(SchoolFormStartForm, "already_started", already_started)

    response = as_staff.post(
        start_url(student),
        {"application": student.applications.get().pk, "variant": personal_record_variant().pk},
    )

    assert response.status_code == 200
    assert b"This application already has this form." in response.content
    assert Document.objects.count() == 1
    assert not AuditLog.objects.filter(action="create").exists()


def start_queries(client, student):
    with CaptureQueriesContext(connection) as queries:
        response = client.get(start_url(student))
    assert response.status_code == 200
    return len(queries), response.content


def test_the_start_page_names_each_school_and_asks_no_more_for_more_applications(as_staff, student):
    start_queries(as_staff, student)  # the first request of a session does a little more
    one, content = start_queries(as_staff, student)
    assert b">Edo Cultural Center</option>" in content
    for number in range(1, 5):
        Application.objects.create(
            student=student, school=School.objects.create(name=f"Made-up School {number}")
        )

    five, content = start_queries(as_staff, student)

    assert five == one
    assert b">Made-up School 4</option>" in content


def test_the_start_page_of_a_student_that_does_not_exist_is_not_found(as_staff):
    assert as_staff.get(reverse("documents:start_school_form", args=[987654])).status_code == 404


# --- the review screen ---


def test_the_review_screen_shows_record_values_and_checks_and_logs_the_view(as_staff, student):
    document = personal_record(student)
    student.people.update(is_sponsor=False)

    response = as_staff.get(reverse("documents:detail", args=[document.pk]))

    assert response.status_code == 200
    assert b"TEST PERSON ONE" in response.content
    assert b"2003-05-17" in response.content
    assert b"Test University" in response.content
    assert b"exactly one sponsor" in response.content
    assert b"Approve</button>" not in response.content
    assert (last_log().action, last_log().target, last_log().document) == ("view", "document", document)
    assert last_log().detail == ""


def test_stored_values_that_do_not_fit_are_said_and_nothing_is_built(as_translator, student):
    document = personal_record(student)
    Document.objects.filter(pk=document.pk).update(values={"made_up_field": "x"})

    response = as_translator.get(detail_url(document))

    assert response.status_code == 200
    assert DO_NOT_FIT in response.content
    assert b"Approve</button>" not in response.content
    assert b'name="seen"' not in response.content
    assert b"TEST PERSON ONE (2027-04)" in response.content  # the heading still says whose it is

    refused = as_translator.post(
        reverse("documents:approve", args=[document.pk]), {"seen": "0" * 64}, follow=True
    )

    document.refresh_from_db()
    assert document.status == "entered"
    assert DO_NOT_FIT in refused.content
    assert not AuditLog.objects.filter(action="approve").exists()


def test_a_field_list_that_is_not_valid_is_said_and_nothing_is_built(as_translator, student):
    document = personal_record(student)
    variant = document.variant
    variant.field_list = [{"label": "A field with no name"}]
    variant.save()  # as a script or the shell would, without clean()

    response = as_translator.get(detail_url(document))
    refused = as_translator.post(
        reverse("documents:approve", args=[document.pk]), {"seen": "0" * 64}, follow=True
    )

    assert response.status_code == 200
    assert b"field list is not valid" in response.content
    assert b"Approve</button>" not in response.content
    assert b"field list is not valid" in refused.content
    document.refresh_from_db()
    assert document.status == "entered"


def review_queries(client, document):
    with CaptureQueriesContext(connection) as queries:
        assert client.get(detail_url(document)).status_code == 200
    return len(queries)


def test_the_review_screen_asks_no_more_of_a_larger_case(as_staff, tmp_path):
    small = personal_record(make_case())
    large_case = make_case()
    for number in range(1, 9):
        Person.objects.create(
            student=large_case, role="sibling", name_en=f"Test Sibling {number}", sort_order=2 + number
        )
        HistoryEntry.objects.create(student=large_case, kind="employment", place_name=f"Test Company {number}")
    large = personal_record(large_case)
    template = add_template(large.variant, tmp_path, PERSONAL_RECORD_BODY)
    for document in (small, large):
        GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    GeneratedFile.objects.create(document=large, template=template, office_file="y.docx", out_of_date=True)
    GeneratedFile.objects.create(document=large, template=template, office_file="z.docx", out_of_date=True)
    review_queries(as_staff, small)  # the first request of a session does a little more

    assert review_queries(as_staff, large) == review_queries(as_staff, small)


def test_a_current_file_from_an_older_template_is_marked(as_staff, student, tmp_path):
    document = approved_with_template(student, tmp_path)
    as_staff.post(reverse("documents:generate", args=[document.pk]))
    assert b"made from an older template" not in as_staff.get(detail_url(document)).content

    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)

    response = as_staff.get(detail_url(document))
    assert b"made from an older template" in response.content
    assert b"version 1" in response.content


def test_text_from_the_database_is_escaped(as_translator, student):
    student.people.filter(role="self").update(name_en="<b>MADE UP</b>", address="<b>1 Made-up Road</b>")
    document = personal_record(student)
    workflow.reopen(document)

    for url in [
        detail_url(document),
        reverse("documents:approval_queue"),
        reverse("cases:student_detail", args=[student.pk]),
        start_url(student),
    ]:
        content = as_translator.get(url).content
        assert b"&lt;b&gt;MADE UP&lt;/b&gt;" in content
        assert b"<b>" not in content
    assert b"&lt;b&gt;1 Made-up Road&lt;/b&gt;" in as_translator.get(detail_url(document)).content


# --- approving and sending back ---


def test_a_translator_approves_and_sends_back(as_translator, student):
    document = personal_record(student)
    detail = reverse("documents:detail", args=[document.pk])
    assert b"Approve</button>" in as_translator.get(detail).content

    response = approve(as_translator, document)

    document.refresh_from_db()
    assert response["Location"] == detail
    assert document.status == "approved"
    assert (last_log().action, last_log().document, last_log().detail) == ("approve", document, "")
    assert b"Send back</button>" in as_translator.get(detail).content

    as_translator.post(reverse("documents:send_back", args=[document.pk]))

    document.refresh_from_db()
    assert document.status == "entered"
    assert (last_log().action, last_log().detail) == ("update", "sent back")


def test_a_record_change_after_the_screen_was_opened_refuses_the_approval(as_translator, student):
    document = personal_record(student)
    seen = seen_on_page(as_translator, document)
    student.people.filter(role="self").update(address="2 Other Street, Test Township")

    response = as_translator.post(
        reverse("documents:approve", args=[document.pk]), {"seen": seen}, follow=True
    )

    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("entered", None)
    assert CHANGED_SINCE_OPENED in response.content
    assert not AuditLog.objects.filter(action="approve").exists()
    # What the screen shows now can be approved.
    assert b"2 Other Street" in response.content
    assert approve(as_translator, document).status_code == 302
    document.refresh_from_db()
    assert document.status == "approved"


def test_approving_a_document_someone_else_approved_says_the_real_reason(as_translator, student):
    document = personal_record(student)
    seen = seen_on_page(as_translator, document)
    # The facts change, and a second translator reviews and approves them.
    student.people.filter(role="self").update(address="2 Other Street, Test Township")
    other = User.objects.create(
        email="translator.two@school.test", role="translator", printed_name="TEST TRANSLATOR TWO"
    )
    workflow.approve(document, other)

    response = as_translator.post(
        reverse("documents:approve", args=[document.pk]), {"seen": seen}, follow=True
    )

    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("approved", other)
    assert b"Only an entered document can be approved." in response.content
    assert CHANGED_SINCE_OPENED not in response.content
    assert not AuditLog.objects.filter(action="approve").exists()


def test_an_approval_that_does_not_say_what_was_seen_is_refused(as_translator, student):
    document = personal_record(student)
    url = reverse("documents:approve", args=[document.pk])

    missing = as_translator.post(url, follow=True)
    empty = as_translator.post(url, {"seen": ""}, follow=True)
    wrong = as_translator.post(url, {"seen": "0" * 64}, follow=True)

    document.refresh_from_db()
    assert document.status == "entered"
    for response in (missing, empty, wrong):
        assert CHANGED_SINCE_OPENED in response.content
    assert not AuditLog.objects.filter(action="approve").exists()


def test_staff_cannot_approve(as_staff, student):
    document = personal_record(student)
    seen = display.fingerprint(document)

    response = as_staff.post(reverse("documents:approve", args=[document.pk]), {"seen": seen}, follow=True)

    document.refresh_from_db()
    assert document.status == "entered"
    assert b"Only a translator can approve" in response.content
    assert not AuditLog.objects.filter(action="approve").exists()


def test_staff_cannot_send_back_and_see_no_buttons_for_it(as_staff, student):
    document = personal_record(student)
    assert b"Approve</button>" not in as_staff.get(detail_url(document)).content
    workflow.approve(document, translator())

    page = as_staff.get(detail_url(document))
    response = as_staff.post(reverse("documents:send_back", args=[document.pk]), follow=True)

    document.refresh_from_db()
    assert document.status == "approved"
    assert b"Send back</button>" not in page.content
    assert b"Only a translator can send a document back." in response.content
    assert not AuditLog.objects.filter(action="update").exists()


def test_a_refused_step_leaves_no_audit_row(as_translator, student):
    document = personal_record(student)

    response = as_translator.post(reverse("documents:send_back", args=[document.pk]), follow=True)

    assert b"Only an approved document can be sent back." in response.content
    assert not AuditLog.objects.exclude(action="view").exists()


def test_an_approval_is_undone_when_its_audit_row_fails(as_translator, student, monkeypatch):
    document = personal_record(student)
    seen = seen_on_page(as_translator, document)
    sent_back = personal_record(make_case())
    workflow.approve(sent_back, User.objects.get(role="translator"))
    monkeypatch.setattr("documents.views.record", failing_record)

    with pytest.raises(RuntimeError):
        as_translator.post(reverse("documents:approve", args=[document.pk]), {"seen": seen})
    with pytest.raises(RuntimeError):
        as_translator.post(reverse("documents:send_back", args=[sent_back.pk]))

    document.refresh_from_db()
    sent_back.refresh_from_db()
    assert (document.status, document.approved_by) == ("entered", None)
    assert sent_back.status == "approved"


def test_an_inactive_translator_is_sent_to_sign_in(client, student):
    document = personal_record(student)
    user = translator()
    client.force_login(user)
    seen = seen_on_page(client, document)
    User.objects.filter(pk=user.pk).update(is_active=False)

    queue = client.get(reverse("documents:approval_queue"))
    approval = client.post(reverse("documents:approve", args=[document.pk]), {"seen": seen})

    for response in (queue, approval):
        assert response.status_code == 302
        assert response["Location"].startswith("/accounts/google/login/")
    document.refresh_from_db()
    assert document.status == "entered"


def test_the_approval_queue_is_for_translators_and_lists_entered_documents(client, student):
    waiting = personal_record(student)
    user = translator()
    client.force_login(user)

    response = client.get(reverse("documents:approval_queue"))

    assert response.status_code == 200
    assert reverse("documents:detail", args=[waiting.pk]).encode() in response.content
    assert b">Approvals</a>" in response.content

    workflow.approve(waiting, user)
    assert b"Nothing is waiting" in client.get(reverse("documents:approval_queue")).content

    client.force_login(staff())
    assert client.get(reverse("documents:approval_queue")).status_code == 403
    assert b">Approvals</a>" not in client.get(reverse("cases:student_list")).content


def test_the_approval_queue_is_ordered_by_last_change_then_by_number(as_translator):
    first, second, third = (personal_record(make_case()) for _ in range(3))
    same_moment = second.updated_at
    Document.objects.filter(pk__in=[first.pk, second.pk]).update(updated_at=same_moment)
    Document.objects.filter(pk=third.pk).update(updated_at=same_moment - datetime.timedelta(hours=1))

    response = as_translator.get(reverse("documents:approval_queue"))

    assert list(response.context["documents"]) == [third, first, second]
    assert response.context["documents"].query.order_by == ("updated_at", "id")


def test_a_document_that_is_gone_is_not_found(as_translator, student, tmp_path, monkeypatch):
    document = approved_with_template(student, tmp_path)
    for name in ["detail", "approve", "send_back", "generate"]:
        gone = reverse(f"documents:{name}", args=[987654])
        response = as_translator.get(gone) if name == "detail" else as_translator.post(gone)
        assert response.status_code == 404

    def deleted_meanwhile(document):
        raise Document.DoesNotExist("made up: deleted between the page and the action")

    monkeypatch.setattr(workflow, "lock", deleted_meanwhile)

    for name in ["approve", "send_back", "generate"]:
        response = as_translator.post(reverse(f"documents:{name}", args=[document.pk]), {"seen": "0" * 64})
        assert response.status_code == 404
    assert stored_files(document) == []
    assert not AuditLog.objects.exists()


# --- generating ---


def test_generate_and_download(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, translator())

    response = as_staff.post(reverse("documents:generate", args=[document.pk]), follow=True)

    generated = document.generated_files.get()
    assert b"The file was generated" in response.content
    assert b"LibreOffice is not installed" in response.content
    logged = AuditLog.objects.filter(action="create", target="generated_file", document=document)
    assert logged.count() == 1
    assert (logged.get().detail, logged.get().student) == ("", student)

    download = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert download.status_code == 200
    assert f"personal-record-{document.pk}.docx" in download["Content-Disposition"]
    assert b"".join(download.streaming_content)[:2] == b"PK"
    assert (last_log().action, last_log().target, last_log().detail) == ("view", "generated_file", "office")
    assert as_staff.get(reverse("documents:download", args=[generated.pk, "pdf"])).status_code == 404
    assert as_staff.get(reverse("documents:download", args=[generated.pk, "other"])).status_code == 404


def test_generation_is_refused_with_reasons(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    generate = reverse("documents:generate", args=[document.pk])

    not_approved = as_staff.post(generate, follow=True)
    workflow.approve(document, translator())
    student.people.update(is_sponsor=False)
    blocked = as_staff.post(generate, follow=True)

    assert b"Only an approved document can be generated" in not_approved.content
    assert b"exactly one sponsor" in blocked.content
    assert b"Fix the blocking checks before generating." in blocked.content
    assert document.generated_files.count() == 0
    assert not AuditLog.objects.filter(target="generated_file").exists()


def test_a_file_is_not_kept_when_its_audit_row_fails(as_staff, student, tmp_path, monkeypatch):
    document = approved_with_template(student, tmp_path)
    generate = reverse("documents:generate", args=[document.pk])
    as_staff.post(generate)
    earlier = document.generated_files.get()
    kept = stored_files(document)
    monkeypatch.setattr("documents.views.record", failing_record)

    with pytest.raises(RuntimeError):
        as_staff.post(generate)

    earlier.refresh_from_db()
    assert earlier.out_of_date is False
    assert list(document.generated_files.all()) == [earlier]
    assert stored_files(document) == kept == [f"personal-record-{document.pk}.docx"]


def test_the_first_file_is_not_kept_when_its_audit_row_fails(as_staff, student, tmp_path, monkeypatch):
    document = approved_with_template(student, tmp_path)
    monkeypatch.setattr("documents.views.record", failing_record)

    as_staff.raise_request_exception = False
    response = as_staff.post(reverse("documents:generate", args=[document.pk]))

    assert response.status_code == 500
    assert not GeneratedFile.objects.exists()
    assert stored_files(document) == []


# serialized_rollback puts the seeded rows back for the tests that follow.
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_generation_runs_in_no_transaction_of_the_view(client, tmp_path, monkeypatch):
    document = approved_with_template(make_case(), tmp_path)
    client.force_login(staff())
    inside = []

    def available():
        inside.append(connection.in_atomic_block)
        return False

    monkeypatch.setattr(pdf, "available", available)

    client.post(reverse("documents:generate", args=[document.pk]))

    assert inside == [False]
    assert document.generated_files.count() == 1


# --- downloading ---


def test_the_download_is_an_attachment_named_after_the_document(as_staff, student, tmp_path, fake_libreoffice):
    document = approved_with_template(student, tmp_path)
    generate = reverse("documents:generate", args=[document.pk])
    as_staff.post(generate)
    as_staff.post(generate)  # the second file's stored name gets a random token
    generated = document.generated_files.get(out_of_date=False)
    assert not generated.office_file.name.endswith(f"personal-record-{document.pk}.docx")
    AuditLog.objects.all().delete()

    office = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))
    made_pdf = as_staff.get(reverse("documents:download", args=[generated.pk, "pdf"]))

    assert office["Content-Disposition"] == f'attachment; filename="personal-record-{document.pk}.docx"'
    assert made_pdf["Content-Disposition"] == f'attachment; filename="personal-record-{document.pk}.pdf"'
    assert made_pdf["Content-Type"] == "application/pdf"
    assert b"".join(made_pdf.streaming_content) == b"%PDF-1.7 fake"
    for response in (office, made_pdf):
        assert response["X-Content-Type-Options"] == "nosniff"
        assert response["Cache-Control"] == "private, no-store"
    rows = AuditLog.objects.order_by("id").values_list("action", "target", "detail", "document", "student")
    assert list(rows) == [
        ("view", "generated_file", "office", document.pk, student.pk),
        ("view", "generated_file", "pdf", document.pk, student.pk),
    ]


def test_an_out_of_date_file_cannot_be_downloaded(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    user = translator()
    workflow.approve(document, user)
    as_staff.post(reverse("documents:generate", args=[document.pk]))
    generated = document.generated_files.get()

    workflow.send_back(document, user)
    AuditLog.objects.all().delete()

    assert as_staff.get(reverse("documents:download", args=[generated.pk, "office"])).status_code == 404
    assert not AuditLog.objects.exists()
    assert b"Out of date" in as_staff.get(reverse("documents:detail", args=[document.pk])).content


def test_downloads_that_are_refused_write_no_audit_row(as_staff, student, tmp_path):
    document = approved_with_template(student, tmp_path)
    as_staff.post(reverse("documents:generate", args=[document.pk]))
    generated = document.generated_files.get()
    AuditLog.objects.all().delete()

    no_pdf = as_staff.get(reverse("documents:download", args=[generated.pk, "pdf"]))
    no_kind = as_staff.get(reverse("documents:download", args=[generated.pk, "office_file"]))
    no_row = as_staff.get(reverse("documents:download", args=[987654, "office"]))
    posted = as_staff.post(reverse("documents:download", args=[generated.pk, "office"]))
    generated.office_file.storage.delete(generated.office_file.name)
    no_file = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert [r.status_code for r in (no_pdf, no_kind, no_row, posted, no_file)] == [404, 404, 404, 405, 404]
    assert not AuditLog.objects.exists()


def generated_file(client, student, tmp_path):
    """A current generated file, with the audit log emptied again."""
    document = approved_with_template(student, tmp_path)
    client.post(reverse("documents:generate", args=[document.pk]))
    AuditLog.objects.all().delete()
    return document.generated_files.get()


def test_a_download_is_never_kept_by_a_browser_or_a_proxy(as_staff, student, tmp_path):
    generated = generated_file(as_staff, student, tmp_path)

    response = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    response.close()


def test_a_file_that_goes_missing_as_it_is_opened_is_not_found_and_not_logged(
    as_staff, student, tmp_path, monkeypatch
):
    generated = generated_file(as_staff, student, tmp_path)

    def gone(self, mode="rb"):
        raise FileNotFoundError("made up: removed a moment ago")

    monkeypatch.setattr(FieldFile, "open", gone)

    response = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert response.status_code == 404
    assert not AuditLog.objects.exists()


def test_the_file_is_closed_when_the_audit_row_of_a_download_fails(as_staff, student, tmp_path, monkeypatch):
    generated = generated_file(as_staff, student, tmp_path)
    opened = []
    really_open = FieldFile.open

    def open_and_remember(self, mode="rb"):
        opened.append(really_open(self, mode))
        return opened[-1]

    monkeypatch.setattr(FieldFile, "open", open_and_remember)
    monkeypatch.setattr("documents.views.record", failing_record)

    with pytest.raises(RuntimeError):
        as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert len(opened) == 1 and opened[0].closed
    assert not AuditLog.objects.exists()
