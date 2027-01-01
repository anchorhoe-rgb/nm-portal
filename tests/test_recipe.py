import json

import pytest
from django.core.management import CommandError, call_command

from documents.filling.inspect import sha256_of
from documents.filling.recipe import RecipeError, prepare
from documents.management.commands.prepare_template import Command

from .office import (
    CUSTOM_PART,
    custom_properties_xml,
    make_docx,
    make_xlsx,
    para,
    read_part,
    row,
    table,
    text_of,
)
from .test_inspect import (
    BLOCKED_EXCEL,
    BLOCKED_WORD,
    BODY,
    CUSTOM_REFUSAL,
    PICTURE,
    RELOCATED_IDS,
    RELOCATED_PARTS,
    RELOCATED_WITH_PROPERTIES,
    THUMBNAIL_RELATIONSHIPS,
    THUMBNAIL_TYPE,
    WITH_PROPERTIES,
    WITH_PROPERTIES_IDS,
    WITHOUT_PROPERTIES,
    custom_refusal,
    root_relationships,
    thumbnail_refusal,
)


def word_recipe(src, operations):
    return {"source_sha256": sha256_of(src), "operations": operations}


def test_a_word_recipe_sets_text_fills_empty_cells_and_deletes_rows(tmp_path):
    src, dst = make_docx(tmp_path / "in.docx", BODY), tmp_path / "out.docx"
    part = "word/document.xml"
    recipe = word_recipe(src, [
        {"op": "delete_rows", "part": part, "table": 0, "rows": [2]},
        {"op": "set_text", "part": part, "index": 1, "text": "{{applicant_name}}"},
        {"op": "set_text", "part": part, "index": 4, "text": "{{education.place_name}}"},
        {"op": "set_text", "part": part, "index": 5, "text": ""},
        {"op": "insert_cell_text", "part": part, "table": 0, "row": 3, "cell": 0,
         "text": "{{employment.place_name}}"},
    ])

    prepare(src, recipe, dst)

    document = text_of(dst, part)
    assert '<w:t xml:space="preserve">{{applicant_name}}</w:t>' in document
    assert "{{education.place_name}}" in document
    assert "OLD" not in document and "3001" not in document
    assert document.count("<w:tr>") == 3
    assert '<w:p w:rsidR="001"><w:r><w:t xml:space="preserve">{{employment.place_name}}</w:t></w:r></w:p>' in document
    assert read_part(dst, "word/media/image1.bin") == read_part(src, "word/media/image1.bin")


def test_an_excel_recipe_sets_strings_number_cells_and_drawing_text(tmp_path):
    guide = '<si><t>旧</t><rPh sb="0" eb="1"><t>キュウ</t></rPh></si>'
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME", guide], {"A1": 0, "B1": "12000"}, drawing="OLD SEAL")
    dst = tmp_path / "out.xlsx"
    recipe = word_recipe(src, [
        {"op": "set_string", "index": 1, "text": "{{taxpayer_name}}"},
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "B1", "text": "{{years.1.income}}"},
        {"op": "set_drawing_text", "part": "xl/drawings/drawing1.xml", "index": 0, "text": "{{seal_text}}"},
    ])

    prepare(src, recipe, dst)

    strings = text_of(dst, "xl/sharedStrings.xml")
    assert 'count="3" uniqueCount="3"' in strings
    assert "<si><t>OLD NAME</t></si>" in strings
    assert '<si><t xml:space="preserve">{{taxpayer_name}}</t></si>' in strings and "キュウ" not in strings
    assert strings.endswith('<si><t xml:space="preserve">{{years.1.income}}</t></si></sst>')
    assert '<c r="B1" s="2" t="s"><v>2</v></c>' in text_of(dst, "xl/worksheets/sheet1.xml")
    assert "<a:t>{{seal_text}}</a:t>" in text_of(dst, "xl/drawings/drawing1.xml")


