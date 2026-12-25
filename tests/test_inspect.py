import io

import pytest
from django.core.management import CommandError, call_command

from documents.filling.inspect import blockers, describe, sha256_of, shown, text_node_count
from documents.filling.package import NotOffice
from documents.management.commands.inspect_template import Command

from .office import C_NS, CUSTOM_PART, custom_properties_xml, make_docx, make_xlsx, para, row, table

EMPTY_CELL = "<w:tc><w:p w:rsidR=\"001\"/></w:tc>"
BODY = (
    para("Name:", "OLD NAME")
    + table(
        row("School", "From"),
        row("OLD SCHOOL A", "3001"),
        row("OLD SCHOOL B", "3002"),
        "<w:tr>" + EMPTY_CELL + EMPTY_CELL + "</w:tr>",
    )
)
GUIDE = '<si><t>年収</t><rPh sb="0" eb="2"><t>ネンシュウ</t></rPh></si>'
# Each of these makes prepare_template refuse the file: (part, content, word in the message).
BLOCKED_WORD = [
    ("word/document.xml",
     '<w:document><w:body><w:p><w:ins w:id="1"><w:r><w:t>new</w:t></w:r></w:ins></w:p></w:body></w:document>',
     "tracked changes"),
    ("word/document.xml",
     "<w:document><w:body><w:p><w:del><w:r><w:delText>old</w:delText></w:r></w:del></w:p></w:body></w:document>",
     "tracked changes"),
    ("word/header1.xml", "<w:hdr><w:p><w:r><w:delText>old</w:delText></w:r></w:p></w:hdr>", "tracked changes"),
    ("word/comments.xml", "<w:comments/>", "comments"),
    ("word/footnotes.xml", "<w:footnotes><w:footnote><w:p><w:r><w:t>a note</w:t></w:r></w:p></w:footnote></w:footnotes>",
     "footnote or endnote"),
    ("word/endnotes.xml", "<w:endnotes><w:endnote><w:p><w:r><w:t>a note</w:t></w:r></w:p></w:endnote></w:endnotes>",
     "footnote or endnote"),
]
BLOCKED_EXCEL = [
    ("xl/comments1.xml", "<comments><commentList/></comments>", "cell comments"),
    ("xl/worksheets/sheet2.xml",
     '<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>typed in place</t></is></c></row></sheetData></worksheet>',
     "inline strings"),
]
CUSTOM_REFUSAL = (
    "docProps/custom.xml: the file has custom document properties, "
    "which have to be removed in Word or Excel before it can be used."
)
_ONE_PROPERTY = custom_properties_xml("OLD PROPERTY")
# Each of these is a custom properties part that holds a property.
WITH_PROPERTIES = [
    _ONE_PROPERTY,
    custom_properties_xml("OLD PROPERTY", "OLD PROPERTY TWO"),
    _ONE_PROPERTY.replace("<property", "<op:property").replace("</property", "</op:property"),
    '<Properties><property name="OLD PROPERTY"/></Properties>',
    _ONE_PROPERTY.encode("utf-16"),
]
WITH_PROPERTIES_IDS = ["one", "two", "with a prefix", "with no value", "written as UTF-16"]
# And each of these holds none.
WITHOUT_PROPERTIES = [custom_properties_xml(), "<Properties/>", "<Properties>\n</Properties>"]


def test_inspect_lists_structure_without_any_text(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY + para("Name: {{applicant_name}} {{birth_date|year}}"))

    lines = describe(src)

    assert lines[0] == f"sha256 {sha256_of(src)}"
    assert "word/document.xml table 0: 4 rows" in lines
    assert "word/document.xml text 1 (body): 8 characters" in lines
    assert "word/document.xml text 4 (table 0 row 1): 12 characters" in lines
    assert "word/document.xml table 0 row 3 cell 1: empty" in lines
    assert (
        "word/document.xml text 8 (body): 44 characters, "
        "placeholders {{applicant_name}} {{birth_date|year}}"
    ) in lines
    assert "OLD" not in "\n".join(lines) and "3001" not in "\n".join(lines)


def test_show_text_adds_the_text(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY)

    lines = describe(src, show_text=True)

    assert "word/document.xml text 1 (body): 8 characters, text 'OLD NAME'" in lines


