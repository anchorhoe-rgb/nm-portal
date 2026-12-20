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

# --- review fixes ---

from django.db import connection  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402

from cases.forms import PersonForm  # noqa: E402
from cases.models import Business, HistoryEntry  # noqa: E402


def child_url(name, student, kind, obj):
    return reverse(f"cases:{name}", args=[student.pk, kind, obj.pk])


def test_person_holding_accounts_or_businesses_cannot_be_deleted(signed_in):
    student = make_student("Case Student")
    mother = Person.objects.create(student=student, role="mother", name_en="Mother")
    BankAccount.objects.create(person=mother, bank="Test Bank", account_number="1")
    BankAccount.objects.create(person=mother, bank="Test Bank", account_number="2")
    Business.objects.create(person=mother, name="Test Trading")
    url = child_url("child_delete", student, "person", mother)

    shown = signed_in.get(url)
    AuditLog.objects.all().delete()
    posted = signed_in.post(url)

    for response in (shown, posted):
        assert response.status_code == 200
        assert b"holds 2 bank account(s) and 1 business(es)" in response.content
        assert b">Delete</button>" not in response.content
    assert Person.objects.filter(pk=mother.pk).exists()
    assert BankAccount.objects.count() == 2
    assert Business.objects.count() == 1
    assert AuditLog.objects.count() == 0


def test_delete_page_for_a_person_holding_nothing_has_a_delete_button(signed_in):
    student = make_student("Case Student")
    sibling = Person.objects.create(student=student, role="sibling", name_en="Sibling")

    response = signed_in.get(child_url("child_delete", student, "person", sibling))

    assert response.status_code == 200
    assert b">Delete</button>" in response.content
    assert b"holds" not in response.content


def test_opening_the_student_edit_page_logs_a_view(signed_in, user):
    student = make_student("Case Student")

    response = signed_in.get(reverse("cases:student_edit", args=[student.pk]))

    assert response.status_code == 200
    entry = AuditLog.objects.get()
    assert (entry.user, entry.action, entry.target, entry.student) == (
        user,
        "view",
        "student",
        student,
    )


def test_opening_child_edit_and_delete_pages_logs_views(signed_in):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father")
    entry = HistoryEntry.objects.create(student=student, kind="education", place_name="School")

    assert signed_in.get(child_url("child_edit", student, "person", father)).status_code == 200
    assert signed_in.get(child_url("child_delete", student, "history", entry)).status_code == 200

    logged = list(AuditLog.objects.order_by("id").values_list("action", "target", "student"))
    assert logged == [("view", "person", student.pk), ("view", "history", student.pk)]


def test_missing_rows_and_the_empty_add_form_log_no_view(signed_in):
    student = make_student("Case Student")
    other = Person.objects.create(
        student=make_student("Other Student"), role="father", name_en="Other Father"
    )

    assert signed_in.get(reverse("cases:student_edit", args=[student.pk + 100])).status_code == 404
    assert signed_in.get(child_url("child_edit", student, "person", other)).status_code == 404
    assert signed_in.get(child_url("child_delete", student, "person", other)).status_code == 404
    assert signed_in.get(reverse("cases:child_add", args=[student.pk, "person"])).status_code == 200

    assert AuditLog.objects.count() == 0


def _failing_record(*args, **kwargs):
    raise RuntimeError("audit failed")


def test_writes_are_undone_when_the_audit_row_fails(signed_in, monkeypatch):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father")
    sibling = Person.objects.create(student=student, role="sibling", name_en="Sibling")
    monkeypatch.setattr("cases.views.record", _failing_record)

    with pytest.raises(RuntimeError):
        signed_in.post(
            reverse("cases:student_edit", args=[student.pk]),
            {"intake": "2027-10", "status": "active"},
        )
    with pytest.raises(RuntimeError):
        signed_in.post(
            reverse("cases:child_add", args=[student.pk, "person"]),
            {"role": "mother", "name_en": "Mother"},
        )
    with pytest.raises(RuntimeError):
        signed_in.post(
            child_url("child_edit", student, "person", father),
            {"role": "father", "name_en": "FATHER", "occupation": "Merchant", "sort_order": 1},
        )
    with pytest.raises(RuntimeError):
        signed_in.post(child_url("child_delete", student, "person", sibling))

    student.refresh_from_db()
    father.refresh_from_db()
    assert student.intake == "2027-04"
    assert not student.people.filter(role="mother").exists()
    assert father.occupation == ""
    assert Person.objects.filter(pk=sibling.pk).exists()


def test_unchanged_student_save_is_not_logged(signed_in):
    student = make_student("Case Student")
    before = student.updated_at

    response = signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-04", "status": "active"},
    )

    student.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == detail(student)
    assert student.updated_at == before
    assert AuditLog.objects.count() == 0