@pytest.mark.parametrize(
    "operations, expected",
    [
        ([{"op": "set_text", "part": "word/document.xml", "index": 99, "text": "{{x}}"}], "no text 99"),
        ([{"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [9]}], "no table 0 row 9"),
        ([{"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [1]},
          {"op": "set_text", "part": "word/document.xml", "index": 4, "text": "{{x}}"}], "same place"),
        ([{"op": "insert_cell_text", "part": "word/document.xml", "table": 0, "row": 1, "cell": 0,
           "text": "{{x}}"}], "one empty paragraph"),
        ([{"op": "paint", "part": "word/document.xml"}], "Unknown operation"),
    ],
)
def test_a_recipe_that_does_not_fit_is_refused(tmp_path, operations, expected):
    src = make_docx(tmp_path / "in.docx", BODY)

    with pytest.raises(RecipeError, match=expected):
        prepare(src, word_recipe(src, operations), tmp_path / "out.docx")
    assert not (tmp_path / "out.docx").exists()


# --- a paragraph that starts a new page ---

SPACER = '<w:p w:rsidR="001"><w:pPr><w:jc w:val="right"/></w:pPr></w:p>'
HEADING = '<w:p w:rsidR="002"><w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:t>Page two</w:t></w:r></w:p>'
NEW_PAGE = '<w:p w:rsidR="002"><w:pPr><w:pageBreakBefore/><w:jc w:val="right"/></w:pPr><w:r><w:t>Page two</w:t></w:r></w:p>'


def start_page(tmp_path, body, index=1, more=()):
    src, dst = make_docx(tmp_path / "in.docx", body), tmp_path / "out.docx"
    operation = {"op": "start_page", "part": "word/document.xml", "index": index}
    prepare(src, word_recipe(src, [operation, *more]), dst)
    return text_of(dst, "word/document.xml")


def test_start_page_breaks_the_page_and_removes_the_empty_lines_before_it(tmp_path):
    end = table(row("Label"))
    document = start_page(tmp_path, SPACER + end + SPACER + "<w:p/>" + "<w:p><w:pPr /></w:p>" + '<w:p w:rsidR="001"/>' + "<w:p></w:p>" + HEADING + SPACER)

    # The empty line before the table and the one after the heading stay.
    assert SPACER + end + NEW_PAGE + SPACER + "</w:body>" in document


@pytest.mark.parametrize(
    "properties, expected",
    [
        ("", "<w:pPr><w:pageBreakBefore/></w:pPr>"),
        ("<w:pPr/>", "<w:pPr><w:pageBreakBefore/></w:pPr>"),
        ("<w:pPr />", "<w:pPr><w:pageBreakBefore/></w:pPr>"),
        ('<w:pPr><w:pStyle w:val="a"/><w:keepNext/><w:keepLines/><w:jc w:val="right"/></w:pPr>',
         '<w:pPr><w:pStyle w:val="a"/><w:keepNext/><w:keepLines/><w:pageBreakBefore/><w:jc w:val="right"/></w:pPr>'),
        ('<w:pPr><w:pageBreakBefore w:val="0"/><w:jc w:val="right"/></w:pPr>',
         '<w:pPr><w:pageBreakBefore/><w:jc w:val="right"/></w:pPr>'),
    ],
)
def test_start_page_puts_the_break_where_word_expects_it(tmp_path, properties, expected):
    text = "<w:r><w:t>Page two</w:t></w:r></w:p>"
    document = start_page(tmp_path, para("One") + f"<w:p>{properties}{text}")

    assert para("One") + f"<w:p>{expected}{text}" in document


@pytest.mark.parametrize(
    "kept",
    [
        para("words"),
        '<w:p><w:r><w:drawing/></w:r></w:p>',
        '<w:p><w:r><w:br w:type="page"/></w:r></w:p>',
        "<w:p><w:pPr><w:sectPr/></w:pPr></w:p>",
        '<w:p><w:pPr><w:pBdr><w:bottom w:val="single"/></w:pBdr></w:pPr></w:p>',
        '<w:p><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:p>',
        '<w:p><w:bookmarkStart w:id="0" w:name="b"/></w:p>',
    ],
)
def test_start_page_removes_only_paragraphs_that_hold_nothing(tmp_path, kept):
    body = para("One") + SPACER + kept + SPACER + HEADING
    document = start_page(tmp_path, body, index=2 if "words" in kept else 1)

    assert para("One") + SPACER + kept + NEW_PAGE in document


def test_start_page_works_beside_other_operations_on_the_same_paragraph(tmp_path):
    document = start_page(tmp_path, para("One") + SPACER + HEADING, more=[
        {"op": "set_text", "part": "word/document.xml", "index": 1, "text": "{{applicant_name}}"},
    ])

    assert NEW_PAGE.replace("<w:t>Page two", '<w:t xml:space="preserve">{{applicant_name}}') in document


@pytest.mark.parametrize(
    "body, index, expected",
    [
        (para("One"), 9, "There is no text 9."),
        (para("One") + table(row("Two")), 1, "start_page needs a text outside tables and text boxes."),
        (para("One") + "<w:p><w:r><w:txbxContent>" + para("Two") + "</w:txbxContent></w:r></w:p>", 1,
         "start_page needs a text outside tables and text boxes."),
        # The text comes after a text box in its own paragraph.
        (para("One") + "<w:p><w:r><w:txbxContent>" + para("Two") + "</w:txbxContent></w:r><w:r><w:t>Three</w:t></w:r></w:p>", 2,
         "start_page needs a text outside tables and text boxes."),
        ("<w:r><w:t>One</w:t></w:r>", 0, "start_page needs a text inside a paragraph."),
    ],
)
def test_start_page_refuses_a_position_that_cannot_start_a_page(tmp_path, body, index, expected):
    with pytest.raises(RecipeError) as refusal:
        start_page(tmp_path, body, index)

    assert str(refusal.value) == expected
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize(
    "properties",
    [
        '<w:pPr>\n<w:pStyle w:val="a"/></w:pPr>',
        '\n  <w:pPr><w:pStyle w:val="a"/></w:pPr>',
        '<w:pPr><w:pStyle w:val="a"/>\n<w:keepNext/></w:pPr>',
        '<w:pPr><w:pStyle w:val="a"></w:pStyle></w:pPr>',
        "<w:pPr><w:keepLines></w:keepLines></w:pPr>",
        '<w:pPr ><w:jc w:val="right"/></w:pPr>',
        '<!-- x --><w:pPr><w:jc w:val="right"/></w:pPr>',
    ],
)
def test_start_page_refuses_properties_word_would_not_write(tmp_path, properties):
    with pytest.raises(RecipeError) as refusal:
        start_page(tmp_path, f"<w:p>{properties}<w:r><w:t>One</w:t></w:r></w:p>", 0)

    assert str(refusal.value) == "start_page cannot read the properties of this paragraph."
    assert not (tmp_path / "out.docx").exists()


def test_two_start_page_operations_on_one_paragraph_are_refused(tmp_path):
    with pytest.raises(RecipeError, match="same place"):
        start_page(tmp_path, para("One") + HEADING, more=[{"op": "start_page", "part": "word/document.xml", "index": 1}])


def test_a_formula_cell_is_never_overwritten(tmp_path):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0, "B1": "12000", "C1": "=B1*2"})
    recipe = word_recipe(src, [
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "C1", "text": "{{years.1.income}}"},
    ])

    with pytest.raises(RecipeError, match="C1 holds a formula"):
        prepare(src, recipe, tmp_path / "out.xlsx")
    assert not (tmp_path / "out.xlsx").exists()


CORE = (
    '<cp:coreProperties><dc:title>OLD TITLE</dc:title><dc:creator>OLD AUTHOR</dc:creator>'
    '<cp:lastModifiedBy>OLD EDITOR</cp:lastModifiedBy>'
    '<dcterms:created xsi:type="dcterms:W3CDTF">2001-01-01T00:00:00Z</dcterms:created></cp:coreProperties>'
)
APP = "<Properties><Application>Office</Application><Manager>OLD MANAGER</Manager><Company>OLD COMPANY</Company></Properties>"
WORKBOOK = (
    '<workbook><fileVersion appName="xl"/>'
    '<mc:AlternateContent xmlns:mc="m"><mc:Choice Requires="x15">'
    '<x15ac:absPath url="C:\\Users\\OLD USER\\Desktop\\" xmlns:x15ac="x"/></mc:Choice></mc:AlternateContent>'
    '<sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>'
)


def test_properties_that_name_people_are_blanked_in_word(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/core.xml": CORE, "docProps/app.xml": APP})

    prepare(src, word_recipe(src, []), tmp_path / "out.docx")

    core, app = text_of(tmp_path / "out.docx", "docProps/core.xml"), text_of(tmp_path / "out.docx", "docProps/app.xml")
    assert "<dc:title></dc:title><dc:creator></dc:creator><cp:lastModifiedBy></cp:lastModifiedBy>" in core
    assert '<dcterms:created xsi:type="dcterms:W3CDTF">2001-01-01T00:00:00Z</dcterms:created>' in core
    assert app == "<Properties><Application>Office</Application><Manager></Manager><Company></Company></Properties>"
    assert "OLD" not in core + app


def test_properties_libreoffice_copies_into_a_pdf_are_blanked(tmp_path):
    core = (
        "<cp:coreProperties><dc:title>OLD TITLE</dc:title><dc:subject>OLD SUBJECT</dc:subject>"
        "<dc:creator>OLD AUTHOR</dc:creator><cp:keywords>OLD KEYWORD</cp:keywords>"
        '<dc:description xml:space="preserve">OLD COMMENT</dc:description>'
        "<cp:category>OLD CATEGORY</cp:category><cp:revision>7</cp:revision></cp:coreProperties>"
    )
    word = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/core.xml": core})
    excel = make_xlsx(tmp_path / "in.xlsx", ["Label"], {"A1": 0}, extra={"docProps/core.xml": core})

    prepare(word, word_recipe(word, []), tmp_path / "out.docx")
    prepare(excel, word_recipe(excel, []), tmp_path / "out.xlsx")

    for out in ("out.docx", "out.xlsx"):
        assert text_of(tmp_path / out, "docProps/core.xml") == (
            "<cp:coreProperties><dc:title></dc:title><dc:subject></dc:subject>"
            "<dc:creator></dc:creator><cp:keywords></cp:keywords>"
            '<dc:description xml:space="preserve"></dc:description>'
            "<cp:category></cp:category><cp:revision>7</cp:revision></cp:coreProperties>"
        )


def test_properties_and_the_saved_path_are_removed_in_excel(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx", ["Label"], {"A1": 0},
        extra={"docProps/core.xml": CORE, "xl/workbook.xml": WORKBOOK},
    )

    prepare(src, word_recipe(src, []), tmp_path / "out.xlsx")

    workbook = text_of(tmp_path / "out.xlsx", "xl/workbook.xml")
    assert workbook == '<workbook><fileVersion appName="xl"/><sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>'
    assert "OLD" not in text_of(tmp_path / "out.xlsx", "docProps/core.xml")
    assert read_part(tmp_path / "out.xlsx", "xl/sharedStrings.xml") == read_part(src, "xl/sharedStrings.xml")


@pytest.mark.parametrize("name, content, expected", BLOCKED_WORD)
def test_a_word_file_with_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    src = make_docx(tmp_path / "in.docx", BODY, extra={name: content})

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, []), tmp_path / "out.docx")

    assert name in str(refusal.value) and expected in str(refusal.value)
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize("name, content, expected", BLOCKED_EXCEL)
def test_an_excel_file_with_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, []), tmp_path / "out.xlsx")

    assert name in str(refusal.value) and expected in str(refusal.value)
    assert not (tmp_path / "out.xlsx").exists()


