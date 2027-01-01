import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from cases.models import BankAccount, Business, Person
from cases.ordering import apply_default_order
from documents import staleness, workflow
from documents.fieldlist import validate_field_list
from documents.models import Document, DocumentType, GeneratedFile, Variant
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


def test_a_typed_field_compared_with_the_record_reads_that_column():
    compared = {"name": "holder_passport", "label": "Passport", "type": "text", "required": False,
                "source": {"kind": "typed", "compare": "student.passport_number"}}
    only_typed = {"name": "issue_date", "label": "Date of issue", "type": "date", "required": False,
                  "source": {"kind": "typed"}}

    assert validate_field_list([compared, only_typed]) == []
    assert reads([compared, only_typed]) == {"student.passport_number"}
    assert reads([only_typed]) == frozenset()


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


def case_url(student):
    return reverse("cases:student_detail", args=[student.pk])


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

    response = signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
         "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Office worker",
         "national_id": "12/TESTAB(N)123456", "sort_order": 1},
    )

    # Redirected: the form was accepted, not shown again with an error.
    assert (response.status_code, response.url) == (302, case_url(student))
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

    edited = signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-10", "status": "active", "passport_number": "MT000002",
         "passport_expiry_date": expiry.isoformat()},
    )
    added = signed_in.post(
        reverse("cases:child_add", args=[student.pk, "bank"]),
        {"person": student.people.get(role="father").pk, "bank": "Test Bank", "account_number": "0001"},
    )

    # Both were accepted and saved, so it is the saved change that left the document alone.
    assert (edited.status_code, edited.url) == (302, case_url(student))
    assert (added.status_code, added.url) == (302, case_url(student))
    student.refresh_from_db()
    assert (student.intake, student.passport_number, student.passport_expiry_date) == (
        "2027-10", "MT000002", expiry
    )
    assert BankAccount.objects.filter(person__student=student, bank="Test Bank").count() == 1
    assert state(approved) == ("approved", False)


def test_resetting_the_family_order_reopens_the_document_when_someone_moves(signed_in, approved):
    father = approved.student.people.get(role="father")
    father.sort_order = 99
    father.save()

    signed_in.post(reverse("cases:family_order_reset", args=[approved.student.pk]))

    assert state(approved) == ("entered", True)


def test_resetting_a_family_that_is_already_in_order_leaves_the_document_alone(signed_in, approved):
    student = approved.student
    apply_default_order(student)
    student.family_order_by_hand = True
    student.save()

    signed_in.post(reverse("cases:family_order_reset", args=[student.pk]))

    student.refresh_from_db()
    assert student.family_order_by_hand is False
    assert state(approved) == ("approved", False)


# --- documents that print the student's own record, or a business ---


def approved_paper(student, tmp_path, path, **subject):
    """An approved made-up translation with one generated file, whose one
    field prints the record path `path`."""
    kind = DocumentType.objects.create(code="test-paper", name="Test paper", kind="translation")
    variant = Variant.objects.create(
        document_type=kind, name="standard",
        field_list=[{"name": "printed", "label": "Printed", "type": "text", "required": False,
                     "source": {"kind": "record", "path": path}}],
    )
    document = Document.objects.create(student=student, document_type=kind, variant=variant, **subject)
    template = add_template(variant, tmp_path, para("{{printed}}"))
    workflow.approve(document, translator())
    GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    return document


def withdrawals(document):
    return list(AuditLog.objects.filter(document=document, action="update").values_list("detail", flat=True))


def test_editing_the_students_own_record_reopens_a_document_that_prints_it(signed_in, tmp_path):
    student = make_case()
    document = approved_paper(student, tmp_path, "student.passport_number")

    response = signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": student.intake, "status": student.status, "passport_number": "MT000002",
         "passport_expiry_date": student.passport_expiry_date.isoformat()},
    )

    assert (response.status_code, response.url) == (302, case_url(student))
    student.refresh_from_db()
    assert student.passport_number == "MT000002"
    assert state(document) == ("entered", True)
    assert withdrawals(document) == ["approval withdrawn: student.passport_number"]


def business_paper(tmp_path):
    """A made-up business of the father, and an approved paper that prints its name."""
    student = make_case()
    father = student.people.get(role="father")
    business = Business.objects.create(person=father, name="Test Trading One")
    document = approved_paper(student, tmp_path, "subject_business.name", subject_business=business)
    return student, father, business, document


def test_editing_a_business_reopens_a_document_that_prints_it(signed_in, tmp_path):
    student, father, business, document = business_paper(tmp_path)

    response = signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "business", business.pk]),
        {"person": father.pk, "name": "Test Trading Two"},
    )

    assert (response.status_code, response.url) == (302, case_url(student))
    business.refresh_from_db()
    assert business.name == "Test Trading Two"
    assert state(document) == ("entered", True)
    assert withdrawals(document) == ["approval withdrawn: business.name"]


def test_deleting_a_business_reopens_a_document_that_prints_it(signed_in, tmp_path):
    student, father, business, document = business_paper(tmp_path)

    response = signed_in.post(reverse("cases:child_delete", args=[student.pk, "business", business.pk]))

    assert (response.status_code, response.url) == (302, case_url(student))
    assert not Business.objects.filter(pk=business.pk).exists()
    assert state(document) == ("entered", True)
    assert document.subject_business is None
    assert withdrawals(document) == ["approval withdrawn: business.deleted"]


# --- a record edit and the reopening it causes are kept or undone together ---


def test_an_edit_is_rolled_back_when_reopening_the_document_fails(signed_in, approved, monkeypatch):
    student = approved.student
    father = student.people.get(role="father")
    rows_before = AuditLog.objects.count()
    asked = []

    def failing_reopen(document):
        # By now the view has saved the person and written its audit row.
        asked.append(Person.objects.get(pk=father.pk).occupation)
        raise RuntimeError("made up: the document could not be reopened")

    monkeypatch.setattr(staleness, "reopen", failing_reopen)

    with pytest.raises(RuntimeError, match="made up"):
        signed_in.post(
            reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
            {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
             "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Tailor",
             "national_id": "12/TESTAB(N)123456", "sort_order": 1},
        )

    assert asked == ["Tailor"]
    father.refresh_from_db()
    assert father.occupation == "Office worker"
    assert AuditLog.objects.count() == rows_before
    assert state(approved) == ("approved", False)
    assert approved.approved_by is not None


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