def test_unchanged_person_save_is_not_logged(signed_in):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father", sort_order=1)

    response = signed_in.post(
        child_url("child_edit", student, "person", father),
        {"role": "father", "name_en": "FATHER", "sort_order": 1},
    )

    assert response.status_code == 302
    assert response["Location"] == detail(student)
    assert AuditLog.objects.count() == 0


def test_sort_order_is_not_on_the_add_form_or_the_applicant_form():
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father", sort_order=1)

    assert "sort_order" not in PersonForm(student=student).fields
    assert "sort_order" not in PersonForm(student=student, instance=student.applicant).fields
    assert "sort_order" in PersonForm(student=student, instance=father).fields


def test_the_applicant_keeps_sort_order_zero_when_edited(signed_in):
    student = make_student("Case Student")
    applicant = student.applicant

    response = signed_in.post(
        child_url("child_edit", student, "person", applicant),
        {"role": "self", "name_en": "Case Student", "occupation": "Student", "sort_order": 5},
    )

    applicant.refresh_from_db()
    assert response.status_code == 302
    assert (applicant.occupation, applicant.sort_order) == ("Student", 0)


def test_family_member_sort_order_must_be_at_least_one(signed_in):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father", sort_order=1)

    response = signed_in.post(
        child_url("child_edit", student, "person", father),
        {"role": "father", "name_en": "FATHER", "sort_order": 0},
    )

    father.refresh_from_db()
    assert response.status_code == 200
    assert response.context["form"].errors["sort_order"]
    assert father.sort_order == 1


def test_person_name_too_long_after_capitals_is_a_form_error():
    student = make_student("Case Student")
    data = {"role": "father", "name_en": "\u00df" * 150}

    form = PersonForm(data, student=student)

    assert not form.is_valid()
    assert "name_en" in form.errors


def test_person_form_normalises_the_name():
    student = make_student("Case Student")

    form = PersonForm({"role": "father", "name_en": "  test   father "}, student=student)

    assert form.is_valid()
    assert form.cleaned_data["name_en"] == "TEST FATHER"


def test_case_record_reads_the_people_once(signed_in):
    student = make_student("Case Student")
    Person.objects.create(student=student, role="father", name_en="Father")

    with CaptureQueriesContext(connection) as queries:
        response = signed_in.get(detail(student))

    assert response.status_code == 200
    people_reads = [q for q in queries if 'FROM "cases_person"' in q["sql"]]
    assert len(people_reads) == 1


def test_student_list_strips_the_intake_and_escapes_page_links(signed_in):
    Student.objects.bulk_create([Student(intake="2027-10") for _ in range(51)])

    response = signed_in.get(reverse("cases:student_list"), {"intake": " 2027-10 "})

    assert response.context["intake"] == "2027-10"
    assert b"?page=2&amp;q=&amp;intake=2027-10" in response.content


def _family_by_hand(signed_in):
    """A case whose two siblings were put in reverse order by hand."""
    student = make_student("Case Student")
    add = reverse("cases:child_add", args=[student.pk, "person"])
    signed_in.post(add, {"role": "sibling", "name_en": "Older", "birth_date": "2001-01-01"})
    signed_in.post(add, {"role": "sibling", "name_en": "Younger", "birth_date": "2005-01-01"})
    older = Person.objects.get(name_en="OLDER")
    younger = Person.objects.get(name_en="YOUNGER")
    for person, position in ((younger, 1), (older, 2)):
        signed_in.post(
            child_url("child_edit", student, "person", person),
            {
                "role": "sibling",
                "name_en": person.name_en,
                "birth_date": person.birth_date.isoformat(),
                "sort_order": position,
            },
        )
    return student, older, younger


def _names_in_order(student):
    return [p.name_en for p in student.people.exclude(role=Person.Role.SELF)]


def test_setting_the_order_by_hand_is_remembered_on_the_case(signed_in):
    student, _, _ = _family_by_hand(signed_in)

    student.refresh_from_db()
    assert student.family_order_by_hand is True
    assert _names_in_order(student) == ["YOUNGER", "OLDER"]


def test_a_new_case_is_not_ordered_by_hand(signed_in):
    assert make_student("Case Student").family_order_by_hand is False


def test_hand_order_is_kept_when_a_birth_date_or_role_changes_later(signed_in):
    student, older, _ = _family_by_hand(signed_in)

    signed_in.post(
        child_url("child_edit", student, "person", older),
        {"role": "father", "name_en": "OLDER", "birth_date": "1970-01-01", "sort_order": 2},
    )

    assert _names_in_order(student) == ["YOUNGER", "OLDER"]


def test_hand_order_is_kept_when_a_person_is_added_and_they_go_last(signed_in):
    student, _, _ = _family_by_hand(signed_in)

    signed_in.post(
        reverse("cases:child_add", args=[student.pk, "person"]),
        {"role": "father", "name_en": "Father", "birth_date": "1970-01-01"},
    )

    assert _names_in_order(student) == ["YOUNGER", "OLDER", "FATHER"]
    assert Person.objects.get(name_en="FATHER").sort_order == 3