def test_a_recipe_refuses_a_different_file(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY)
    other = make_docx(tmp_path / "other.docx", para("something else"))

    with pytest.raises(RecipeError, match="different file"):
        prepare(other, word_recipe(src, []), tmp_path / "out.docx")


def test_the_command_writes_the_template_and_lists_its_placeholders(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY)
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 1, "text": "{{applicant_name}}"},
    ])), encoding="utf-8")

    call_command("prepare_template", str(src), str(recipe), str(tmp_path / "out.docx"))

    assert "  applicant_name" in capsys.readouterr().out
    assert "{{applicant_name}}" in text_of(tmp_path / "out.docx", "word/document.xml")

    recipe.write_text(json.dumps({"source_sha256": "0", "operations": []}), encoding="utf-8")
    with pytest.raises(CommandError, match="different file"):
        call_command("prepare_template", str(src), str(recipe), str(tmp_path / "out2.docx"))


MARKER = "ZQMARK"


@pytest.mark.parametrize(
    "operation",
    [
        MARKER,
        {"op": MARKER},
        {"op": ["set_text"]},
        {"op": "set_text", "part": "word/document.xml", "index": MARKER, "text": "{{x}}"},
        {"op": "set_text", "part": "word/document.xml", "index": True, "text": "{{x}}"},
        {"op": "set_text", "part": "word/document.xml", "index": -1, "text": "{{x}}"},
        {"op": "set_text", "part": "word/document.xml", "index": 9012345678, "text": "{{x}}"},
        {"op": "set_text", "part": "word/document.xml", "index": 1},
        {"op": "set_text", "part": "word/document.xml", "index": 1, "text": [MARKER]},
        {"op": "set_text", "part": 7, "index": 1, "text": "{{x}}"},
        {"op": "start_page", "part": "word/document.xml", "index": MARKER},
        {"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": MARKER},
        {"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [MARKER]},
        {"op": "insert_cell_text", "part": "word/document.xml", "table": 0, "row": 3, "cell": "A1", "text": "{{x}}"},
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": f'A1"><v>{MARKER}', "text": "{{x}}"},
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": ".*", "text": "{{x}}"},
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": 1, "text": "{{x}}"},
    ],
)
def test_a_recipe_that_is_not_written_correctly_is_refused_without_repeating_it(tmp_path, operation):
    src = make_docx(tmp_path / "in.docx", BODY)

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, [{"op": "set_text", "part": "word/document.xml", "index": 1, "text": "{{x}}"},
                                       operation]), tmp_path / "out.docx")

    assert "number 2 in the recipe" in str(refusal.value)
    assert MARKER not in str(refusal.value) and "9012345678" not in str(refusal.value)
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize("recipe", [[], MARKER, {"source_sha256": MARKER}, {"operations": {MARKER: 1}}])
def test_a_recipe_without_its_two_entries_is_refused(tmp_path, recipe):
    src = make_docx(tmp_path / "in.docx", BODY)

    with pytest.raises(RecipeError) as refusal:
        prepare(src, recipe, tmp_path / "out.docx")

    assert "source_sha256 and operations" in str(refusal.value) and MARKER not in str(refusal.value)


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "set_text", "part": f"word/{MARKER}.xml", "index": 0, "text": "{{x}}"},
        {"op": "set_drawing_text", "part": f"xl/drawings/{MARKER}.xml", "index": 0, "text": "{{x}}"},
        {"op": "set_cell", "sheet": f"xl/worksheets/{MARKER}.xml", "cell": "A1", "text": "{{x}}"},
    ],
)
def test_a_part_the_file_does_not_have_is_named_only_when_office_made_the_name_up(tmp_path, operation):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0})

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, [operation]), tmp_path / "out.xlsx")

    assert str(refusal.value) == "The file has no part [name not shown]."
    with pytest.raises(RecipeError, match="The file has no part word/header1.xml."):
        prepare(src, word_recipe(src, [{"op": "set_text", "part": "word/header1.xml", "index": 0, "text": "{{x}}"}]),
                tmp_path / "out.xlsx")


