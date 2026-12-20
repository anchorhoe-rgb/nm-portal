import pytest

from documents.filling.validate import validate_template

from .office import FIELDS, make_docx, make_xlsx, para, row, table
from .test_inspect import BLOCKED_EXCEL, BLOCKED_WORD

GOOD = (
    para("{{applicant_name}} {{birth_date|year}} {{issue_date|jp_date}} {{translator_name}}")
    + table(row("{{family.name_en}}", "{{family.birth_date|ymd_slash}}"))
    + para("{{years.1.label}} {{years.2.income}}")
)


def test_a_good_word_template_passes_and_lists_its_placeholders(tmp_path):
    src = make_docx(tmp_path / "t.docx", GOOD)

    report = validate_template(src, "t.docx", FIELDS)

    assert report.ok, report.errors
    assert report.placeholders == [
        "applicant_name", "birth_date", "family.birth_date", "family.name_en",
        "issue_date", "translator_name", "years.1.label", "years.2.income",
    ]
    assert report.unused == []


def test_fields_the_template_never_prints_are_listed(tmp_path):
    src = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"))

    report = validate_template(src, "t.docx", FIELDS)

    assert report.ok
    assert report.unused == ["birth_date", "issue_date", "family", "years"]


@pytest.mark.parametrize(
    "body, expected",
    [
        (para("{{shoe_size}}"), "not in the field list"),
        (para("{{family.shoe_size}}"), "not in the field list"),
        (para("{{applicant", "_name}}"), "split across text runs"),
        (para("{{birth_date}}"), "needs a formatter"),
        (para("{{birth_date|shout}}"), "unknown formatter"),
        (para("{{applicant_name|year}}"), "is for date fields"),
        (para("{{birth_date|upper}}"), "is for text fields"),
        (para("{{family.name_en}}"), "must be inside a table row"),
        (para("{{years.3.label}}"), "has no row 3"),
        (table(row("{{family.name_en}}", "{{years.label}}")), "mixes placeholders of two"),
        (table(row(table(row("x")))) + table(row("{{family.name_en}}")), "nested tables"),
    ],
)
def test_a_bad_word_template_is_reported(tmp_path, body, expected):
    src = make_docx(tmp_path / "t.docx", body)

    report = validate_template(src, "t.docx", FIELDS)

    assert any(expected in error for error in report.errors), report.errors


def test_excel_templates_are_checked_in_strings_and_drawings(tmp_path):
    src = make_xlsx(tmp_path / "t.xlsx", ["{{years.1.income}}", "{{family.name_en}}"], {"A1": 0},
                    drawing="{{shoe_size}}")

    report = validate_template(src, "t.xlsx", FIELDS)

    assert any("not supported in Excel" in error for error in report.errors)
    assert any("{{shoe_size}} names a field" in error for error in report.errors)
    assert "years.1.income" in report.placeholders


def test_an_open_file_can_be_checked(tmp_path):
    src = make_docx(tmp_path / "t.docx", GOOD)

    with open(src, "rb") as handle:
        assert validate_template(handle, "t.docx", FIELDS).ok


def test_files_that_are_not_office_files_are_reported(tmp_path):
    text = tmp_path / "t.docx"
    text.write_text("hello")
    word = make_docx(tmp_path / "real.docx", GOOD)

    assert validate_template(text, "t.docx", FIELDS).errors == ["This is not a Word or Excel file."]
    assert validate_template(word, "t.pdf", FIELDS).errors == ["Templates must be .docx or .xlsx files."]
    assert "not a excel file" in validate_template(word, "t.xlsx", FIELDS).errors[0]


def test_a_workbook_with_a_number_placeholder_and_a_formula_is_refused(tmp_path):
    src = make_xlsx(tmp_path / "t.xlsx", ["{{years.1.income}}"], {"A1": 0, "B1": "=A1*2"})

    report = validate_template(src, "t.xlsx", FIELDS)

    assert report.errors == ["The workbook has formulas; the portal does not recalculate them."]


@pytest.mark.parametrize("item", ["{{years.1.label}}", "Income: {{years.1.income}}"])
def test_a_formula_is_allowed_when_no_number_cell_is_filled(tmp_path, item):
    src = make_xlsx(tmp_path / "t.xlsx", [item], {"A1": 0, "B1": "=1+1"})

    assert validate_template(src, "t.xlsx", FIELDS).ok


def test_a_problem_is_reported_once_however_often_it_appears(tmp_path):
    src = make_docx(tmp_path / "t.docx", para("{{shoe_size}}") + para("{{shoe_size}} {{shoe_size}}"))

    report = validate_template(src, "t.docx", FIELDS)

    assert report.errors == ["{{shoe_size}} names a field that is not in the field list."]


@pytest.mark.parametrize("name, content, expected", BLOCKED_WORD)
def test_word_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    body = para("{{applicant_name}}")
    extra = {name: content.replace("<w:body>", "<w:body>" + body)}
    src = make_docx(tmp_path / "t.docx", body, extra=extra)

    report = validate_template(src, "t.docx", FIELDS)

    assert not report.ok
    assert [error for error in report.errors if expected in error]


@pytest.mark.parametrize("name, content, expected", BLOCKED_EXCEL)
def test_excel_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    src = make_xlsx(tmp_path / "t.xlsx", ["{{applicant_name}}"], {"A1": 0}, extra={name: content})

    report = validate_template(src, "t.xlsx", FIELDS)

    assert not report.ok
    assert [error for error in report.errors if expected in error]
