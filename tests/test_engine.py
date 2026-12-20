import datetime
import warnings
import zipfile
from xml.etree import ElementTree

import pytest

from documents.filling.engine import fill
from documents.filling.package import NotOffice

from .office import (
    BINARY,
    FIELDS,
    document_xml,
    make_docx,
    make_xlsx,
    para,
    read_part,
    row,
    sheet_xml,
    table,
    text_of,
)

SCALARS = {"applicant_name": "TEST PERSON ONE", "birth_date": datetime.date(2003, 5, 17)}
GROUPS = {
    "family": [{"name_en": "TEST PERSON TWO", "birth_date": None}],
    "years": [{"label": "2008-2009", "income": 12000}, {"label": "2009-2010", "income": 13000}],
}


def test_fills_a_word_file_and_leaves_other_parts_alone(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("{{applicant_name}}") + table(row("{{family.name_en}}")))
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, SCALARS, GROUPS)

    assert report.ok
    document = text_of(dst, "word/document.xml")
    assert "TEST PERSON ONE" in document and "TEST PERSON TWO" in document
    assert read_part(dst, "word/media/image1.bin") == BINARY
    with zipfile.ZipFile(src) as before, zipfile.ZipFile(dst) as after:
        assert before.namelist() == after.namelist()


def test_fills_an_excel_file_with_text_numbers_and_the_drawing(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx",
        ["{{years.1.label}}", "{{years.1.income}}"],
        {"A1": 0, "B1": 1},
        drawing="Seal of {{applicant_name}}",
    )
    dst = tmp_path / "out.xlsx"

    report = fill(src, "in.xlsx", dst, FIELDS, SCALARS, GROUPS)

    assert report.ok
    assert "<t>2008-2009</t>" in text_of(dst, "xl/sharedStrings.xml")
    assert '<c r="B1" s="2"><v>12000</v></c>' in text_of(dst, "xl/worksheets/sheet1.xml")
    assert "Seal of TEST PERSON ONE" in text_of(dst, "xl/drawings/drawing1.xml")
    assert read_part(dst, "xl/printerSettings/printerSettings1.bin") == BINARY
    assert read_part(dst, "xl/workbook.xml") == read_part(src, "xl/workbook.xml")


def test_reads_the_template_from_an_open_file(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("{{applicant_name}}"))

    with open(src, "rb") as handle:
        report = fill(handle, "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)

    assert report.ok


@pytest.mark.parametrize(
    "body, scalars, expected",
    [
        (para("{{shoe_size}}"), SCALARS, "unknown field: {{shoe_size}}"),
        (para("{{applicant", "_name}}"), SCALARS, "split across text runs"),
        (para("{{applicant_name}}"), {"applicant_name": ""}, "required value is missing: applicant_name"),
    ],
)
def test_a_problem_is_reported_and_nothing_is_written(tmp_path, body, scalars, expected):
    src = make_docx(tmp_path / "in.docx", body)
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, scalars, GROUPS)

    assert not report.ok
    assert any(expected in message for message in report.messages()), report.messages()
    assert not dst.exists()


def test_other_kinds_of_file_are_refused(tmp_path):
    (tmp_path / "in.txt").write_text("hello")

    with pytest.raises(NotOffice):
        fill(tmp_path / "in.txt", "in.txt", tmp_path / "out.txt", FIELDS, SCALARS, GROUPS)
    with pytest.raises(NotOffice):
        fill(tmp_path / "in.txt", "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)


NESTED = table("<w:tr><w:tc>" + table(row("x")) + "</w:tc></w:tr>")


@pytest.mark.parametrize(
    "body, expected",
    [
        # A table inside a repeating row, and a repeating row inside an inner table.
        (table("<w:tr><w:tc>" + para("{{family.name_en}}") + table(row("x")) + "</w:tc></w:tr>"), "nested tables"),
        (table("<w:tr><w:tc>" + table(row("{{family.name_en}}")) + "</w:tc></w:tr>"), "nested tables"),
        (table(row("{{family.name_en}}", "{{years.label}}")), "two repeating groups"),
        (para("{{family.name_en}}"), "{{family.name_en}} must be inside a table row"),
        (para("{{applicant_name|nosuch}}"), "unknown formatter"),
        (para("{{applicant_name|year}}"), "|year is for date fields"),
        (para("{{birth_date|upper}}"), "|upper is for text fields"),
    ],
)
def test_a_word_file_the_filler_cannot_fill_correctly_is_refused(tmp_path, body, expected):
    src = make_docx(tmp_path / "in.docx", body)
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, SCALARS, GROUPS)

    assert not report.ok
    assert any(expected in message for message in report.messages()), report.messages()
    assert not dst.exists()