def test_excel_operations_on_a_word_file_are_refused(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY)

    with pytest.raises(RecipeError, match="no shared strings"):
        prepare(src, word_recipe(src, [{"op": "set_string", "index": 0, "text": "{{x}}"}]), tmp_path / "out.docx")
    assert not (tmp_path / "out.docx").exists()


def _marked(tmp_path):
    """A template, a recipe and an output path that all carry the marker."""
    folder = tmp_path / MARKER
    folder.mkdir()
    src = make_docx(
        folder / f"{MARKER}.docx", para(MARKER, f"OLD {MARKER}"),
        extra={f"word/media/{MARKER}.png": b"x"},
    )
    return src, folder / f"{MARKER}.json", folder / f"{MARKER} out.docx"


@pytest.mark.parametrize(
    "fault",
    [
        "no source", "source not office", "source not utf-8", "no recipe", "recipe not json",
        "recipe not utf-8", "recipe a list", "wrong hash", "no such position", "no such part",
        "unknown operation", "badly written operation", "output folder missing", "output not office",
    ],
)
def test_the_command_reports_an_error_without_a_path_the_text_or_the_recipe(tmp_path, capsys, fault):
    src, recipe, out = _marked(tmp_path)
    if fault == "source not office":
        src.write_bytes(MARKER.encode())
    if fault == "source not utf-8":
        make_docx(src, "", extra={"word/document.xml": f"<w:t>{MARKER}</w:t>".encode("utf-16")})
    operation = {"op": "set_text", "part": "word/document.xml", "index": 0, "text": f"{MARKER} {{{{applicant_name}}}}"}
    if fault == "no such position":
        operation["index"] = 99
    if fault == "no such part":
        operation["part"] = f"word/{MARKER}.xml"
    if fault == "unknown operation":
        operation["op"] = MARKER
    if fault == "badly written operation":
        operation["index"] = MARKER
    content = word_recipe(src, [operation])
    if fault == "wrong hash":
        content["source_sha256"] = MARKER
    if fault == "recipe a list":
        content = [MARKER]
    if fault != "no recipe":
        recipe.write_text(json.dumps(content), encoding="utf-8")
    if fault == "recipe not json":
        recipe.write_text(f"{{{MARKER}", encoding="utf-8")
    if fault == "recipe not utf-8":
        recipe.write_bytes(json.dumps(content).encode("utf-16"))
    if fault == "no source":
        src.unlink()
    if fault == "output folder missing":
        out = tmp_path / MARKER / "missing" / "out.docx"
    if fault == "output not office":
        out = tmp_path / MARKER / "out.pdf"

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(out))

    assert MARKER not in str(error.value)
    assert MARKER not in "".join(capsys.readouterr())
    assert not out.exists()


