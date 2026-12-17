import datetime

import pytest

from cases.models import Person, Student
from cases.ordering import apply_default_order, default_order

pytestmark = pytest.mark.django_db


def person(student, role, name, born=None):
    return Person.objects.create(student=student, role=role, name_en=name, birth_date=born)


@pytest.fixture
def student():
    return Student.objects.create(intake="2027-04")


def test_father_then_mother_then_others_oldest_first(student):
    person(student, Person.Role.SELF, "Student", datetime.date(2002, 6, 1))
    younger = person(student, Person.Role.SIBLING, "Younger", datetime.date(2006, 11, 15))
    mother = person(student, Person.Role.MOTHER, "Mother", datetime.date(1971, 10, 29))
    older = person(student, Person.Role.SIBLING, "Older", datetime.date(1999, 1, 1))
    father = person(student, Person.Role.FATHER, "Father", datetime.date(1973, 12, 30))

    assert default_order(student.people.all()) == [father, mother, older, younger]


def test_the_student_is_not_part_of_the_family_list(student):
    applicant = person(student, Person.Role.SELF, "Student")

    assert applicant not in default_order(student.people.all())


def test_people_without_a_birth_date_come_last(student):
    unknown = person(student, Person.Role.SIBLING, "Unknown")
    known = person(student, Person.Role.SIBLING, "Known", datetime.date(2005, 1, 1))

    assert default_order(student.people.all()) == [known, unknown]


def test_apply_default_order_numbers_the_family_from_one(student):
    applicant = person(student, Person.Role.SELF, "Student")
    sibling = person(student, Person.Role.SIBLING, "Sibling", datetime.date(2005, 1, 1))
    father = person(student, Person.Role.FATHER, "Father", datetime.date(1970, 1, 1))

    apply_default_order(student)

    for p in (applicant, sibling, father):
        p.refresh_from_db()
    assert (applicant.sort_order, father.sort_order, sibling.sort_order) == (0, 1, 2)
    assert list(student.people.all()) == [applicant, father, sibling]
