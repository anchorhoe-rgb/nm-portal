import datetime
from decimal import Decimal

import pytest

from documents.fieldlist import missing_required, parse_value, parse_values, to_native

from .office import FIELDS

RAW = {
    "issue_date": "2011-08-20",
    "years": [
        {"label": " 2008-2009 ", "income": "12,000", "rate": "5.50"},
        {"label": "2009-2010", "income": "", "rate": ""},
    ],
}


def test_typed_values_are_parsed_into_what_is_stored():
    clean, errors = parse_values(FIELDS, RAW)

    assert errors == {}
    assert clean == {
        "issue_date": "2011-08-20",
        "years": [
            {"label": "2008-2009", "income": 12000, "rate": "5.50"},
            {"label": "2009-2010", "income": None, "rate": None},
        ],
    }


def test_parsing_stored_values_again_changes_nothing():
    clean, _ = parse_values(FIELDS, RAW)

    assert parse_values(FIELDS, clean) == (clean, {})


@pytest.mark.parametrize(
    "raw, key",
    [
        ({"issue_date": "20/8/2011", "years": RAW["years"]}, "issue_date"),
        ({"years": [RAW["years"][0], {"label": "x", "income": "12.5"}]}, "years.2.income"),
        ({"years": [RAW["years"][0], {"label": "x", "rate": "about five"}]}, "years.2.rate"),
        ({"years": [RAW["years"][0]]}, "years"),
        ({"years": "2010"}, "years"),
        ({"years": RAW["years"], "shoe_size": "9"}, "shoe_size"),
        ({"years": RAW["years"], "applicant_name": "TYPED OVER THE RECORD"}, "applicant_name"),
        ({"years": [RAW["years"][0], {"label": "x", "colour": "red"}]}, "years.2.colour"),
    ],
)
def test_values_that_do_not_fit_the_field_list_are_rejected(raw, key):
    _, errors = parse_values(FIELDS, raw)

    assert key in errors


@pytest.mark.parametrize(
    "type_, typed, stored",
    [
        ("integer", "12,000", 12000),
        ("integer", "1,234,567", 1234567),
        ("integer", "-40", -40),
        ("decimal", "1,234,567.50", "1234567.50"),
        ("decimal", "5.50", "5.50"),
        ("decimal", ".5", "0.5"),
        ("decimal", "12", "12"),
    ],
)
def test_numbers_typed_with_grouping_commas_are_stored_exactly(type_, typed, stored):
    assert parse_value(type_, typed) == stored


@pytest.mark.parametrize(
    "type_, typed",
    [
        ("integer", "12,5"),
        ("integer", "12,00"),
        ("integer", "1,2345"),
        ("integer", ",500"),
        ("integer", "1_000"),
        ("integer", "1e3"),
        ("decimal", "5,50"),
        ("decimal", "1,00.5"),
        ("decimal", "1e3"),
        ("decimal", "1E-2"),
        ("decimal", "1e999999999"),
        ("decimal", "1_000"),
        ("decimal", "NaN"),
        ("decimal", "Infinity"),
        ("decimal", "."),
    ],
)
def test_text_that_is_not_a_plain_number_is_refused_not_guessed(type_, typed):
    with pytest.raises(ValueError):
        parse_value(type_, typed)


def test_a_date_is_stored_as_year_month_day():
    assert parse_value("date", "2011-08-20") == "2011-08-20"
    assert parse_value("date", datetime.date(2011, 8, 20)) == "2011-08-20"


@pytest.mark.parametrize(
    "value",
    [
        datetime.datetime(2011, 8, 20, 9, 30),
        "2011-08-20T09:30:00",
        "20110820",
        "2011-W33-6",
        "2011-02-30",
        "20/8/2011",
        20110820,
    ],
)
def test_anything_but_a_plain_date_is_refused(value):
    with pytest.raises(ValueError):
        parse_value("date", value)


def test_stored_values_become_python_values():
    assert to_native("date", "2011-08-20") == datetime.date(2011, 8, 20)
    assert to_native("decimal", "5.50") == Decimal("5.50")
    assert to_native("integer", 12000) == 12000
    assert to_native("date", None) is None


def test_missing_required_values_are_listed_by_key():
    scalars = {"applicant_name": "", "birth_date": None}
    groups = {"family": [], "years": [{"label": "2008-2009", "income": None}]}

    assert missing_required(FIELDS, scalars, groups) == ["applicant_name", "years", "years.1.income"]