def test_a_nested_table_is_filled_when_no_row_repeats(tmp_path):
    src = make_docx(tmp_path / "in.docx", NESTED + para("{{applicant_name}}") + table(row("{{years.1.label}}")))
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, SCALARS, GROUPS)

    assert report.ok
    document = text_of(dst, "word/document.xml")
    ElementTree.fromstring(document)
    assert "TEST PERSON ONE" in document and "2008-2009" in document


def test_a_problem_names_the_part_it_is_in(tmp_path):
    header = document_xml(para("{{applicant", "_name}}"))
    src = make_docx(tmp_path / "in.docx", para("x"), extra={"word/header2.xml": header})

    report = fill(src, "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)

    assert any(message.startswith("word/header2.xml: ") for message in report.messages()), report.messages()


def test_a_file_that_does_not_match_its_name_is_refused(tmp_path):
    src = make_xlsx(tmp_path / "in.xlsx", ["{{applicant_name}}"], {"A1": 0})
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, SCALARS, GROUPS)

    assert any("does not match its name" in message for message in report.messages()), report.messages()
    assert not dst.exists()


@pytest.mark.parametrize(
    "items, cells, expected",
    [
        (["{{family.name_en}}"], {"A1": 0}, "not supported in Excel"),
        # An entry that is not counted would move the number to another cell.
        (['<si xml:space="preserve"><t>x</t></si>', "{{years.1.income}}"], {"A1": 0, "B1": 1}, "cannot read"),
        # The formula would keep the total it was saved with.
        (["{{years.1.income}}"], {"A1": 0, "B1": "=A1*2"}, "formulas"),
    ],
)
def test_an_excel_file_the_filler_cannot_fill_correctly_is_refused(tmp_path, items, cells, expected):
    src = make_xlsx(tmp_path / "in.xlsx", items, cells)
    dst = tmp_path / "out.xlsx"

    report = fill(src, "in.xlsx", dst, FIELDS, SCALARS, GROUPS)

    assert not report.ok
    assert any(expected in message for message in report.messages()), report.messages()
    assert not dst.exists()


def test_a_formula_is_allowed_when_no_number_is_filled(tmp_path):
    src = make_xlsx(tmp_path / "in.xlsx", ["{{years.1.label}}"], {"A1": 0, "B1": "=1+1"})

    assert fill(src, "in.xlsx", tmp_path / "out.xlsx", FIELDS, SCALARS, GROUPS).ok


def test_a_number_is_written_into_a_sheet_of_any_name(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx",
        ["{{years.1.income}}"],
        {"A1": "1"},
        extra={"xl/worksheets/data.xml": sheet_xml({"A1": 0})},
    )
    dst = tmp_path / "out.xlsx"

    assert fill(src, "in.xlsx", dst, FIELDS, SCALARS, GROUPS).ok
    assert '<c r="A1" s="2"><v>12000</v></c>' in text_of(dst, "xl/worksheets/data.xml")


def test_a_file_with_two_parts_of_one_name_is_refused(tmp_path):
    src = tmp_path / "in.docx"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(src, "w") as archive:
            archive.writestr("word/document.xml", document_xml(para("x")))
            archive.writestr("word/document.xml", document_xml(para("y")))

    with pytest.raises(NotOffice):
        fill(src, "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)
