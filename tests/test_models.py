import datetime

import pytest
from django.db import IntegrityError

from audit.models import AuditLog
from audit.services import record
from accounts.models import User
from cases.models import (
    Application,
    BankAccount,
    Business,
    HistoryEntry,
    Person,
    School,
    Student,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    student = Student.objects.create(intake="2027-04")
    Person.objects.create(student=student, role=Person.Role.SELF, name_en="test student")
    return student


def test_person_name_is_stored_in_capitals_with_single_spaces(student):
    person = Person.objects.create(
        student=student, role=Person.Role.FATHER, name_en="  test   father  "
    )

    assert person.name_en == "TEST FATHER"


def test_applicant_is_the_person_with_role_self(student):
    Person.objects.create(student=student, role=Person.Role.MOTHER, name_en="Test Mother")

    assert student.applicant.name_en == "TEST STUDENT"
    assert str(student) == "TEST STUDENT (2027-04)"


def test_student_without_applicant_has_a_readable_name():
    student = Student.objects.create(intake="2027-04")

    assert student.applicant is None
    assert str(student) == "Unnamed student (2027-04)"


def test_a_student_can_have_only_one_applicant(student):
    with pytest.raises(IntegrityError):
        Person.objects.create(student=student, role=Person.Role.SELF, name_en="Second")


def test_sponsor_is_a_flag_on_a_person(student):
    mother = Person.objects.create(
        student=student, role=Person.Role.MOTHER, name_en="Test Mother", is_sponsor=True
    )

    assert student.sponsor == mother


def test_bank_account_and_business_belong_to_a_person(student):
    mother = Person.objects.create(student=student, role=Person.Role.MOTHER, name_en="M")
    account = BankAccount.objects.create(person=mother, bank="AYA Bank", account_number="000111")
    business = Business.objects.create(person=mother, name="Test Trading")

    assert list(mother.bank_accounts.all()) == [account]
    assert list(mother.businesses.all()) == [business]


def test_history_entries_are_ordered_by_start_date(student):
    later = HistoryEntry.objects.create(
        student=student,
        kind=HistoryEntry.Kind.EDUCATION,
        place_name="University",
        start_date=datetime.date(2021, 12, 1),
    )
    earlier = HistoryEntry.objects.create(
        student=student,
        kind=HistoryEntry.Kind.EDUCATION,
        place_name="Primary school",
        start_date=datetime.date(2007, 6, 1),
    )

    assert list(student.history.all()) == [earlier, later]


def test_a_student_applies_to_a_school_only_once(student):
    school = School.objects.create(name="Test School")
    Application.objects.create(student=student, school=school)

    with pytest.raises(IntegrityError):
        Application.objects.create(student=student, school=school)


def test_edo_cultural_center_is_seeded():
    assert School.objects.filter(name="Edo Cultural Center").exists()


def test_audit_row_can_point_at_a_student(student):
    user = User.objects.create(email="staff@school.test")

    entry = record(user, AuditLog.Action.VIEW, student=student)

    assert entry.student == student


def test_history_entries_without_a_start_date_come_last(student):
    undated = HistoryEntry.objects.create(
        student=student, kind=HistoryEntry.Kind.EMPLOYMENT, place_name="Undated job"
    )
    dated = HistoryEntry.objects.create(
        student=student,
        kind=HistoryEntry.Kind.EDUCATION,
        place_name="Primary school",
        start_date=datetime.date(2007, 6, 1),
    )

    assert list(student.history.all()) == [dated, undated]
