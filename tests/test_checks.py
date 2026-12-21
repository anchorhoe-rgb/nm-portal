import copy
import datetime

import pytest
from django.utils import timezone

from cases.models import HistoryEntry, School
from documents import checks
from documents.models import Document, DocumentType, Variant

from .factories import make_case, personal_record
from .office import FIELDS

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return personal_record(make_case())


def codes(document, level=None):
    return [r.code for r in checks.run(document) if level in (None, r.level)]


def test_a_complete_case_has_no_results(document):
    assert checks.run(document) == []


def test_an_empty_required_field_blocks(document):
    applicant = document.student.applicant
    applicant.address = ""
    applicant.save()

    results = checks.run(document)

    assert [(r.level, r.code, r.field) for r in results] == [
        ("blocking", "required_empty", "applicant_address")
    ]
    assert "applicant_address" in results[0].message


def test_a_case_with_no_family_is_missing_the_first_family_row(document):
    document.student.people.exclude(role="self").delete()

    fields = [r.field for r in checks.run(document) if r.code == "required_empty"]

    assert fields == ["family.1.name_en", "family.1.relationship"]


@pytest.mark.parametrize("sponsors, expected", [(0, True), (1, False), (2, True)])
def test_the_case_must_have_exactly_one_sponsor(document, sponsors, expected):
    people = list(document.student.people.exclude(role="self"))
    for position, person in enumerate(people):
        person.is_sponsor = position < sponsors
        person.save()

    assert ("one_sponsor" in codes(document, "blocking")) is expected


@pytest.mark.parametrize("days, expected", [(30, True), (365, True), (366, False), (-10, True)])
def test_a_passport_that_expires_within_a_year_warns(document, days, expected):
    student = document.student
    student.passport_expiry_date = timezone.localdate() + datetime.timedelta(days=days)
    student.save()

    assert ("passport_expiry" in codes(document, "warning")) is expected


def test_no_passport_date_is_not_a_warning(document):
    document.student.passport_expiry_date = None
    document.student.save()

    assert "passport_expiry" not in codes(document)


def test_a_translation_is_not_warned_about_the_passport():
    document = translation({})
    document.student.passport_expiry_date = timezone.localdate() + datetime.timedelta(days=30)
    document.student.save()

    assert "passport_expiry" not in codes(document)


def test_a_gap_in_education_warns(document):
    HistoryEntry.objects.create(
        student=document.student, kind="education", place_name="Test Graduate School",
        start_date=datetime.date(2027, 6, 1),
    )

    results = [r for r in checks.run(document) if r.code == "education_gap"]

    assert [r.level for r in results] == ["warning"]
    assert "63 months between education entries 2 and 3" in results[0].message


@pytest.mark.parametrize(
    "start, expected",
    [(datetime.date(2022, 9, 30), False), (datetime.date(2022, 10, 1), True)],
    ids=["6 months", "7 months"],
)
def test_a_gap_warns_only_when_it_is_longer_than_six_months(document, start, expected):
    # The entry before it ended on 1 March 2022. Months are counted by the
    # calendar: September is 6 months after March whatever the day.
    HistoryEntry.objects.create(
        student=document.student, kind="education", place_name="Test Graduate School", start_date=start,
    )

    messages = [r.message for r in checks.run(document) if r.code == "education_gap"]

    assert messages == (
        ["There are 7 months between education entries 2 and 3."] if expected else []
    )


def test_an_entry_with_no_end_date_is_not_measured(document):
    document.student.history.filter(place_name="Test University").update(end_date=None)
    HistoryEntry.objects.create(
        student=document.student, kind="education", place_name="Test Graduate School",
        start_date=datetime.date(2030, 6, 1),
    )

    assert "education_gap" not in codes(document)


def test_a_school_holiday_or_a_job_is_not_a_gap(document):
    HistoryEntry.objects.create(
        student=document.student, kind="employment", place_name="Test Company",
        start_date=datetime.date(2028, 1, 1),
    )

    assert "education_gap" not in codes(document)


def test_blocking_picks_out_the_results_that_stop_generation(document):
    document.student.people.update(is_sponsor=False)
    document.student.passport_expiry_date = timezone.localdate()
    document.student.save()

    results = checks.run(document)

    assert {r.level for r in results} == {"blocking", "warning"}
    assert [r.code for r in checks.blocking(results)] == ["one_sponsor"]


# --- too many rows ---


def add_jobs(student, count):
    HistoryEntry.objects.bulk_create(
        HistoryEntry(student=student, kind="employment", place_name=f"Test Company {number}")
        for number in range(1, count + 1)
    )


