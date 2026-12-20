"""Made-up cases, documents and templates for tests."""

import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import User
from cases.models import Application, HistoryEntry, Person, School, Student
from documents.models import Document, Template, Variant

from .office import make_docx, para, row, table

PERSONAL_RECORD_BODY = (
    para("Name: {{applicant_name}}")
    + para("{{applicant_birth_date|year}}", "(Y)", "{{applicant_birth_date|month2}}", "(M)",
           "{{applicant_birth_date|day2}}", "(D)")
    + para("{{applicant_sex}} / {{applicant_marital}} / {{applicant_address}}")
    + table(
        row("School", "From", "To"),
        row("{{education.place_name}}",
            "{{education.start_date|year}} / Y {{education.start_date|month2}}/M",
            "{{education.end_text}}"),
    )
    + table(
        row("Name", "{{family.name_en}}", "{{family.relationship}}"),
        row("Born", "{{family.birth_date|year}}/Y {{family.birth_date|month2}}/M {{family.birth_date|day2}}/D"),
        row("Occupation", "{{family.occupation}}", "{{family.marital_label}}"),
    )
)


def staff():
    return User.objects.create(email="staff@school.test")


def translator():
    return User.objects.create(
        email="translator@school.test", role="translator",
        printed_name="TEST TRANSLATOR", printed_name_kana="テスト",
    )


def make_case():
    """A complete made-up case: the student, a sponsoring father, a mother,
    two schools attended and an application to Edo Cultural Center."""
    student = Student.objects.create(
        intake="2027-04", passport_number="MT000001",
        passport_expiry_date=timezone.localdate() + datetime.timedelta(days=3650),
    )
    Person.objects.create(
        student=student, role="self", name_en="Test Person One", gender="male",
        birth_date=datetime.date(2003, 5, 17), marital_status="single",
        address="1 Test Street, Test Township",
    )
    Person.objects.create(
        student=student, role="father", name_en="Test Person Two", gender="male", sort_order=1,
        is_sponsor=True, birth_date=datetime.date(1969, 2, 11), marital_status="married",
        occupation="Office worker", national_id="12/TESTAB(N)123456",
    )
    Person.objects.create(
        student=student, role="mother", name_en="Test Person Three", gender="female", sort_order=2,
        birth_date=datetime.date(1974, 8, 23), marital_status="married", occupation="Teacher",
    )
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test High School",
        start_date=datetime.date(2015, 6, 1), end_date=datetime.date(2019, 3, 1),
    )
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test University",
        start_date=datetime.date(2019, 6, 1), end_date=datetime.date(2022, 3, 1),
    )
    Application.objects.create(student=student, school=School.objects.get(name="Edo Cultural Center"))
    return student


def personal_record_variant():
    return Variant.objects.get(document_type__code="personal-record")


def personal_record(student):
    """The student's personal record for their first application."""
    variant = personal_record_variant()
    return Document.objects.create(
        student=student, document_type=variant.document_type, variant=variant,
        application=student.applications.first(),
    )


def add_template(variant, tmp_path, body, name="template.docx"):
    path = make_docx(tmp_path / name, body)
    return Template.objects.create(variant=variant, file=SimpleUploadedFile(name, path.read_bytes()))