NOTICE = (
    "Only what the recipe names was changed. This command does not report what else "
    "the file still holds: read it with inspect_template --show-text, and open it in Word or Excel."
)


def test_the_command_prints_placeholder_names_and_nothing_else_of_the_file(tmp_path, capsys):
    src, recipe, out = _marked(tmp_path)
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"},
    ])), encoding="utf-8")

    call_command("prepare_template", str(src), str(recipe), str(out))

    printed = capsys.readouterr()
    assert MARKER not in printed.out + printed.err
    assert printed.out.splitlines() == [
        "Wrote the template with 1 different placeholders:", "  applicant_name", NOTICE,
    ]
    assert printed.err == ""
    assert MARKER in text_of(out, "word/document.xml")  # text 1 was not in the recipe


def test_a_prepared_file_with_a_broken_placeholder_is_not_written(tmp_path, capsys):
    src, recipe, out = _marked(tmp_path)
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}} {{birth_date|ymd"},
    ])), encoding="utf-8")

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(out))

    assert str(error.value) == (
        "The prepared file would have these problems, so nothing was written. "
        "word/document.xml: A placeholder is not written correctly in text block 1 of this part."
    )
    assert MARKER not in "".join(capsys.readouterr())
    assert not out.exists()


def test_a_prepared_file_the_engine_would_refuse_is_not_written(tmp_path):
    # A repeating-group placeholder outside a table row.
    src, content = _plain(tmp_path)
    content["operations"][0]["text"] = "{{family.name}}"
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(content), encoding="utf-8")
    out = tmp_path / "out.docx"

    with pytest.raises(CommandError, match="nothing was written.*must be inside a table row"):
        call_command("prepare_template", str(src), str(recipe), str(out))
    assert not out.exists()


