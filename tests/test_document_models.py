import pytest
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, RestrictedError

from audit.models import AuditLog
from audit.services import record
from cases.models import Application, School
from documents.models import Document, DocumentType, GeneratedFile, Variant

from .factories import add_template, make_case, personal_record, personal_record_variant, translator
from .office import FIELDS, para

pytestmark = pytest.mark.django_db


def test_a_school_form_starts_as_entered_and_is_one_per_application():
    student = make_case()
    document = personal_record(student)

    assert document.status == "entered"
    with pytest.raises(IntegrityError), transaction.atomic():
        personal_record(student)

    other = Application.objects.create(student=student, school=School.objects.create(name="Second School"))
    variant = personal_record_variant()
    Document.objects.create(
        student=student, document_type=variant.document_type, variant=variant, application=other
    )
    assert student.documents.count() == 2


def test_a_translation_is_one_per_student_and_type():
    student = make_case()
    tax = DocumentType.objects.create(code="test-translation", name="Test translation", kind="translation")
    variant = Variant.objects.create(document_type=tax, name="standard", field_list=FIELDS)
    Document.objects.create(student=student, document_type=tax, variant=variant, status="uploaded")

    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(student=student, document_type=tax, variant=variant)


def test_generated_is_worked_out_not_stored(tmp_path):
    student = make_case()
    document = personal_record(student)
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    assert document.state == "entered"

    document.status = "approved"
    document.approved_by = translator()
    document.save()
    assert document.state == "approved"

    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    assert document.state == "generated"
    assert document.current_file() == generated

    generated.out_of_date = True
    generated.save()
    assert document.state == "approved"
    assert document.current_file() is None


def test_a_subject_person_can_be_deleted_without_losing_the_document():
    student = make_case()
    document = personal_record(student)
    mother = student.people.get(role="mother")
    document.subject_person = mother
    document.save()

    mother.delete()

    document.refresh_from_db()
    assert document.subject_person is None


def test_the_audit_log_can_point_at_a_document():
    student = make_case()
    document = personal_record(student)
    user = translator()

    entry = record(user, AuditLog.Action.APPROVE, target="document", student=student, document=document)

    assert entry.document == document
    document.delete()
    entry.refresh_from_db()
    assert entry.document is None


def test_a_translator_has_a_printed_name():
    assert translator().printed_name == "TEST TRANSLATOR"


def test_an_application_that_has_documents_cannot_be_deleted_by_itself():
    student = make_case()
    document = personal_record(student)

    with pytest.raises(RestrictedError), transaction.atomic():
        document.application.delete()

    assert Document.objects.filter(pk=document.pk).exists()


def test_a_whole_case_can_still_be_deleted_with_its_documents():
    student = make_case()
    personal_record(student)

    student.delete()

    assert not Document.objects.exists()
    assert not Application.objects.exists()


def test_an_account_that_approved_a_document_cannot_be_deleted():
    document = personal_record(make_case())
    approver = translator()
    document.status = "approved"
    document.approved_by = approver
    document.save()

    with pytest.raises(ProtectedError), transaction.atomic():
        approver.delete()

    document.refresh_from_db()
    assert document.approved_by == approver


def test_an_account_that_approved_nothing_can_be_deleted():
    personal_record(make_case())

    translator().delete()

    assert Document.objects.count() == 1


def test_a_variant_or_type_in_use_cannot_be_deleted():
    document = personal_record(make_case())

    with pytest.raises(ProtectedError), transaction.atomic():
        document.variant.delete()
    with pytest.raises(ProtectedError), transaction.atomic():
        document.document_type.delete()


def test_a_stored_scan_does_not_keep_the_name_it_was_uploaded_with():
    document = personal_record(make_case())

    document.scan.save("Test Person One passport.PDF", ContentFile(b"%PDF-1.4 test"))
    first = document.scan.name
    document.scan.save("Test Person One passport.PDF", ContentFile(b"%PDF-1.4 test"))

    for name in (first, document.scan.name):
        assert name.startswith(f"scans/{document.student_id}/") and name.endswith(".pdf")
        assert "Test" not in name and "passport" not in name and " " not in name
    assert first != document.scan.name


def test_a_scan_of_an_unknown_kind_is_stored_without_an_ending():
    document = personal_record(make_case())

    document.scan.save("Test Person One.exe", ContentFile(b"x"))

    assert "." not in document.scan.name.rsplit("/", 1)[-1]
