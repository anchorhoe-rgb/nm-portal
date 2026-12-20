import datetime
from types import SimpleNamespace

import pytest

from cases.models import Business, HistoryEntry, Person, Student
from documents import paths

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    student = Student.objects.create(intake="2027-04", passport_number="MT000001")
    Person.objects.create(
        student=student, role="self", name_en="Test Person One", gender="male",
        birth_date=datetime.date(2003, 5, 17), marital_status="single",
    )
    return student


def doc(student, **subjects):
    """Stands in for a Document: paths only read these three attributes."""
    return SimpleNamespace(
        student=student,
        subject_person=subjects.get("subject_person"),
        subject_business=subjects.get("subject_business"),
    )


def test_reads_the_applicant(student):
    assert paths.read_scalar("applicant.name_en", doc(student)) == "TEST PERSON ONE"
    assert paths.read_scalar("applicant.birth_date", doc(student)) == datetime.date(2003, 5, 17)
    assert paths.read_scalar("applicant.sex_label", doc(student)) == "男 (Male)"
    assert paths.read_scalar("applicant.marital_label", doc(student)) == "未婚 (Unmarried)"


def test_reads_the_student_and_the_subjects(student):
    mother = Person.objects.create(student=student, role="mother", name_en="Test Person Two")
    business = Business.objects.create(person=mother, name="Example Company")
    document = doc(student, subject_person=mother, subject_business=business)

    assert paths.read_scalar("student.passport_number", document) == "MT000001"
    assert paths.read_scalar("subject_person.name_en", document) == "TEST PERSON TWO"
    assert paths.read_scalar("subject_business.name", document) == "Example Company"


def test_a_missing_person_reads_as_none(student):
    assert paths.read_scalar("sponsor.name_en", doc(student)) is None
    assert paths.read_scalar("subject_person.name_en", doc(student)) is None


def test_family_leaves_out_the_applicant_and_keeps_the_hand_set_order(student):
    Person.objects.create(student=student, role="sibling", name_en="Sister", gender="female", sort_order=1)
    Person.objects.create(student=student, role="father", name_en="Father", sort_order=2)
    Person.objects.create(student=student, role="sibling", name_en="Sibling", sort_order=3)

    family = paths.read_list("family", doc(student))

    assert [(p["name_en"], p["relationship"]) for p in family] == [
        ("SISTER", "SISTER"),
        ("FATHER", "FATHER"),
        ("SIBLING", "SIBLING"),
    ]


def test_history_lists_are_split_by_kind(student):
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test High School",
        start_date=datetime.date(2015, 6, 1), end_date=datetime.date(2019, 3, 1),
    )
    HistoryEntry.objects.create(
        student=student, kind="japanese_study", place_name="Test Language Centre",
        start_date=datetime.date(2022, 9, 1), ongoing=True,
    )

    education = paths.read_list("education", doc(student))
    japanese = paths.read_list("japanese_study", doc(student))

    assert [e["place_name"] for e in education] == ["Test High School"]
    assert education[0]["end_text"] == "2019 / Y 03/M"
    assert japanese[0]["end_text"] == "UNTIL NOW"
    assert paths.read_list("employment", doc(student)) == []


def test_each_path_says_what_it_depends_on():
    assert paths.depends("applicant.name_en") == {"person.name_en"}
    assert paths.depends("applicant.sex_label") == {"person.gender"}
    assert paths.depends("sponsor.name_en") == {
        "person.name_en", "person.is_sponsor", "person.added", "person.deleted",
    }
    assert paths.depends("student.passport_number") == {"student.passport_number"}
    assert {"person.added", "person.deleted", "person.sort_order", "person.birth_date"} <= paths.depends("family")
    assert {"history.added", "history.kind", "history.ongoing"} <= paths.depends("education")


def test_an_unknown_path_is_refused():
    assert not paths.is_scalar("applicant.password")
    assert not paths.is_list("applicant.name_en")
    with pytest.raises(KeyError):
        paths.depends("applicant.password")