def test_inspect_lists_strings_cells_sheet_names_and_drawing_text(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx", ["OLD NAME", GUIDE], {"A1": 0, "B1": "12000", "C1": 0, "D1": "=B1*2"},
        drawing="OLD SEAL",
    )

    lines = describe(src)

    assert "sheet 1 name: 6 characters" in lines
    assert "string 0 (A1, C1): 8 characters" in lines
    assert "string 1 (unused): 2 characters" in lines
    assert "xl/worksheets/sheet1.xml cell B1: number" in lines
    assert "xl/worksheets/sheet1.xml cell D1: formula" in lines
    assert "xl/drawings/drawing1.xml text 0: 8 characters" in lines
    assert "OLD" not in "\n".join(lines) and "12000" not in "\n".join(lines)

    with_text = describe(src, show_text=True)
    assert "sheet 1 name: 6 characters, text 'Sheet1'" in with_text
    assert "string 1 (unused): 2 characters, text '年収'" in with_text
    assert "xl/worksheets/sheet1.xml cell B1: number, value 12000" in with_text


def test_every_part_is_listed_with_its_text_nodes(tmp_path):
    core = "<cp:coreProperties><dc:creator>OLD AUTHOR</dc:creator><dc:title></dc:title></cp:coreProperties>"
    src = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/core.xml": core, "customXml/item1.xml": "<a> </a>"})

    lines = describe(src)

    assert f"part docProps/core.xml: {len(core)} bytes, 1 text nodes" in lines
    assert "part customXml/item1.xml: 8 bytes, 0 text nodes" in lines
    assert "part word/media/image1.bin: 256 bytes" in lines
    assert any(line.startswith("part word/document.xml: ") and line.endswith(", 8 text nodes") for line in lines)
    assert "OLD AUTHOR" not in "\n".join(lines)

    with_text = describe(src, show_text=True)
    assert "part docProps/core.xml text: 'OLD AUTHOR'" in with_text
    assert not any(line.startswith("part word/document.xml text:") for line in with_text)


def test_text_nodes_are_counted_wherever_they_are():
    assert text_node_count("<a><b>one</b><c> </c><d>two<e/>three</d></a>") == 3


@pytest.mark.parametrize("name, content, expected", BLOCKED_WORD)
def test_word_content_the_engine_never_reads_is_reported(tmp_path, name, content, expected):
    src = make_docx(tmp_path / "in.docx", BODY, extra={name: content})

    refused = [line for line in describe(src) if line.startswith("refused: ")]

    assert len(refused) == 1
    assert refused[0].startswith(f"refused: {name}") and expected in refused[0]
    assert any(line.startswith(f"part {name}: ") for line in describe(src))


@pytest.mark.parametrize("name, content, expected", BLOCKED_EXCEL)
def test_excel_content_the_engine_never_reads_is_reported(tmp_path, name, content, expected):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    refused = [line for line in describe(src) if line.startswith("refused: ")]

    assert len(refused) == 1
    assert refused[0].startswith(f"refused: {name}") and expected in refused[0]


def test_ordinary_files_have_nothing_refused(tmp_path):
    separators = "<w:footnotes><w:footnote w:type=\"separator\"><w:p/></w:footnote></w:footnotes>"
    borders = para("x").replace("<w:p>", "<w:p><w:pPr><w:insideH w:val=\"single\"/></w:pPr>")
    docx = make_docx(tmp_path / "in.docx", BODY + borders, extra={"word/footnotes.xml": separators})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0})

    assert not [line for line in describe(docx) + describe(xlsx) if line.startswith("refused")]
    assert blockers({"word/media/image1.bin": b"\xff<w:ins>"}) == []


def test_the_command_prints_structure_and_text_only_on_request(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY)

    call_command("inspect_template", str(src))
    assert capsys.readouterr().out.splitlines() == describe(src)

    call_command("inspect_template", str(src), "--show-text")
    assert capsys.readouterr().out.splitlines() == describe(src, show_text=True)


def test_the_command_writes_utf8_whatever_the_console_uses(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("氏名"))
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")

    call_command("inspect_template", str(src), "--show-text", stdout=console)
    console.flush()

    assert "text '氏名'" in raw.getvalue().decode("utf-8")


def test_other_files_are_refused(tmp_path):
    (tmp_path / "in.pdf").write_bytes(b"%PDF-1.7")

    with pytest.raises(NotOffice):
        describe(tmp_path / "in.pdf")


MARKER = "ZQMARK"


