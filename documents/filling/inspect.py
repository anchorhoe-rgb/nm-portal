"""List what is inside a template, with the positions a recipe refers to.

By default only structure is listed: part names, positions, lengths and
placeholders. The text itself, which in an unprepared template is a past
student's data, is listed only when `show_text` is asked for."""

import hashlib
import posixpath
import re
from html import unescape
from urllib.parse import unquote

from .package import kind_of, read_package
from .placeholders import (
    DRAWING_TEXT,
    PHONETIC,
    SHARED_STRING,
    SHEET_TEXT,
    WORD_ROW,
    WORD_TEXT,
    find,
)
from .scan import SHARED_STRINGS_PART, drawing_parts, sheet_parts, word_parts

WORD_TABLE = re.compile(r"<w:tbl>.*?</w:tbl>", re.S)
WORD_CELL = re.compile(r"<w:tc>.*?</w:tc>", re.S)
# A cell reference as Excel writes it: up to three letters and seven digits.
SHEET_CELL = re.compile(r'<c r="([A-Z]{1,3}[0-9]{1,7})"([^>/]*)>(.*?)</c>', re.S)
FORMULA = re.compile(r"<f[ >/]")
_VALUE = re.compile(r"<v>([^<]*)</v>")
_SHEET_NAME = re.compile(r'<sheet [^>]*?\bname="([^"]*)"')
# Any text between two tags that is not only spacing.
_CHARACTER_DATA = re.compile(r">([^<]*[^<\s][^<]*)<")
_TRACKED = re.compile(r"<w:(?:ins|del|delText)[ >/]")
_INLINE_STRING = re.compile(r"<is[ >]")
# Where Word and Excel keep custom document properties: names and values
# that staff or an add-in typed. The recipe copies the part as it is, and
# LibreOffice can carry its content into a PDF.
_CUSTOM_PROPERTIES_PART = "docprops/custom.xml"
# Word and LibreOffice find that part through a relationship, not by its
# name, so it is also known by what it is written in: the namespace of
# custom properties, as Office writes it and as the Strict format does.
_CUSTOM_PROPERTIES_NAMESPACES = (
    b"http://schemas.openxmlformats.org/officeDocument/2006/custom-properties",
    b"http://purl.oclc.org/ooxml/officeDocument/customProperties",
)
_CUSTOM_PROPERTY = re.compile(r"<(?:[\w.-]+:)?property[\s>/]")
# A picture of the first page of whatever the file last held, which nothing
# reads. Office names it docProps/thumbnail with the picture's ending; the
# package's own relationships can point at one under any name.
_THUMBNAIL_PART = re.compile(r"docprops/thumbnail(\.[^/]*)?")
_ROOT_RELATIONSHIPS_PART = "_rels/.rels"
_RELATIONSHIP = re.compile(r"<(?:[\w.-]+:)?Relationship\s[^>]*>")
_THUMBNAIL_TYPE = "/metadata/thumbnail"
_XML_NAMES = (".xml", ".rels", ".vml")
# The words Word and Excel build part names from. A name made only of
# these and digits says nothing about a person; any other name is hidden,
# because a picture or an embedded file can be named after one.
_ORDINARY_WORDS = frozenset(
    """[content_types] _rels app bin calcchain chart charts comments commentsextended
    commentsextensible commentsids core custom customxml docmetadata docprops docx document
    drawing drawings embeddings emf endnotes externallink externallinks font fonts fonttable
    footer footnotes gif glossary header image item itemprops jpeg jpg labelinfo media
    numbering odttf oleobject people png printersettings rels settings sharedstrings sheet
    styles styleswitheffects table tables theme thumbnail vml vmldrawing websettings wmf
    word workbook worksheets xl xlsx xml""".split()
)
# An ordinary word, then at most four digits: image12, sheet3.
_NUMBERED_WORD = re.compile(r"([^0-9]*)[0-9]{0,4}")
HIDDEN_NAME = "[name not shown]"


def shown(name):
    """A part's name as it may be printed: itself when Office made it up."""
    if name == "_rels/.rels":
        return name
    if not name.isascii():
        return HIDDEN_NAME
    for word in re.split(r"[/.]", name.lower()):
        numbered = _NUMBERED_WORD.fullmatch(word)
        if numbered is None or numbered.group(1) not in _ORDINARY_WORDS:
            return HIDDEN_NAME
    return name


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def is_xml(name):
    return name.lower().endswith(_XML_NAMES)