def _reset_url(student):
    return reverse("cases:family_order_reset", args=[student.pk])


def test_reset_returns_the_family_to_automatic_order_and_logs_it(signed_in):
    student, older, _ = _family_by_hand(signed_in)

    response = signed_in.post(_reset_url(student))

    assert response.status_code == 302
    assert response["Location"] == detail(student)
    student.refresh_from_db()
    assert student.family_order_by_hand is False
    assert _names_in_order(student) == ["OLDER", "YOUNGER"]
    log = AuditLog.objects.filter(student=student, action="update", target="student").last()
    assert log.detail == "family order reset"

    # Automatic again: a later birth date edit re-sorts the family.
    signed_in.post(
        child_url("child_edit", student, "person", older),
        {"role": "sibling", "name_en": "OLDER", "birth_date": "2009-01-01", "sort_order": 1},
    )
    assert _names_in_order(student) == ["YOUNGER", "OLDER"]


def test_reset_needs_a_post_and_a_signed_in_user(signed_in, client):
    student, _, _ = _family_by_hand(signed_in)

    assert signed_in.get(_reset_url(student)).status_code == 405
    signed_in.logout()
    assert client.post(_reset_url(student)).status_code == 302
    student.refresh_from_db()
    assert student.family_order_by_hand is True


def test_reset_button_shows_only_for_a_family_ordered_by_hand(signed_in):
    plain = make_student("Plain Student")
    by_hand, _, _ = _family_by_hand(signed_in)

    assert _reset_url(plain).encode() not in signed_in.get(detail(plain)).content
    assert _reset_url(by_hand).encode() in signed_in.get(detail(by_hand)).content


# --- documents ---

from documents import workflow  # noqa: E402
from documents.models import GeneratedFile  # noqa: E402

from .factories import add_template, make_case, personal_record, translator  # noqa: E402
from .office import para  # noqa: E402


def test_an_application_that_has_documents_cannot_be_deleted(signed_in):
    student = make_case()
    document = personal_record(student)
    url = child_url("child_delete", student, "application", document.application)

    shown = signed_in.get(url)
    AuditLog.objects.all().delete()
    posted = signed_in.post(url)

    for response in (shown, posted):
        assert response.status_code == 200
        assert "This application has 1 document(s)." in response.content.decode()
        assert '<button type="submit">Delete</button>' not in response.content.decode()
    assert Application.objects.filter(pk=document.application.pk).exists()
    assert not AuditLog.objects.filter(action="delete").exists()


def test_an_application_with_no_documents_can_be_deleted(signed_in):
    student = make_case()
    application = student.applications.first()

    response = signed_in.post(child_url("child_delete", student, "application", application))

    assert response.status_code == 302
    assert not Application.objects.filter(pk=application.pk).exists()
    assert AuditLog.objects.filter(action="delete", target="application").count() == 1


KEEPS_ITS_SCHOOL = (
    "An application that has documents keeps its school. "
    "Add a new application for the other school."
)


def _approved_form_with_a_file(tmp_path):
    """An approved personal record with one generated file."""
    document = personal_record(make_case())
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, translator())
    generated = GeneratedFile.objects.create(
        document=document, template=template, office_file="x.docx"
    )
    return document, generated


def test_the_school_of_an_application_that_has_documents_cannot_be_changed(signed_in, tmp_path):
    document, generated = _approved_form_with_a_file(tmp_path)
    application = document.application
    school = application.school
    other = School.objects.create(name="Test Other School")
    AuditLog.objects.all().delete()

    response = signed_in.post(
        child_url("child_edit", document.student, "application", application),
        {"school": other.pk, "status": "preparing"},
    )

    assert response.status_code == 200
    assert response.context["form"].errors == {"school": [KEEPS_ITS_SCHOOL]}
    application.refresh_from_db()
    document.refresh_from_db()
    generated.refresh_from_db()
    assert application.school == school
    assert (document.status, generated.out_of_date) == ("approved", False)
    assert not AuditLog.objects.filter(action="update").exists()


def test_an_application_that_has_documents_can_still_be_edited(signed_in, tmp_path):
    document, generated = _approved_form_with_a_file(tmp_path)
    application = document.application

    response = signed_in.post(
        child_url("child_edit", document.student, "application", application),
        {"school": application.school.pk, "status": "submitted"},
    )

    assert response.status_code == 302
    application.refresh_from_db()
    document.refresh_from_db()
    generated.refresh_from_db()
    assert application.status == "submitted"
    assert (document.status, generated.out_of_date) == ("approved", False)


def test_the_school_of_an_application_with_no_documents_can_be_changed(signed_in):
    student = make_case()
    application = student.applications.first()
    other = School.objects.create(name="Test Other School")

    response = signed_in.post(
        child_url("child_edit", student, "application", application),
        {"school": other.pk, "status": "preparing"},
    )

    assert response.status_code == 302
    application.refresh_from_db()
    assert application.school == other