def test_a_problem_in_a_part_office_did_not_name_is_reported_without_the_name(tmp_path, capsys):
    name = "word/header0000000000.xml"
    src = make_docx(tmp_path / "in.docx", BODY, extra={name: "<w:hdr>" + para("{{applicant_name") + "</w:hdr>"})
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [])), encoding="utf-8")

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(tmp_path / "out.docx"))

    assert "0000000000" not in str(error.value) + "".join(capsys.readouterr())
    assert "[name not shown]: A placeholder is not written correctly in text block 1 of this part." in str(error.value)
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize("text", ["OLD NAME", f"{MARKER}", "name:", "{{broken"])
def test_a_text_with_words_and_no_placeholder_is_refused(tmp_path, text):
    src, recipe = _plain(tmp_path)
    recipe["operations"][0]["text"] = text

    with pytest.raises(RecipeError, match="has a text with no placeholder") as refusal:
        prepare(src, recipe, tmp_path / "out.docx")
    assert text not in str(refusal.value)
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize("text", ["", "   ", "{{applicant_name}}", "Name: {{applicant_name}}"])
def test_a_text_that_is_empty_or_holds_a_placeholder_is_accepted(tmp_path, text):
    src, recipe = _plain(tmp_path)
    recipe["operations"][0]["text"] = text

    prepare(src, recipe, tmp_path / "out.docx")

    assert (tmp_path / "out.docx").exists()


def test_a_text_table_that_cannot_take_a_new_entry_is_refused(tmp_path):
    sheet = '<worksheet><sheetData><row><c r="B1"><v>12000</v></c></row></sheetData></worksheet>'
    src = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={
        "xl/sharedStrings.xml": '<sst count="0" uniqueCount="0"/>', "xl/worksheets/sheet1.xml": sheet,
    })
    operation = {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "B1", "text": "{{years.1.income}}"}

    with pytest.raises(RecipeError, match="cannot take a new entry"):
        prepare(src, word_recipe(src, [operation]), tmp_path / "out.xlsx")
    assert not (tmp_path / "out.xlsx").exists()


def test_a_usage_error_never_repeats_what_was_typed(capsys):
    # A path with a space, typed without quotes, arrives as two arguments.
    with pytest.raises(CommandError) as error:
        call_command("prepare_template", MARKER, "x.docx", "r.json", "out.docx")
    assert MARKER not in str(error.value)

    for arguments in (
        [MARKER, "x.docx", "r.json", "out.docx"],
        ["x.docx", "r.json"],
        ["x.docx", "r.json", "out.docx", f"--{MARKER}"],
        ["x.docx", "r.json", "out.docx", "--verbosity", MARKER],
    ):
        with pytest.raises(SystemExit):
            Command().run_from_argv(["manage.py", "prepare_template", *arguments])
        out, err = capsys.readouterr()
        assert MARKER not in out + err
        assert "Put each path in quotes" in err


def _plain(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("OLD NAME"))
    operation = {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"}
    return src, word_recipe(src, [operation])


def test_the_output_may_not_be_the_source_file(tmp_path):
    src, recipe = _plain(tmp_path)
    before = sha256_of(src)
    (tmp_path / "sub").mkdir()

    for same in (src, tmp_path / "sub" / ".." / "in.docx"):
        with pytest.raises(RecipeError, match="would replace the source file"):
            prepare(src, recipe, same)
        assert sha256_of(src) == before


def test_the_command_never_replaces_the_source_file(tmp_path, capsys):
    src, recipe_path, _ = _marked(tmp_path)
    before = sha256_of(src)
    operation = {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"}
    recipe_path.write_text(json.dumps(word_recipe(src, [operation])), encoding="utf-8")

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe_path), str(src))

    assert MARKER not in str(error.value)
    assert MARKER not in "".join(capsys.readouterr())
    assert sha256_of(src) == before


def test_the_output_name_must_match_the_kind_of_file(tmp_path, capsys):
    docx, recipe = _plain(tmp_path)
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0})
    cases = [(docx, recipe, tmp_path / "out.xlsx"), (xlsx, word_recipe(xlsx, []), tmp_path / "out.docx")]

    for src, content, out in cases:
        with pytest.raises(RecipeError, match="does not match the file"):
            prepare(src, content, out)
        assert not out.exists()

        recipe_path = tmp_path / "recipe.json"
        recipe_path.write_text(json.dumps(content), encoding="utf-8")
        with pytest.raises(CommandError):
            call_command("prepare_template", str(src), str(recipe_path), str(out))
        assert "Wrote" not in "".join(capsys.readouterr())
        assert not out.exists()


def test_a_recipe_with_anything_beside_positions_and_placeholders_is_refused(tmp_path):
    src, recipe = _plain(tmp_path)
    out = tmp_path / "out.docx"

    with pytest.raises(RecipeError, match="holds more than source_sha256 and operations") as error:
        prepare(src, {**recipe, "notes": MARKER}, out)
    assert MARKER not in str(error.value)

    recipe["operations"][0]["was"] = MARKER
    with pytest.raises(RecipeError, match="holds more than its operation needs") as error:
        prepare(src, recipe, out)
    assert MARKER not in str(error.value)
    assert not out.exists()


