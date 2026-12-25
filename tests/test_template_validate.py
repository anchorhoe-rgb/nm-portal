import pytest

from documents.filling.validate import validate_template

from .office import CUSTOM_PART, FIELDS, make_docx, make_xlsx, para, row, table
from .test_inspect import (
    BLOCKED_EXCEL,
    BLOCKED_WORD,
    CUSTOM_REFUSAL,
    PICTURE,
    RELOCATED_IDS,
    RELOCATED_PARTS,
    RELOCATED_WITH_PROPERTIES,
    THUMBNAIL_RELATIONSHIPS,
    WITH_PROPERTIES,
    WITH_PROPERTIES_IDS,
    WITHOUT_PROPERTIES,
    custom_refusal,
    root_relationships,
    thumbnail_refusal,
)

GOOD = (
    para("{{applicant_name}} {{birth_date|year}} {{issue_date|jp_date}} {{translator_name}}")
    + table(row("{{family.name_en}}", "{{family.birth_date|ymd_slash}}"))
    + para("{{years.1.label}} {{years.1.income}}")
    + para("{{years.2.label}} {{years.2.income}}")
)


def test_a_good_word_template_passes_and_lists_its_placeholders(tmp_path):
    src = make_docx(tmp_path / "t.docx", GOOD)

    report = validate_template(src, "t.docx", FIELDS)

    assert report.ok, report.errors
    assert report.placeholders == [
        "applicant_name", "birth_date", "family.birth_date", "family.name_en",
        "issue_date", "translator_name", "years.1.income", "years.1.label",
        "years.2.income", "years.2.label",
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


# --- numbered rows ---

NO_ROW_2 = "The numbered rows of family have no row 2."
ROW_2_LACKS_A_FIELD = (
    "Row 2 of family has no placeholder for birth_date, which other rows of the group have."
)
ROW_1_LACKS_A_FIELD = (
    "Row 1 of family has no placeholder for birth_date, which other rows of the group have."
)
ROW_1 = "{{family.1.name_en}} {{family.1.birth_date|ymd_slash}}"
# The same field may be printed in pieces, and in any order.
ROW_2 = "{{family.2.birth_date|year}} {{family.2.birth_date|month2}} {{family.2.name_en}}"
MALFORMED = [
    (["{{family.1.name_en}}", "{{family.3.name_en}}"], [NO_ROW_2]),
    (["{{family.2.name_en}}"], ["The numbered rows of family have no row 1."]),
    ([ROW_1, "{{family.2.name_en}}"], [ROW_2_LACKS_A_FIELD]),
    (["{{family.1.name_en}}", ROW_2], [ROW_1_LACKS_A_FIELD]),
    (
        [ROW_1, "{{family.3.name_en}}"],
        [NO_ROW_2, ROW_2_LACKS_A_FIELD.replace("Row 2", "Row 3")],
    ),
]


@pytest.mark.parametrize("texts, expected", MALFORMED)
def test_numbered_rows_with_a_gap_or_uneven_fields_are_refused_in_word(tmp_path, texts, expected):
    src = make_docx(tmp_path / "t.docx", "".join(para(text) for text in texts))

    assert validate_template(src, "t.docx", FIELDS).errors == expected


@pytest.mark.parametrize("texts, expected", MALFORMED)
def test_numbered_rows_with_a_gap_or_uneven_fields_are_refused_in_excel(tmp_path, texts, expected):
    cells = {f"A{number}": number - 1 for number in range(1, len(texts) + 1)}
    src = make_xlsx(tmp_path / "t.xlsx", texts, cells)

    assert validate_template(src, "t.xlsx", FIELDS).errors == expected


def test_a_numbered_row_in_an_excel_drawing_counts(tmp_path):
    src = make_xlsx(tmp_path / "t.xlsx", ["{{family.1.name_en}}"], {"A1": 0}, drawing="{{family.3.name_en}}")

    assert validate_template(src, "t.xlsx", FIELDS).errors == [NO_ROW_2]


def test_well_formed_numbered_rows_pass_in_word_and_excel(tmp_path):
    word = make_docx(tmp_path / "t.docx", para(ROW_1) + para(ROW_2))
    excel = make_xlsx(tmp_path / "t.xlsx", [ROW_1, ROW_2], {"A1": 0, "A2": 1})

    assert validate_template(word, "t.docx", FIELDS).errors == []
    assert validate_template(excel, "t.xlsx", FIELDS).errors == []


def test_a_repeating_row_is_not_held_to_the_rule_for_numbered_rows(tmp_path):
    repeating = table(row("{{family.name_en}}", "{{family.birth_date|ymd_slash}}"))
    alone = make_docx(tmp_path / "alone.docx", repeating)
    # Every row is printed by the table, so a numbered one beside it leaves nothing out.
    beside = make_docx(tmp_path / "beside.docx", repeating + para("{{family.2.name_en}}"))

    assert validate_template(alone, "alone.docx", FIELDS).errors == []
    assert validate_template(beside, "beside.docx", FIELDS).errors == []


# --- custom document properties ---


@pytest.mark.parametrize("content", WITH_PROPERTIES, ids=WITH_PROPERTIES_IDS)
def test_a_template_with_custom_document_properties_is_refused(tmp_path, content):
    # Word or Excel may have saved the file again since it was prepared.
    word = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"), extra={CUSTOM_PART: content})
    excel = make_xlsx(tmp_path / "t.xlsx", ["{{applicant_name}}"], {"A1": 0}, extra={CUSTOM_PART: content})

    assert validate_template(word, "t.docx", FIELDS).errors == [CUSTOM_REFUSAL]
    assert validate_template(excel, "t.xlsx", FIELDS).errors == [CUSTOM_REFUSAL]


@pytest.mark.parametrize("content", WITHOUT_PROPERTIES)
def test_a_template_whose_custom_properties_part_holds_none_passes(tmp_path, content):
    word = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"), extra={CUSTOM_PART: content})
    excel = make_xlsx(tmp_path / "t.xlsx", ["{{applicant_name}}"], {"A1": 0}, extra={CUSTOM_PART: content})

    assert validate_template(word, "t.docx", FIELDS).ok
    assert validate_template(excel, "t.xlsx", FIELDS).ok


@pytest.mark.parametrize("name", RELOCATED_PARTS)
@pytest.mark.parametrize("content", RELOCATED_WITH_PROPERTIES, ids=RELOCATED_IDS)
def test_a_template_with_custom_document_properties_under_another_name_is_refused(tmp_path, name, content):
    word = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"), extra={name: content})
    excel = make_xlsx(tmp_path / "t.xlsx", ["{{applicant_name}}"], {"A1": 0}, extra={name: content})

    assert validate_template(word, "t.docx", FIELDS).errors == [custom_refusal(name)]
    assert validate_template(excel, "t.xlsx", FIELDS).errors == [custom_refusal(name)]


# --- a preview picture of the first page ---


@pytest.mark.parametrize(
    "extra, name",
    [
        ({"docProps/thumbnail.jpeg": PICTURE}, "docProps/thumbnail.jpeg"),
        ({"docProps/Thumbnail.EMF": PICTURE}, "docProps/Thumbnail.EMF"),
        ({"_rels/.rels": root_relationships(THUMBNAIL_RELATIONSHIPS[0]), "word/media/image7.jpeg": PICTURE},
         "word/media/image7.jpeg"),
    ],
    ids=["by name", "by name in capitals", "by relationship"],
)
def test_a_template_saved_with_a_preview_picture_is_refused(tmp_path, extra, name):
    # Word or Excel may have saved the file again since it was prepared.
    word = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"), extra=dict(extra))
    excel = make_xlsx(tmp_path / "t.xlsx", ["{{applicant_name}}"], {"A1": 0}, extra=dict(extra))

    assert validate_template(word, "t.docx", FIELDS).errors == [thumbnail_refusal(name)]
    assert validate_template(excel, "t.xlsx", FIELDS).errors == [thumbnail_refusal(name)]
