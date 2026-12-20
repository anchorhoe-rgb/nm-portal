import datetime
from decimal import Decimal

import pytest

from documents.formatters import FORMATTERS, FormatError, render

DAY = datetime.date(2027, 3, 5)


@pytest.mark.parametrize(
    "formatter, expected",
    [
        ("year", "2027"),
        ("month2", "03"),
        ("day2", "05"),
        ("ymd_slash", "2027/3/5"),
        ("dmy_slash", "5/3/2027"),
        ("jp_date", "2027年3月5日"),
    ],
)
def test_date_formatters(formatter, expected):
    assert render(DAY, formatter) == expected


def test_upper():
    assert render("Example Company", "upper") == "EXAMPLE COMPANY"


@pytest.mark.parametrize("formatter", sorted(FORMATTERS))
def test_an_empty_value_is_written_as_nothing(formatter):
    assert render(None, formatter) == ""
    assert render("", formatter) == ""


def test_without_a_formatter_values_are_written_plainly():
    assert render("Test") == "Test"
    assert render(12000) == "12000"
    assert render(Decimal("5.50")) == "5.50"
    assert render(Decimal("1E+3")) == "1000"
    assert render(DAY) == "2027-03-05"


def test_a_date_formatter_refuses_text():
    with pytest.raises(FormatError):
        render("2027-03-05", "year")


def test_each_formatter_says_which_type_it_is_for():
    assert {f.for_type for f in FORMATTERS.values()} == {"date", "text"}