def test_two_operations_on_one_cell_are_refused(tmp_path):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0, "B1": "12000"})
    out = tmp_path / "out.xlsx"
    operation = {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "B1", "text": "{{years.1.income}}"}

    with pytest.raises(RecipeError, match="Two operations change the same place"):
        prepare(src, word_recipe(src, [operation, dict(operation)]), out)
    assert not out.exists()


def test_one_part_cannot_mix_drawing_text_and_word_operations(tmp_path):
    src, recipe = _plain(tmp_path)
    recipe["operations"].append(
        {"op": "set_drawing_text", "part": "word/document.xml", "index": 0, "text": "{{seal_text}}"}
    )
    out = tmp_path / "out.docx"

    for operations in (recipe["operations"], recipe["operations"][::-1]):
        with pytest.raises(RecipeError, match="both drawing text and Word operations"):
            prepare(src, {**recipe, "operations": operations}, out)
    assert not out.exists()


def test_a_failed_write_leaves_no_file_and_keeps_an_older_output(tmp_path, monkeypatch):
    src, recipe = _plain(tmp_path)
    out = tmp_path / "out.docx"
    out.write_bytes(b"an older output")

    def fail(destination, entries, parts):
        with open(destination, "wb") as handle:
            handle.write(b"half")
        raise OSError("disk full")

    monkeypatch.setattr("documents.filling.recipe.write_package", fail)
    with pytest.raises(OSError):
        prepare(src, recipe, out)

    assert out.read_bytes() == b"an older output"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["in.docx", "out.docx"]


def test_a_file_that_cannot_be_scanned_is_not_written(tmp_path):
    src = make_docx(
        tmp_path / "in.docx", para("OLD NAME"),
        extra={"word/header1.xml": "<w:hdr><w:t>x</w:t></w:hdr>".encode("utf-16")},
    )
    recipe_path = tmp_path / "recipe.json"
    recipe_path.write_text(json.dumps(word_recipe(src, [])), encoding="utf-8")
    out = tmp_path / "out.docx"

    with pytest.raises(CommandError):
        call_command("prepare_template", str(src), str(recipe_path), str(out))

    assert sorted(path.name for path in tmp_path.iterdir()) == ["in.docx", "recipe.json"]


def test_rows_are_not_changed_in_a_part_with_a_table_inside_a_table(tmp_path):
    inner = "<w:tbl><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>"
    outer = f"<w:tbl><w:tr><w:tc>{inner}<w:p/></w:tc></w:tr><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>"
    src = make_docx(tmp_path / "in.docx", para("OLD NAME") + outer)
    out = tmp_path / "out.docx"

    for operation in (
        {"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [0]},
        {"op": "insert_cell_text", "part": "word/document.xml", "table": 0, "row": 0, "cell": 0,
         "text": "{{applicant_name}}"},
    ):
        with pytest.raises(RecipeError, match="a table inside a table"):
            prepare(src, word_recipe(src, [operation]), out)
    assert not out.exists()

    text_only = {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"}
    prepare(src, word_recipe(src, [text_only]), out)
    assert out.exists()


# --- custom document properties ---

CANNOT_BE_USED = f"This file cannot be used as a template. {CUSTOM_REFUSAL}"


@pytest.mark.parametrize("content", WITH_PROPERTIES, ids=WITH_PROPERTIES_IDS)
def test_a_file_with_custom_document_properties_is_refused(tmp_path, content):
    word = make_docx(tmp_path / "in.docx", BODY, extra={CUSTOM_PART: content})
    excel = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={CUSTOM_PART: content})

    for src, out in ((word, tmp_path / "out.docx"), (excel, tmp_path / "out.xlsx")):
        with pytest.raises(RecipeError) as refusal:
            prepare(src, word_recipe(src, []), out)

        assert str(refusal.value) == CANNOT_BE_USED
        assert not out.exists()


def test_the_command_refuses_custom_document_properties_without_repeating_them(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", para("OLD NAME"), extra={CUSTOM_PART: custom_properties_xml("OLD PROPERTY")})
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"},
    ])), encoding="utf-8")
    out = tmp_path / "out.docx"

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(out))

    assert str(error.value) == CANNOT_BE_USED
    assert "OLD" not in "".join(capsys.readouterr())
    assert not out.exists()


@pytest.mark.parametrize("content", WITHOUT_PROPERTIES)
def test_a_custom_properties_part_with_no_property_is_kept_as_it_is(tmp_path, content):
    src, recipe = _plain(tmp_path)
    src = make_docx(src, para("OLD NAME"), extra={CUSTOM_PART: content})
    recipe["source_sha256"] = sha256_of(src)
    out = tmp_path / "out.docx"

    prepare(src, recipe, out)

    assert read_part(out, CUSTOM_PART) == read_part(src, CUSTOM_PART)
    assert "{{applicant_name}}" in text_of(out, "word/document.xml")


