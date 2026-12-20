import datetime
from decimal import Decimal

import pytest

from documents.filling.excel import fill_drawing, fill_shared_strings, fill_sheet
from documents.filling.values import Values

from .office import FIELDS, drawing_xml, shared_strings_xml, sheet_xml

GROUPS = {
    "years": [
        {"label": "2008-2009", "income": 12000, "rate": Decimal("5.50")},
        {"label": "2009-2010", "income": None, "rate": None},
    ]
}
WITH_GUIDE = '<si><t>名前 {{applicant_name}}</t><rPh sb="0" eb="2"><t>ナマエ</t></rPh><phoneticPr fontId="1"/></si>'
UNTOUCHED = '<si><t>年収</t><rPh sb="0" eb="2"><t>ネンシュウ</t></rPh><phoneticPr fontId="1"/></si>'


def values(scalars=None):
    return Values(FIELDS, scalars or {}, GROUPS)


def test_text_is_replaced_in_shared_strings():
    xml = shared_strings_xml(["Date: {{issue_date|dmy_slash}}", "{{years.1.label}} and {{years.2.label}}"])

    result, numbers = fill_shared_strings(xml, values({"issue_date": datetime.date(2011, 8, 20)}))

    assert "<t>Date: 20/8/2011</t>" in result
    assert "<t>2008-2009 and 2009-2010</t>" in result
    assert numbers == {}


def test_a_number_placeholder_alone_in_a_string_becomes_a_number_cell():
    strings = shared_strings_xml(["Income", "{{years.1.income}}", "{{years.1.rate}}"])
    sheet = sheet_xml({"A1": 0, "B1": 1, "C1": 2, "D1": "1"})

    strings, numbers = fill_shared_strings(strings, values())
    sheet = fill_sheet(sheet, numbers)

    assert numbers == {1: "12000", 2: "5.50"}
    assert '<c r="B1" s="2"><v>12000</v></c>' in sheet
    assert '<c r="C1" s="2"><v>5.50</v></c>' in sheet
    assert '<c r="A1" s="2" t="s"><v>0</v></c>' in sheet
    assert '<c r="D1" s="2"><v>1</v></c>' in sheet
    assert "{{" not in strings


def test_a_number_with_no_value_stays_an_empty_text_cell():
    strings = shared_strings_xml(["{{years.2.income}}"])

    strings, numbers = fill_shared_strings(strings, values())

    assert numbers == {}
    assert "<si><t></t></si>" in strings


def test_a_number_inside_a_sentence_is_written_as_text():
    strings, numbers = fill_shared_strings(shared_strings_xml(["Total {{years.1.income}}"]), values())

    assert numbers == {}
    assert "<t>Total 12000</t>" in strings


def test_a_changed_string_loses_its_phonetic_guide_and_others_keep_theirs():
    xml = shared_strings_xml([WITH_GUIDE, UNTOUCHED])

    result, _ = fill_shared_strings(xml, values({"applicant_name": "TEST PERSON ONE"}))

    assert "<si><t>名前 TEST PERSON ONE</t></si>" in result
    assert UNTOUCHED in result


def test_text_in_a_drawing_is_replaced():
    result = fill_drawing(drawing_xml("Seal of {{applicant_name}}"), values({"applicant_name": "A & B"}))

    assert "<a:t>Seal of A &amp; B</a:t>" in result


def test_zero_is_a_number_and_becomes_a_number_cell():
    groups = {"years": [{"label": "x", "income": 0, "rate": Decimal("0")}]}
    strings = shared_strings_xml(["{{years.1.income}}", "{{years.1.rate}}"])

    _, numbers = fill_shared_strings(strings, Values(FIELDS, {}, groups))

    assert numbers == {0: "0", 1: "0"}


@pytest.mark.parametrize(
    "income, written",
    [
        ("12,000", "12,000"),
        ("1<2&3", "1&lt;2&amp;3"),
        (True, "True"),
        (1e22, "1e+22"),
    ],
)
def test_what_is_not_a_number_is_never_put_in_a_number_cell(income, written):
    # A number cell is not escaped. Text that got into a number field is
    # written as text, so it can neither break the sheet nor pass as a figure.
    groups = {"years": [{"label": "x", "income": income, "rate": Decimal("NaN")}]}
    strings = shared_strings_xml(["{{years.1.income}}", "{{years.1.rate}}"])

    result, numbers = fill_shared_strings(strings, Values(FIELDS, {}, groups))

    assert numbers == {}
    assert f"<t>{written}</t>" in result
    assert "<t>NaN</t>" in result


def test_text_in_a_shared_string_is_escaped():
    result, _ = fill_shared_strings(shared_strings_xml(["{{applicant_name}}"]), values({"applicant_name": "A & <B>"}))

    assert "<t>A &amp; &lt;B&gt;</t>" in result