def test_a_part_name_office_did_not_make_up_is_never_printed(tmp_path):
    # A picture or an embedded file can be named after a person.
    extra = {
        f"word/media/{MARKER}.png": b"x",
        f"word/embeddings/{MARKER} 1.xlsx": b"x",
        f"word/{MARKER}.xml": "<w:ins/>",
        "word/media/a\nrefused: nothing.png": b"x",
    }
    docx = make_docx(tmp_path / "in.docx", para("x"), extra=extra)
    sheet = '<worksheet><sheetData><row><c r="A1"><f>1+1</f><v>2</v></c><c r="B1"><v>3</v></c></row></sheetData></worksheet>'
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={f"xl/worksheets/{MARKER}.xml": sheet})

    lines = describe(docx) + describe(xlsx)

    assert MARKER not in "\n".join(lines)
    assert not [line for line in lines if "\n" in line or line == "refused: nothing.png: 1 bytes"]
    assert "part [name not shown]: 1 bytes" in lines
    assert "refused: [name not shown] has tracked changes. Accept or reject them all in Word." in lines
    assert "[name not shown] cell A1: formula" in lines and "[name not shown] cell B1: number" in lines
    assert "part word/media/image1.bin: 256 bytes" in lines
    assert "part xl/printerSettings/printerSettings1.bin: 256 bytes" in lines


def test_a_text_cell_that_does_not_point_at_a_string_is_not_quoted(tmp_path):
    sheet = f'<worksheet><sheetData><row><c r="A1" t="s"><v>{MARKER} 7</v></c></row></sheetData></worksheet>'
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={"xl/worksheets/sheet1.xml": sheet})

    lines = describe(xlsx)

    assert MARKER not in "\n".join(lines)
    assert "xl/worksheets/sheet1.xml cell A1: a text cell the portal cannot read" in lines


@pytest.mark.parametrize("make", ["missing", "not office", "not utf-8"])
def test_the_command_reports_an_error_without_the_path_or_the_content(tmp_path, capsys, make):
    folder = tmp_path / MARKER
    folder.mkdir()
    path = folder / f"{MARKER}.docx"
    if make == "not office":
        path.write_bytes(MARKER.encode())
    elif make == "not utf-8":
        make_docx(path, "", extra={"word/document.xml": f"<w:t>{MARKER}</w:t>".encode("utf-16")})

    with pytest.raises(CommandError) as error:
        call_command("inspect_template", str(path))

    assert MARKER not in str(error.value)
    assert MARKER not in "".join(capsys.readouterr())


@pytest.mark.parametrize("option", ["--show", "--sh", "-s"])
def test_show_text_must_be_typed_in_full(tmp_path, option):
    src = make_docx(tmp_path / "in.docx", para(MARKER))
    out = io.StringIO()

    with pytest.raises(CommandError):
        call_command("inspect_template", str(src), option, stdout=out)

    assert MARKER not in out.getvalue()


@pytest.mark.parametrize(
    "name",
    [
        "_rels/.rels",
        "[Content_Types].xml",
        "word/_rels/document.xml.rels",
        "word/media/image12.PNG",
        "xl/worksheets/sheet3.xml",
        "customXml/itemProps1.xml",
        "docProps/thumbnail.jpeg",
    ],
)
def test_a_name_office_makes_up_is_shown(name):
    assert shown(name) == name


@pytest.mark.parametrize(
    "name",
    [
        "word/media/person.png",
        "word/media/image person.png",
        "word/media/image0000000000.png",
        "word/media/1234.png",
        "word//x.xml",
        "word/media/.png",
        "word\\media\\person.png",
        "word/document.xml\n",
        "word/media/image\x1b[2J.png",
        "word/media/image１.png",
        "xl/worksheets/sheet\u212a.xml",
    ],
)
def test_any_other_name_is_hidden(name):
    assert shown(name) == "[name not shown]"


@pytest.mark.parametrize("name", ["xl/comments0000000000.xml", "xl/comments１２３.xml"])
def test_a_refusal_never_prints_a_name_office_did_not_make_up(tmp_path, name):
    # A long run of digits is what a phone or an account number looks like.
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={name: "<comments/>"})

    lines = describe(xlsx)

    assert name not in "\n".join(lines)
    assert "refused: [name not shown]: the workbook has cell comments. Delete them in Excel." in lines
    assert blockers({name: b"<comments/>"}) == [
        "[name not shown]: the workbook has cell comments. Delete them in Excel."
    ]