def test_more_rows_than_the_form_holds_blocks_and_names_the_group(document):
    add_jobs(document.student, 31)

    results = checks.run(document)

    assert [(r.level, r.code, r.field) for r in results] == [
        ("blocking", "too_many_rows", "employment")
    ]
    assert results[0].message == "There are more rows than the form holds: employment (at most 30)."


def test_exactly_as_many_rows_as_the_form_holds_is_fine(document):
    add_jobs(document.student, 30)

    assert checks.run(document) == []


# --- a school form on the wrong school ---


def test_a_school_form_for_another_school_than_its_application_blocks(document):
    application = document.application
    application.school = School.objects.create(name="Test Other School")
    application.save()

    results = checks.run(document)

    assert [(r.level, r.code, r.field) for r in results] == [("blocking", "wrong_school", "")]
    assert results[0].message == "This form belongs to a different school than its application."


def test_a_school_form_for_the_school_of_its_application_is_fine(document):
    assert document.variant.school_id == document.application.school_id
    assert "wrong_school" not in codes(document)


def test_a_document_with_no_application_is_not_asked_about_the_school():
    assert "wrong_school" not in codes(translation({}))


# --- a school form with no application ---


def test_a_school_form_with_no_application_blocks(document):
    document.application = None

    results = checks.run(document)

    assert [(r.level, r.code, r.field) for r in results] == [("blocking", "no_application", "")]
    assert results[0].message == (
        "This school form has no application. It has to be made again from the application it is for."
    )


def test_a_translation_with_no_application_is_not_asked_for_one():
    document = translation(copy.deepcopy(GOOD_VALUES))

    assert document.application_id is None
    assert "no_application" not in codes(document)


# --- stored values that no longer fit the field list ---

GOOD_VALUES = {
    "issue_date": "2011-08-20",
    "years": [
        {"label": "2008-2009", "income": 12000, "rate": "5.50"},
        {"label": "2009-2010", "income": 13000, "rate": None},
    ],
}


def translation(values):
    """A made-up translation whose field list has typed fields."""
    kind = DocumentType.objects.create(code="test-translation", name="Test", kind="translation")
    variant = Variant.objects.create(document_type=kind, name="standard", field_list=FIELDS)
    return Document(student=make_case(), document_type=kind, variant=variant, values=values)


def changed(**replaced):
    return {**copy.deepcopy(GOOD_VALUES), **replaced}


def years(**replaced):
    rows = copy.deepcopy(GOOD_VALUES["years"])
    rows[0].update(replaced)
    return rows


def test_stored_values_as_the_entry_screen_saves_them_fit():
    assert checks.run(translation(copy.deepcopy(GOOD_VALUES))) == []


def test_a_document_with_nothing_entered_yet_is_not_malformed():
    assert "stored_values" not in codes(translation({}))


def test_a_typed_field_with_no_stored_value_yet_is_not_malformed():
    assert "stored_values" not in codes(translation({"years": copy.deepcopy(GOOD_VALUES["years"])}))


@pytest.mark.parametrize(
    "values",
    [
        changed(issue_date="20/8/2011"),
        changed(issue_date=20110820),
        changed(issue_date="20110820"),
        changed(years=years(rate="NaN")),
        changed(years=years(rate=5.5)),
        changed(years=years(income="12000")),
        changed(years="2008-2009"),
        changed(years=None),
        changed(years=[GOOD_VALUES["years"][0], "2009-2010"]),
        changed(years=GOOD_VALUES["years"][:1]),
        changed(years=[{"label": "2008-2009"}, {"label": "2009-2010"}]),
        changed(applicant_name="TEST PERSON NINE"),
        changed(no_such_field="x"),
        ["2011-08-20"],
        "2011-08-20",
        None,
    ],
    ids=[
        "bad date", "date as a number", "date without dashes", "NaN", "float",
        "whole number as text", "group as text", "group as null", "row not a mapping",
        "too few rows", "row with a field missing", "a field the record fills",
        "unknown field", "values as a list", "values as text", "values as null",
    ],
)
def test_stored_values_that_do_not_fit_block_and_nothing_else_is_run(values):
    results = checks.run(translation(values))

    assert [(r.level, r.code, r.field) for r in results] == [("blocking", "stored_values", "")]
    assert results[0].message == (
        "The values stored for this document do not fit its field list. "
        "They have to be entered again or corrected by an administrator."
    )


def test_stored_values_that_do_not_fit_are_the_only_result_when_more_is_wrong(document):
    document.student.people.update(is_sponsor=False)
    assert codes(document) == ["one_sponsor"]

    document.values = {"applicant_name": "TEST PERSON NINE"}

    assert codes(document) == ["stored_values"]


def test_stored_values_on_a_form_with_nothing_to_type_block(document):
    document.values = {"applicant_name": "TEST PERSON NINE"}

    assert codes(document) == ["stored_values"]