def text_node_count(xml):
    """How many pieces of text an XML part holds, wherever they are."""
    return len(_CHARACTER_DATA.findall(xml))


def _attribute(tag, name):
    """The value of one attribute of a tag, or None."""
    found = re.search(rf"""\s{name}\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)
    if found is None:
        return None
    return found.group(1) if found.group(1) is not None else found.group(2)


def _thumbnail_parts(parts):
    """The names of the parts that are a preview picture: by name, and by
    a thumbnail relationship in the package's own relationships."""
    by_lower_name = {name.lower(): name for name in parts}
    found = {name for name in parts if _THUMBNAIL_PART.fullmatch(name.lower())}
    for name in parts:
        if name.lower() != _ROOT_RELATIONSHIPS_PART:
            continue
        # NUL characters are taken out as for custom properties below.
        xml = parts[name].replace(b"\x00", b"").decode("utf-8", "replace")
        for relationship in _RELATIONSHIP.finditer(xml):
            tag = relationship.group(0)
            type_, target = _attribute(tag, "Type"), _attribute(tag, "Target")
            if type_ is None or target is None or not unescape(type_).strip().endswith(_THUMBNAIL_TYPE):
                continue
            if (_attribute(tag, "TargetMode") or "").strip().lower() == "external":
                continue
            # A target is written from the top of the package, as a URI.
            path = posixpath.normpath("/" + unquote(unescape(target).strip())).lstrip("/")
            if path.lower() in by_lower_name:
                found.add(by_lower_name[path.lower()])
    return found


def blockers(parts):
    """Reasons prepare_template and the upload refuse a package: kinds of
    content the filling engine never reads (tracked changes, comments,
    notes, inline strings, custom document properties, a preview picture),
    where a past student's data could stay unseen. Each message names the
    part as `shown` gives it and says nothing of what the part holds."""
    problems = []
    thumbnails = _thumbnail_parts(parts)
    for name in sorted(parts):
        if is_xml(name):
            problems += _xml_blockers(name, parts[name].decode("utf-8", "replace"))
        # XML has no NUL character, so taking them out hides nothing, and a
        # part written as UTF-16 is then read like any other.
        plain = parts[name].replace(b"\x00", b"")
        if (
            name.lower() == _CUSTOM_PROPERTIES_PART
            or any(namespace in plain for namespace in _CUSTOM_PROPERTIES_NAMESPACES)
        ) and _CUSTOM_PROPERTY.search(plain.decode("utf-8", "replace")):
            problems.append(
                f"{shown(name)}: the file has custom document properties, "
                "which have to be removed in Word or Excel before it can be used."
            )
        if name in thumbnails:
            problems.append(
                f"{shown(name)}: the file was saved with a preview picture, which has to be "
                "removed before it can be used (in Word: File, Info, Properties, Advanced "
                'Properties, untick "Save Thumbnails for All Word Documents", then save).'
            )
    return problems


def _xml_blockers(name, xml):
    """The refusals that are read from one XML part alone."""
    problems = []
    if name.startswith("word/") and _TRACKED.search(xml):
        problems.append(f"{shown(name)} has tracked changes. Accept or reject them all in Word.")
    if name == "word/comments.xml":
        problems.append(f"{shown(name)}: the document has comments. Delete them in Word.")
    if name in ("word/footnotes.xml", "word/endnotes.xml") and any(
        node.group(2).strip() for node in WORD_TEXT.finditer(xml)
    ):
        problems.append(f"{shown(name)} has footnote or endnote text. Templates cannot have notes.")
    if re.fullmatch(r"xl/comments\d*\.xml", name):
        problems.append(f"{shown(name)}: the workbook has cell comments. Delete them in Excel.")
    if name.startswith("xl/worksheets/") and _INLINE_STRING.search(xml):
        problems.append(f"{shown(name)} has inline strings, which the filling engine does not read.")
    return problems


def word_rows(xml):
    """[(table, row, start, end)] for every table row of a Word part."""
    rows = []
    for table_number, table in enumerate(WORD_TABLE.finditer(xml)):
        for row_number, row in enumerate(WORD_ROW.finditer(table.group(0))):
            rows.append((table_number, row_number, table.start() + row.start(), table.start() + row.end()))
    return rows


def string_text(item):
    """The text of one shared string, without its phonetic guide."""
    return "".join(node.group(2) for node in SHEET_TEXT.finditer(PHONETIC.sub("", item)))


def _about(text, show_text):
    """What may be said about a piece of text: its length and the
    placeholders in it, and the text itself only when asked for."""
    note = f"{len(text)} characters"
    # One line each: a placeholder may be written with a line break inside it.
    placeholders = [" ".join(placeholder.raw.split()) for placeholder in find(text)]
    if placeholders:
        note += ", placeholders " + " ".join(placeholders)
    if show_text:
        note += f", text {text!r}"
    return note


def _describe_word(name, xml, lines, show_text):
    rows = word_rows(xml)
    tables = {}
    for table, _, _, _ in rows:
        tables[table] = tables.get(table, 0) + 1
    for table, count in tables.items():
        lines.append(f"{shown(name)} table {table}: {count} rows")
    for number, node in enumerate(WORD_TEXT.finditer(xml)):
        place = next(
            (f"table {t} row {r}" for t, r, start, end in rows if start <= node.start() < end), "body"
        )
        lines.append(f"{shown(name)} text {number} ({place}): {_about(node.group(2), show_text)}")
    for table, row, start, end in rows:
        for cell_number, cell in enumerate(WORD_CELL.finditer(xml[start:end])):
            if not WORD_TEXT.search(cell.group(0)):
                lines.append(f"{shown(name)} table {table} row {row} cell {cell_number}: empty")


def _describe_excel(parts, lines, show_text):
    if "xl/workbook.xml" in parts:
        names = _SHEET_NAME.findall(parts["xl/workbook.xml"].decode("utf-8"))
        for number, sheet_name in enumerate(names, start=1):
            lines.append(f"sheet {number} name: {_about(sheet_name, show_text)}")
    used = {}
    for name in sheet_parts(parts):
        for cell in SHEET_CELL.finditer(parts[name].decode("utf-8")):
            ref, attributes, body = cell.groups()
            value = _VALUE.search(body)
            if FORMULA.search(body):
                lines.append(f"{shown(name)} cell {ref}: formula")
            elif value is None:
                continue
            elif 't="s"' in attributes:
                if re.fullmatch(r"[0-9]{1,9}", value.group(1)):
                    used.setdefault(int(value.group(1)), []).append(ref)
                else:
                    lines.append(f"{shown(name)} cell {ref}: a text cell the portal cannot read")
            else:
                value_note = f", value {value.group(1)}" if show_text else ""
                lines.append(f"{shown(name)} cell {ref}: number{value_note}")
    if SHARED_STRINGS_PART in parts:
        items = SHARED_STRING.findall(parts[SHARED_STRINGS_PART].decode("utf-8"))
        for number, item in enumerate(items):
            cells = ", ".join(used.get(number, [])) or "unused"
            lines.append(f"string {number} ({cells}): {_about(string_text(item), show_text)}")
    for name in drawing_parts(parts):
        for number, node in enumerate(DRAWING_TEXT.finditer(parts[name].decode("utf-8"))):
            lines.append(f"{shown(name)} text {number}: {_about(node.group(2), show_text)}")


def describe(path, show_text=False):
    """Return the lines that inspect_template prints."""
    kind = kind_of(path)
    entries, parts = read_package(path)
    lines = [f"sha256 {sha256_of(path)}"]
    if kind == "word":
        detailed = set(word_parts(parts))
    else:
        detailed = {SHARED_STRINGS_PART, *sheet_parts(parts), *drawing_parts(parts)}
    for entry in entries:
        name, content = entry.filename, parts[entry.filename]
        if not is_xml(name):
            lines.append(f"part {shown(name)}: {len(content)} bytes")
            continue
        texts = _CHARACTER_DATA.findall(content.decode("utf-8", "replace"))
        lines.append(f"part {shown(name)}: {len(content)} bytes, {len(texts)} text nodes")
        if show_text and texts and name not in detailed:
            # Parts the engine never fills are shown whole, so the owner
            # can see what a recipe cannot reach.
            label = name if shown(name) == name else repr(name)
            lines.append(f"part {label} text: " + " | ".join(repr(text.strip()) for text in texts))
    lines += [f"refused: {problem}" for problem in blockers(parts)]
    if kind == "word":
        for name in word_parts(parts):
            _describe_word(name, parts[name].decode("utf-8"), lines, show_text)
    else:
        _describe_excel(parts, lines, show_text)
    return lines