def test_a_cell_reference_excel_would_not_write_is_not_listed(tmp_path):
    cells = '<c r="ZQMARKZQMARK1"><v>1</v></c><c r="A12345678901"><v>1</v></c><c r="A１"><v>1</v></c>'
    sheet = f"<worksheet><sheetData><row>{cells}</row></sheetData></worksheet>"
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={"xl/worksheets/sheet1.xml": sheet})

    assert not [line for line in describe(xlsx) if " cell " in line]


def test_a_usage_error_never_repeats_what_was_typed(capsys):
    # A path with a space, typed without quotes, arrives as two arguments.
    with pytest.raises(CommandError) as error:
        call_command("inspect_template", MARKER, "x.docx")
    assert MARKER not in str(error.value)

    for arguments in ([MARKER, "x.docx"], ["x.docx", f"--show-text={MARKER}"], ["x.docx", "--verbosity", MARKER]):
        with pytest.raises(SystemExit):
            Command().run_from_argv(["manage.py", "inspect_template", *arguments])
        out, err = capsys.readouterr()
        assert MARKER not in out + err
        assert "Put the path in quotes" in err


def test_a_placeholder_is_printed_on_one_line(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("{{applicant_name|\n upper}}"))

    lines = describe(src)

    assert "word/document.xml text 0 (body): 26 characters, placeholders {{applicant_name| upper}}" in lines
    assert not [line for line in lines if "\n" in line]


def test_a_text_cell_with_an_absurd_position_is_not_read_as_a_number(tmp_path):
    sheet = f'<worksheet><sheetData><row><c r="A1" t="s"><v>{"9" * 5000}</v></c></row></sheetData></worksheet>'
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["x"], {"A1": 0}, extra={"xl/worksheets/sheet1.xml": sheet})

    assert "xl/worksheets/sheet1.xml cell A1: a text cell the portal cannot read" in describe(xlsx)


# --- custom document properties ---


def refused_lines(path):
    return [line for line in describe(path) if line.startswith("refused: ")]


@pytest.mark.parametrize("content", WITH_PROPERTIES, ids=WITH_PROPERTIES_IDS)
def test_custom_document_properties_are_reported(tmp_path, content):
    docx = make_docx(tmp_path / "in.docx", BODY, extra={CUSTOM_PART: content})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={CUSTOM_PART: content})

    assert refused_lines(docx) == [f"refused: {CUSTOM_REFUSAL}"]
    assert refused_lines(xlsx) == [f"refused: {CUSTOM_REFUSAL}"]
    # Neither a property's name nor its value is printed.
    assert "OLD" not in "\n".join(describe(docx) + describe(xlsx))
    assert any(line.startswith(f"part {CUSTOM_PART}: ") for line in describe(docx))


@pytest.mark.parametrize("content", WITHOUT_PROPERTIES)
def test_a_custom_properties_part_that_holds_no_property_is_not_refused(tmp_path, content):
    docx = make_docx(tmp_path / "in.docx", BODY, extra={CUSTOM_PART: content})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={CUSTOM_PART: content})

    assert refused_lines(docx) == [] and refused_lines(xlsx) == []


def test_only_the_custom_properties_part_is_read_for_properties():
    # The same word in another part is that part's own business.
    assert blockers({"docProps/app.xml": b"<Properties><property/></Properties>"}) == []
    assert blockers({CUSTOM_PART: _ONE_PROPERTY.encode()}) == [CUSTOM_REFUSAL]
    # Office reads a part's name whatever its capitals.
    assert blockers({"docProps/Custom.xml": _ONE_PROPERTY.encode()}) == [
        CUSTOM_REFUSAL.replace("custom.xml", "Custom.xml")
    ]


def test_the_command_shows_custom_properties_as_refused_without_their_text(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY, extra={CUSTOM_PART: _ONE_PROPERTY})

    call_command("inspect_template", str(src))

    printed = capsys.readouterr().out
    assert f"refused: {CUSTOM_REFUSAL}" in printed.splitlines()
    assert "OLD" not in printed


# --- custom document properties under another name ---

