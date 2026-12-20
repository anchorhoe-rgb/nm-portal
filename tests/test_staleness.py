import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from documents import staleness, workflow
from documents.models import Document, GeneratedFile
from documents.staleness import reads, record_changed

from .factories import add_template, make_case, personal_record, staff, translator
from .office import FIELDS, para

pytestmark = pytest.mark.django_db


@pytest.fixture
def approved(tmp_path):
    """An approved personal record with one generated file."""
    document = personal_record(make_case())
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, translator())
    GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    return document


def state(document):
    document.refresh_from_db()
    return document.status, document.generated_files.get().out_of_date


def test_a_field_list_reads_the_columns_behind_its_paths():
    tokens = reads(FIELDS)

    assert {"person.name_en", "person.birth_date", "person.added", "person.sort_order"} <= tokens
    assert "student.passport_number" not in tokens


def test_a_change_the_document_prints_reopens_it(approved):
    touched = record_changed(staff(), approved.student, {"person.birth_date", "bank.added"})

    assert touched == [approved]
    assert state(approved) == ("entered", True)


def test_a_withdrawn_approval_is_logged_against_the_document(approved):
    user = staff()

    record_changed(user, approved.student, {"person.birth_date", "person.name_en", "bank.added"})

    entry = AuditLog.objects.get(document=approved, action="update")
    assert (entry.user, entry.target, entry.student) == (user, "document", approved.student)
    assert entry.detail == "approval withdrawn: person.birth_date, person.name_en"


def test_a_document_that_was_not_approved_gets_no_such_row():
    document = personal_record(make_case())

    touched = record_changed(staff(), document.student, {"person.birth_date"})

    assert touched == [document]
    assert not AuditLog.objects.filter(document=document).exists()


def test_an_approval_given_after_the_documents_were_read_is_still_withdrawn_and_logged(
    tmp_path, monkeypatch
):
    # The copy record_changed holds says "entered": the translator approves
    # through another copy between the read and the reopen.
    document = personal_record(make_case())
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    approver = translator()
    real_reads = staleness.reads

    def approve_meanwhile(field_list):
        other_copy = Document.objects.get(pk=document.pk)
        if other_copy.status == "entered":
            workflow.approve(other_copy, approver)
        return real_reads(field_list)

    monkeypatch.setattr(staleness, "reads", approve_meanwhile)

    touched = record_changed(staff(), document.student, {"person.birth_date"})

    assert touched == [document]
    assert state(document) == ("entered", True)
    assert document.approved_by is None
    entry = AuditLog.objects.get(document=document)
    assert (entry.action, entry.target) == ("update", "document")
    assert entry.detail == "approval withdrawn: person.birth_date"


def test_a_change_the_document_does_not_print_leaves_it_alone(approved):
    touched = record_changed(staff(), approved.student, {"student.passport_number", "bank.added"})

    assert touched == []
    assert state(approved) == ("approved", False)


@pytest.fixture
def signed_in(client):
    client.force_login(staff())
    return client


def test_editing_a_person_on_the_case_record_reopens_the_document(signed_in, approved):
    student = approved.student
    father = student.people.get(role="father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
         "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Tailor",
         "national_id": "12/TESTAB(N)123456", "sort_order": 1},
    )

    assert state(approved) == ("entered", True)


def test_saving_a_person_without_changes_leaves_the_document_alone(signed_in, approved):
    student = approved.student
    father = student.people.get(role="father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
         "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Office worker",
         "national_id": "12/TESTAB(N)123456", "sort_order": 1},
    )

    assert state(approved) == ("approved", False)


def test_adding_and_deleting_people_and_history_reopen_the_document(signed_in, approved):
    student = approved.student
    signed_in.post(
        reverse("cases:child_add", args=[student.pk, "history"]),
        {"kind": "employment", "place_name": "Test Company"},
    )
    assert state(approved) == ("entered", True)

    workflow.approve(approved, User.objects.get(role="translator"))
    mother = student.people.get(role="mother")
    signed_in.post(reverse("cases:child_delete", args=[student.pk, "person", mother.pk]))
    approved.refresh_from_db()
    assert approved.status == "entered"


def test_changes_that_are_not_printed_leave_the_document_alone(signed_in, approved):
    student = approved.student
    expiry = timezone.localdate() + datetime.timedelta(days=3000)

    signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-10", "status": "active", "passport_number": "MT000002",
         "passport_expiry_date": expiry.isoformat()},
    )
    signed_in.post(
        reverse("cases:child_add", args=[student.pk, "bank"]),
        {"person": student.people.get(role="father").pk, "bank": "Test Bank", "account_number": "0001"},
    )

    assert state(approved) == ("approved", False)


def test_resetting_the_family_order_reopens_the_document(signed_in, approved):
    signed_in.post(reverse("cases:family_order_reset", args=[approved.student.pk]))

    assert state(approved) == ("entered", True)


# --- what a person edit says has changed ---


@pytest.fixture
def told(monkeypatch):
    """The change tokens the case record's views hand to the documents."""
    tokens = []
    monkeypatch.setattr(
        "cases.views.record_changed", lambda user, student, changed: tokens.append(set(changed))
    )
    return tokens


def edit_person(client, person, **changes):
    data = {"role": person.role, "name_en": person.name_en, "sort_order": person.sort_order}
    data.update(changes)
    return client.post(reverse("cases:child_edit", args=[person.student_id, "person", person.pk]), data)


def test_an_edit_that_moves_nobody_does_not_say_the_family_order_changed(signed_in, told):
    student = make_case()
    mother = student.people.get(role="mother")

    edit_person(signed_in, mother, birth_date="1975-08-23")  # still after the father

    assert len(told) == 1
    assert "person.birth_date" in told[0] and "person.sort_order" not in told[0]
    assert [p.role for p in student.people.all()] == ["self", "father", "mother"]


def test_an_edit_that_moves_someone_says_the_family_order_changed(signed_in, told):
    student = make_case()
    father = student.people.get(role="father")

    edit_person(signed_in, father, role="other")  # the mother now comes first

    assert len(told) == 1
    assert {"person.role", "person.sort_order"} <= told[0]
    assert [p.role for p in student.people.all()] == ["self", "mother", "other"]


def test_an_order_kept_by_hand_is_not_said_to_change(signed_in, told):
    student = make_case()
    student.family_order_by_hand = True
    student.save()
    father = student.people.get(role="father")

    edit_person(signed_in, father, role="other")

    assert len(told) == 1
    assert "person.role" in told[0] and "person.sort_order" not in told[0]
    assert [p.role for p in student.people.all()] == ["self", "other", "mother"]


def test_an_edit_of_the_applicant_does_not_say_the_family_order_changed(signed_in, told):
    student = make_case()

    edit_person(signed_in, student.applicant, birth_date="2003-05-18")

    assert len(told) == 1
    assert "person.birth_date" in told[0] and "person.sort_order" not in told[0]
