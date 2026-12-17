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


from cases.models import Application, BankAccount, School  # noqa: E402


def detail(student):
    return reverse("cases:student_detail", args=[student.pk])


def test_case_record_shows_the_case_and_logs_the_view(signed_in, user):
    student = make_student("Case Student")
    Person.objects.create(student=student, role=Person.Role.FATHER, name_en="Case Father")

    response = signed_in.get(detail(student))

    assert response.status_code == 200
    assert b"CASE STUDENT" in response.content
    assert b"CASE FATHER" in response.content
    entry = AuditLog.objects.get()
    assert (entry.user, entry.action, entry.student) == (user, "view", student)


def test_case_record_requires_sign_in(client):
    student = make_student("Case Student")

    assert client.get(detail(student)).status_code == 302


def test_edit_student_updates_passport_details(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-10", "status": "active", "passport_number": "MX123456"},
    )

    student.refresh_from_db()
    assert response.status_code == 302
    assert (student.intake, student.passport_number) == ("2027-10", "MX123456")
    assert AuditLog.objects.filter(action="update", target="student").count() == 1


def test_add_person_puts_them_in_default_family_order(signed_in):
    student = make_student("Case Student")
    add = reverse("cases:child_add", args=[student.pk, "person"])

    signed_in.post(add, {"role": "sibling", "name_en": "Sibling", "birth_date": "2005-01-01", "sort_order": 0})
    signed_in.post(add, {"role": "father", "name_en": "Father", "birth_date": "1970-01-01", "sort_order": 0})

    names = [p.name_en for p in student.people.exclude(role="self")]
    assert names == ["FATHER", "SIBLING"]
    assert AuditLog.objects.filter(action="create", target="person").count() == 2


def test_second_applicant_is_rejected_with_a_form_error(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:child_add", args=[student.pk, "person"]),
        {"role": "self", "name_en": "Another", "sort_order": 0},
    )

    assert response.status_code == 200
    assert b"already has a student record" in response.content
    assert student.people.count() == 1


def test_edit_person(signed_in):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "Father", "occupation": "Merchant", "sort_order": 1},
    )

    father.refresh_from_db()
    assert father.occupation == "Merchant"


def test_changing_a_birth_date_reorders_the_family(signed_in):
    student = make_student("Case Student")
    add = reverse("cases:child_add", args=[student.pk, "person"])
    signed_in.post(add, {"role": "sibling", "name_en": "First", "birth_date": "2001-01-01", "sort_order": 0})
    signed_in.post(add, {"role": "sibling", "name_en": "Second", "birth_date": "2005-01-01", "sort_order": 0})
    second = student.people.get(name_en="SECOND")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", second.pk]),
        {"role": "sibling", "name_en": "Second", "birth_date": "1999-01-01", "sort_order": second.sort_order},
    )

    names = [p.name_en for p in student.people.exclude(role="self")]
    assert names == ["SECOND", "FIRST"]


def test_the_applicant_cannot_change_role(signed_in):
    student = make_student("Case Student")
    applicant = student.applicant

    response = signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", applicant.pk]),
        {"role": "sibling", "name_en": "Case Student", "sort_order": 0},
    )

    applicant.refresh_from_db()
    assert response.status_code == 200
    assert b"cannot change role" in response.content
    assert applicant.role == "self"


def test_bank_account_can_only_be_given_to_a_person_in_this_case(signed_in):
    student = make_student("Case Student")
    mother = Person.objects.create(student=student, role="mother", name_en="Mother")
    outsider = Person.objects.create(
        student=make_student("Other Student"), role="mother", name_en="Outsider"
    )
    add = reverse("cases:child_add", args=[student.pk, "bank"])

    refused = signed_in.post(add, {"person": outsider.pk, "bank": "AYA Bank", "account_number": "1"})
    accepted = signed_in.post(add, {"person": mother.pk, "bank": "AYA Bank", "account_number": "2"})

    assert refused.status_code == 200
    assert accepted.status_code == 302
    assert list(BankAccount.objects.values_list("person", flat=True)) == [mother.pk]


def test_add_application_and_reject_a_duplicate(signed_in):
    student = make_student("Case Student")
    school = School.objects.get(name="Edo Cultural Center")
    add = reverse("cases:child_add", args=[student.pk, "application"])

    first = signed_in.post(add, {"school": school.pk, "status": "preparing"})
    second = signed_in.post(add, {"school": school.pk, "status": "preparing"})

    assert first.status_code == 302
    assert second.status_code == 200
    assert b"already applying to this school" in second.content
    assert Application.objects.count() == 1


def test_child_of_another_student_cannot_be_edited_through_this_case(signed_in):
    student = make_student("Case Student")
    other_person = Person.objects.create(
        student=make_student("Other Student"), role="father", name_en="Other Father"
    )

    response = signed_in.get(
        reverse("cases:child_edit", args=[student.pk, "person", other_person.pk])
    )

    assert response.status_code == 404


def test_delete_person_logs_it(signed_in):
    student = make_student("Case Student")
    sibling = Person.objects.create(student=student, role="sibling", name_en="Sibling")

    response = signed_in.post(
        reverse("cases:child_delete", args=[student.pk, "person", sibling.pk])
    )

    assert response.status_code == 302
    assert not Person.objects.filter(pk=sibling.pk).exists()
    assert AuditLog.objects.filter(action="delete", target="person").count() == 1


def test_the_applicant_cannot_be_deleted(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:child_delete", args=[student.pk, "person", student.applicant.pk])
    )

    assert response.status_code == 404
    assert student.people.count() == 1


def test_unknown_kind_is_not_found(signed_in):
    student = make_student("Case Student")

    response = signed_in.get(reverse("cases:child_add", args=[student.pk, "nonsense"]))

    assert response.status_code == 404