STRICT_C_NS = "http://purl.oclc.org/ooxml/officeDocument/customProperties"
_STRICT_PROPERTY = _ONE_PROPERTY.replace(C_NS, STRICT_C_NS)
# Word and LibreOffice find the part through a relationship, not by its
# name: the first of these names is hidden, the second has no .xml ending.
RELOCATED_PARTS = ["docProps/props9.xml", "docProps/custom2.bin"]
RELOCATED_WITH_PROPERTIES = [
    _ONE_PROPERTY,
    _STRICT_PROPERTY,
    _ONE_PROPERTY.replace("<property", "<op:property").replace("</property", "</op:property"),
    _ONE_PROPERTY.encode("utf-16"),
]
RELOCATED_IDS = ["transitional", "strict", "with a prefix", "written as UTF-16"]
# Parts that name the custom properties part without being one.
ROOT_RELATIONSHIPS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId4" Target="docProps/custom.xml" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"/>'
    '<Relationship Id="rId5" Target="docProps/custom.xml" '
    'Type="http://purl.oclc.org/ooxml/officeDocument/relationships/customProperties"/>'
    "</Relationships>"
)
CONTENT_TYPES = (
    '<Types><Override PartName="/docProps/custom.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.custom-properties+xml"/>'
    '<property name="not a document property"/></Types>'
)


def custom_refusal(name):
    return CUSTOM_REFUSAL.replace(CUSTOM_PART, shown(name))


def as_bytes(content):
    return content if isinstance(content, bytes) else content.encode()


@pytest.mark.parametrize("name", RELOCATED_PARTS)
@pytest.mark.parametrize("content", RELOCATED_WITH_PROPERTIES, ids=RELOCATED_IDS)
def test_custom_properties_under_another_name_are_refused(tmp_path, name, content):
    assert blockers({name: as_bytes(content)}) == [custom_refusal(name)]

    docx = make_docx(tmp_path / "in.docx", BODY, extra={name: content})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    assert refused_lines(docx) == [f"refused: {custom_refusal(name)}"]
    assert refused_lines(xlsx) == [f"refused: {custom_refusal(name)}"]
    assert "OLD" not in "\n".join(describe(docx) + describe(xlsx))


def test_the_refusal_of_a_relocated_part_names_it_only_as_shown():
    assert custom_refusal("docProps/props9.xml").startswith("[name not shown]: the file has custom")
    assert custom_refusal("docProps/custom2.bin").startswith("docProps/custom2.bin: the file has custom")


@pytest.mark.parametrize("name", RELOCATED_PARTS)
@pytest.mark.parametrize(
    "content",
    [custom_properties_xml(), custom_properties_xml().replace(C_NS, STRICT_C_NS), custom_properties_xml().encode("utf-16")],
)
def test_a_relocated_custom_properties_part_that_holds_no_property_is_not_refused(name, content):
    assert blockers({name: as_bytes(content)}) == []


def test_parts_that_only_point_at_the_custom_properties_part_are_not_refused():
    assert blockers({"_rels/.rels": ROOT_RELATIONSHIPS.encode(), "[Content_Types].xml": CONTENT_TYPES.encode()}) == []


def test_a_part_under_the_usual_name_and_one_under_another_are_both_reported():
    parts = {CUSTOM_PART: _ONE_PROPERTY.encode(), "docProps/custom2.bin": _STRICT_PROPERTY.encode()}

    assert blockers(parts) == [CUSTOM_REFUSAL, custom_refusal("docProps/custom2.bin")]


# --- a preview picture of the first page ---

THUMBNAIL_WORDS = (
    ": the file was saved with a preview picture, which has to be removed before it can "
    'be used (in Word: File, Info, Properties, Advanced Properties, untick "Save Thumbnails '
    'for All Word Documents", then save).'
)
THUMBNAIL_NAMES = [
    "docProps/thumbnail.jpeg",
    "docProps/thumbnail.emf",
    "docProps/Thumbnail.WMF",
    "DOCPROPS/THUMBNAIL.PNG",
    "docProps/thumbnail.xml",
    "docProps/thumbnail",
]
THUMBNAIL_TYPE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"
STRICT_THUMBNAIL_TYPE = "http://purl.oclc.org/ooxml/officeDocument/relationships/metadata/thumbnail"
PICTURE = b"\xff\xd8 made-up picture"


def thumbnail_refusal(name):
    return shown(name) + THUMBNAIL_WORDS


def root_relationships(*relationships):
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(relationships)
        + "</Relationships>"
    )