@pytest.mark.parametrize("name", RELOCATED_PARTS)
@pytest.mark.parametrize("content", RELOCATED_WITH_PROPERTIES, ids=RELOCATED_IDS)
def test_a_file_with_custom_document_properties_under_another_name_is_refused(tmp_path, name, content):
    word = make_docx(tmp_path / "in.docx", BODY, extra={name: content})
    excel = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    for src, out in ((word, tmp_path / "out.docx"), (excel, tmp_path / "out.xlsx")):
        with pytest.raises(RecipeError) as refusal:
            prepare(src, word_recipe(src, []), out)

        assert str(refusal.value) == f"This file cannot be used as a template. {custom_refusal(name)}"
        assert not out.exists()


# --- a preview picture of the first page ---

# Each of these is a file saved with a preview picture: (parts, the part refused).
WITH_A_PREVIEW = [
    ({"docProps/thumbnail.jpeg": PICTURE}, "docProps/thumbnail.jpeg"),
    ({"docProps/Thumbnail.EMF": PICTURE}, "docProps/Thumbnail.EMF"),
    ({"_rels/.rels": root_relationships(THUMBNAIL_RELATIONSHIPS[0]), "word/media/image7.jpeg": PICTURE},
     "word/media/image7.jpeg"),
    ({"_rels/.rels": root_relationships(
        f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="docProps/cover.jpeg"/>'),
      "docProps/cover.jpeg": PICTURE},
     "docProps/cover.jpeg"),
]
WITH_A_PREVIEW_IDS = ["by name", "by name in capitals", "by relationship", "by relationship, name hidden"]


@pytest.mark.parametrize("extra, name", WITH_A_PREVIEW, ids=WITH_A_PREVIEW_IDS)
def test_a_file_saved_with_a_preview_picture_is_refused(tmp_path, extra, name):
    word = make_docx(tmp_path / "in.docx", BODY, extra=dict(extra))
    excel = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra=dict(extra))

    for src, out in ((word, tmp_path / "out.docx"), (excel, tmp_path / "out.xlsx")):
        with pytest.raises(RecipeError) as refusal:
            prepare(src, word_recipe(src, []), out)

        assert str(refusal.value) == f"This file cannot be used as a template. {thumbnail_refusal(name)}"
        assert not out.exists()


def test_the_command_refuses_a_preview_picture(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", para("OLD NAME"), extra={"docProps/thumbnail.jpeg": PICTURE})
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 0, "text": "{{applicant_name}}"},
    ])), encoding="utf-8")
    out = tmp_path / "out.docx"

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(out))

    assert str(error.value) == (
        f"This file cannot be used as a template. {thumbnail_refusal('docProps/thumbnail.jpeg')}"
    )
    assert "OLD" not in "".join(capsys.readouterr())
    assert not out.exists()


# --- numbered rows ---


def numbered_rows(tmp_path, *texts):
    """A file with one text for each of `texts`, and a recipe that sets them."""
    src = make_docx(tmp_path / "in.docx", "".join(para("OLD NAME") for _ in texts))
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": index, "text": text}
        for index, text in enumerate(texts)
    ])), encoding="utf-8")
    return src, recipe, tmp_path / "out.docx"


@pytest.mark.parametrize(
    "texts, problems",
    [
        (["{{family.1.name_en}}", "{{family.3.name_en}}"], "The numbered rows of family have no row 2."),
        (
            ["{{family.1.name_en}} {{family.1.birth_date|ymd_slash}}", "{{family.2.name_en}}"],
            "Row 2 of family has no placeholder for birth_date, which other rows of the group have.",
        ),
    ],
    ids=["rows 1 and 3", "a row with a field missing"],
)
def test_a_recipe_that_would_leave_a_numbered_row_or_field_out_is_not_written(tmp_path, texts, problems):
    # The upload would refuse such a template, so it is not produced.
    src, recipe, out = numbered_rows(tmp_path, *texts)

    with pytest.raises(CommandError) as error:
        call_command("prepare_template", str(src), str(recipe), str(out))

    assert str(error.value) == (
        "The prepared file would have these problems, so nothing was written. " + problems
    )
    assert not out.exists()


def test_a_recipe_with_consistent_numbered_rows_is_written(tmp_path, capsys):
    src, recipe, out = numbered_rows(tmp_path, "{{family.1.name_en}}", "{{family.2.name_en}}")

    call_command("prepare_template", str(src), str(recipe), str(out))

    assert capsys.readouterr().out.splitlines()[:3] == [
        "Wrote the template with 2 different placeholders:", "  family.1.name_en", "  family.2.name_en",
    ]
    assert out.exists()
