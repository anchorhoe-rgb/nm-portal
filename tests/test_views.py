import pytest
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from cases.models import Person, Student

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return User.objects.create(email="staff@school.test")


@pytest.fixture
def signed_in(client, user):
    client.force_login(user)
    return client


def make_student(name, intake="2027-04", passport=""):
    student = Student.objects.create(intake=intake, passport_number=passport)
    Person.objects.create(student=student, role=Person.Role.SELF, name_en=name)
    return student


def test_student_list_requires_sign_in(client):
    response = client.get(reverse("cases:student_list"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/google/login/")


def test_student_list_shows_students(signed_in):
    make_student("First Student")
    make_student("Second Student")

    response = signed_in.get(reverse("cases:student_list"))

    assert response.status_code == 200
    assert b"FIRST STUDENT" in response.content
    assert b"SECOND STUDENT" in response.content


def test_student_list_searches_by_name_and_passport(signed_in):
    make_student("Alpha Person", passport="MA000001")
    make_student("Beta Person", passport="MB000002")

    by_name = signed_in.get(reverse("cases:student_list"), {"q": "alpha"})
    by_passport = signed_in.get(reverse("cases:student_list"), {"q": "MB0000"})

    assert b"ALPHA PERSON" in by_name.content and b"BETA PERSON" not in by_name.content
    assert b"BETA PERSON" in by_passport.content and b"ALPHA PERSON" not in by_passport.content


def test_student_list_filters_by_intake(signed_in):
    make_student("April Student", intake="2027-04")
    make_student("October Student", intake="2027-10")

    response = signed_in.get(reverse("cases:student_list"), {"intake": "2027-10"})

    assert b"OCTOBER STUDENT" in response.content
    assert b"APRIL STUDENT" not in response.content


def test_new_student_creates_the_case_and_its_applicant(signed_in, user):
    response = signed_in.post(
        reverse("cases:student_new"), {"name_en": "new student", "intake": "2027-04"}
    )

    student = Student.objects.get()
    assert response.status_code == 302
    assert response["Location"] == reverse("cases:student_detail", args=[student.pk])
    assert student.applicant.name_en == "NEW STUDENT"
    entry = AuditLog.objects.get()
    assert (entry.user, entry.action, entry.student, entry.target) == (
        user,
        "create",
        student,
        "student",
    )


def test_new_student_requires_a_name(signed_in):
    response = signed_in.post(reverse("cases:student_new"), {"name_en": "", "intake": "2027-04"})

    assert response.status_code == 200
    assert Student.objects.count() == 0