# Each of these root relationships points at word/media/image7.jpeg as the thumbnail.
THUMBNAIL_RELATIONSHIPS = [
    f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="word/media/image7.jpeg"/>',
    f'<Relationship Target="/word/media/image7.jpeg" Id="rId2" Type="{THUMBNAIL_TYPE}" />',
    f"<Relationship Id='rId2' Type='{THUMBNAIL_TYPE}' Target='word/media/image7.jpeg'/>",
    f'<Relationship Id="rId2" Type="{STRICT_THUMBNAIL_TYPE}" Target="word/media/image7.jpeg"/>',
    f'<pr:Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="word/media/../media/Image7.JPEG"/>',
    f'<Relationship Id="rId2"\n Type="{THUMBNAIL_TYPE}"\n Target="word/media/image%37.jpeg"></Relationship>',
]
THUMBNAIL_RELATIONSHIP_IDS = [
    "plain", "leading slash and another order", "single quotes", "strict", "prefix, dots and capitals",
    "line breaks and an escaped character",
]


@pytest.mark.parametrize("name", THUMBNAIL_NAMES)
def test_a_preview_picture_is_refused(tmp_path, name):
    assert blockers({name: PICTURE}) == [thumbnail_refusal(name)]

    docx = make_docx(tmp_path / "in.docx", BODY, extra={name: PICTURE})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: PICTURE})

    assert refused_lines(docx) == [f"refused: {name}{THUMBNAIL_WORDS}"]
    assert refused_lines(xlsx) == [f"refused: {name}{THUMBNAIL_WORDS}"]


@pytest.mark.parametrize("relationship", THUMBNAIL_RELATIONSHIPS, ids=THUMBNAIL_RELATIONSHIP_IDS)
def test_a_preview_picture_under_another_name_is_refused(relationship):
    parts = {"_rels/.rels": root_relationships(relationship).encode(), "word/media/image7.jpeg": PICTURE}

    assert blockers(parts) == [thumbnail_refusal("word/media/image7.jpeg")]


def test_a_preview_picture_under_a_name_office_did_not_make_up_is_refused_without_the_name(tmp_path):
    relationship = f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="docProps/{MARKER}.jpeg"/>'
    extra = {"_rels/.rels": root_relationships(relationship).encode("utf-16"), f"docProps/{MARKER}.jpeg": PICTURE}
    docx = make_docx(tmp_path / "in.docx", BODY, extra=extra)

    assert refused_lines(docx) == [f"refused: [name not shown]{THUMBNAIL_WORDS}"]
    assert MARKER not in "\n".join(describe(docx))


def test_a_preview_picture_found_by_name_and_by_relationship_is_reported_once():
    relationship = f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="docProps/thumbnail.jpeg"/>'
    parts = {"_rels/.rels": root_relationships(relationship).encode(), "docProps/thumbnail.jpeg": PICTURE}

    assert blockers(parts) == [thumbnail_refusal("docProps/thumbnail.jpeg")]


@pytest.mark.parametrize(
    "relationship",
    [
        # Another kind of relationship to a picture.
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        'Target="word/media/image7.jpeg"/>',
        # A thumbnail kept outside the file: no part of the file is one.
        f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="word/media/image7.jpeg" TargetMode="External"/>',
        # A relationship to a part the file does not have.
        f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="word/media/image8.jpeg"/>',
    ],
    ids=["another type", "external", "no such part"],
)
def test_root_relationships_that_point_at_no_preview_picture_refuse_nothing(relationship):
    parts = {"_rels/.rels": root_relationships(relationship).encode(), "word/media/image7.jpeg": PICTURE}

    assert blockers(parts) == []


def test_only_the_root_relationships_and_the_preview_name_are_read_for_a_preview():
    relationship = f'<Relationship Id="rId2" Type="{THUMBNAIL_TYPE}" Target="media/image7.jpeg"/>'
    parts = {
        "word/_rels/document.xml.rels": root_relationships(relationship).encode(),
        "word/media/image7.jpeg": PICTURE,
        "word/media/thumbnail.jpeg": PICTURE,
    }

    assert blockers(parts) == []


def test_the_command_shows_a_preview_picture_as_refused(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/thumbnail.jpeg": PICTURE})

    call_command("inspect_template", str(src))

    printed = capsys.readouterr().out.splitlines()
    assert f"refused: docProps/thumbnail.jpeg{THUMBNAIL_WORDS}" in printed
    assert f"part docProps/thumbnail.jpeg: {len(PICTURE)} bytes" in printed
