"""Turn a real template into one with placeholders, by a recipe.

A recipe is a JSON file of positions and placeholders, so it holds no
personal data and is committed. Every position refers to the source file
as inspect_template prints it, whatever order the operations are in:

    {"source_sha256": "...",
     "operations": [
       {"op": "set_text", "part": "word/document.xml", "index": 14, "text": "{{applicant_name}}"},
       {"op": "insert_cell_text", "part": "word/document.xml", "table": 2, "row": 1, "cell": 0,
        "text": "{{employment.place_name}}"},
       {"op": "delete_rows", "part": "word/document.xml", "table": 3, "rows": [3, 4, 5]},
       {"op": "start_page", "part": "word/document.xml", "index": 146},
       {"op": "set_string", "index": 18, "text": "{{years.1.label}}"},
       {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "D22",
        "text": "{{years.1.income}}"},
       {"op": "set_drawing_text", "part": "xl/drawings/drawing1.xml", "index": 0,
        "text": "{{seal_text}}"}
     ]}

start_page makes the paragraph that holds a text begin a new page, and
removes the empty paragraphs right before it. A form that pushes its second
page down with empty lines would move it whenever a table grows or shrinks.

Two things happen whatever the recipe says. The author, last editor, title,
subject, keywords, description, category, company and manager are blanked
in the document properties, and the folder path Excel saved in the
workbook is removed. And a file with content the
filling engine never reads (tracked changes, comments, notes, inline
strings, custom document properties, a preview picture) is refused, because
a past student's data could stay in it unseen.
"""

import os
import re
import tempfile
from xml.sax.saxutils import escape

from .inspect import FORMULA, WORD_CELL, WORD_TABLE, blockers, sha256_of, shown, word_rows
from .package import kind_of, read_package, write_package
from .placeholders import DRAWING_TEXT, SHARED_STRING, WORD_TEXT, find
from .scan import REQUIRED_PART, SHARED_STRINGS_PART

_EMPTY_PARAGRAPH = re.compile(r"<w:p( [^>]*)?/>")
# Paragraphs that show nothing: no run, bookmark, section break, border or number.
_BLANK_PARAGRAPH = re.compile(
    r"<w:p(?: [^>]*)?/>"
    r"|<w:p(?: [^>]*[^/>])?>(?:<w:pPr\s*/>|<w:pPr>(?:(?!</w:pPr>|<w:sectPr|<w:pBdr|<w:numPr).)*</w:pPr>)?</w:p>",
    re.S,
)
_NO_PROPERTIES = re.compile(r"<w:pPr\s*/>")
_PARAGRAPH_START = re.compile(r"<w:p(?: [^>]*[^/>])?>")
# The paragraph properties that come before pageBreakBefore, in their fixed
# order, and pageBreakBefore itself where the paragraph already has one.
_BEFORE_PAGE_BREAK = re.compile(
    r"<w:pPr>((?:<w:pStyle [^>]*/>)?(?:<w:keepNext(?: [^>]*)?/>)?(?:<w:keepLines(?: [^>]*)?/>)?)"
    r"(?:<w:pageBreakBefore(?: [^>]*)?/>)?"
)
_PAGE_BREAK_OR_BEFORE = re.compile(r"<w:(?:pStyle|keepNext|keepLines|pageBreakBefore)\b")
_COUNT = re.compile(r' count="(\d+)"')
_UNIQUE = re.compile(r' uniqueCount="(\d+)"')
# Document properties that name a person or an organisation, or that staff
# typed about one. LibreOffice copies the title, subject, keywords and
# description into a PDF.
_PROPERTIES = {
    "docProps/core.xml": (
        "dc:creator", "cp:lastModifiedBy", "dc:title",
        "dc:subject", "cp:keywords", "dc:description", "cp:category",
    ),
    "docProps/app.xml": ("Company", "Manager"),
}
# The folder the workbook was last saved in, which often holds a name.
_SAVED_PATH_BLOCK = re.compile(
    r"<mc:AlternateContent\b[^>]*>\s*<mc:Choice\b[^>]*>\s*<x15ac:absPath\b[^>]*/>\s*"
    r"</mc:Choice>\s*</mc:AlternateContent>"
)
_SAVED_PATH = re.compile(r"<x15ac:absPath\b[^>]*/>")


class RecipeError(Exception):
    """Why a recipe was refused. The message names positions and parts as
    inspect_template prints them, never a value the recipe holds: a recipe
    written wrongly could hold a person's details."""


# A cell reference as Excel writes it, as inspect_template lists it.
_CELL = re.compile(r"[A-Z]{1,3}[0-9]{1,7}")


def _position(value):
    # No part has a million texts or rows. A longer number is not a position.
    return type(value) is int and 0 <= value < 1_000_000


def _positions(value):
    return type(value) is list and all(_position(item) for item in value)


def _words(value):
    return type(value) is str


def _cell(value):
    return type(value) is str and _CELL.fullmatch(value) is not None


# What each operation must hold, besides "op": a check for each value.
_SHAPES = {
    "set_text": {"part": _words, "index": _position, "text": _words},
    "insert_cell_text": {
        "part": _words, "table": _position, "row": _position, "cell": _position, "text": _words,
    },
    "delete_rows": {"part": _words, "table": _position, "rows": _positions},
    "start_page": {"part": _words, "index": _position},
    "set_string": {"index": _position, "text": _words},
    "set_cell": {"sheet": _words, "cell": _cell, "text": _words},
    "set_drawing_text": {"part": _words, "index": _position, "text": _words},
}


def _check(recipe):
    """Refuse a recipe that is not written as the module's description says,
    in words that repeat nothing from it but an operation's number."""
    if not isinstance(recipe, dict) or not isinstance(recipe.get("operations"), list):
        raise RecipeError("The recipe is not written correctly: it needs source_sha256 and operations.")
    if set(recipe) - {"source_sha256", "operations"}:
        # A note beside the operations could hold the old text of the template.
        raise RecipeError("The recipe holds more than source_sha256 and operations.")
    for number, operation in enumerate(recipe["operations"], start=1):
        name = operation.get("op") if isinstance(operation, dict) else None
        if not isinstance(name, str) or name not in _SHAPES:
            raise RecipeError(f"Unknown operation: number {number} in the recipe, counting from 1.")
        if not all(fits(operation.get(key)) for key, fits in _SHAPES[name].items()):
            raise RecipeError(f"Operation number {number} in the recipe, counting from 1, is not written correctly.")
        text = operation.get("text", "")
        if text.strip() and not find(text):
            # A recipe is committed: it holds placeholders, never wording
            # that could be the old text of the template.
            raise RecipeError(
                f"Operation number {number} in the recipe, counting from 1, has a text with no "
                "placeholder. A text is empty or holds a placeholder."
            )
        if set(operation) - set(_SHAPES[name]) - {"op"}:
            raise RecipeError(
                f"Operation number {number} in the recipe, counting from 1, holds more than its operation needs."
            )


def _scrub(parts):
    """Blank the properties that name people and remove the saved path."""
    for name, tags in _PROPERTIES.items():
        if name not in parts:
            continue
        xml = parts[name].decode("utf-8")
        for tag in tags:
            xml = re.sub(rf"(<{tag}(?: [^>]*)?>)[^<]*(</{tag}>)", r"\1\2", xml)
        parts[name] = xml.encode("utf-8")
    if "xl/workbook.xml" in parts:
        xml = parts["xl/workbook.xml"].decode("utf-8")
        xml = _SAVED_PATH.sub("", _SAVED_PATH_BLOCK.sub("", xml))
        parts["xl/workbook.xml"] = xml.encode("utf-8")


def _apply(xml, edits):
    """Apply (start, end, replacement) edits, all measured on the original text."""
    edits = sorted(edits, key=lambda edit: edit[0])
    for (_, end, _), (start, _, _) in zip(edits, edits[1:]):
        if start < end:
            raise RecipeError("Two operations change the same place.")
    for start, end, replacement in reversed(edits):
        xml = xml[:start] + replacement + xml[end:]
    return xml


def _nth(pattern, xml, index, what):
    matches = list(pattern.finditer(xml))
    if not 0 <= index < len(matches):
        raise RecipeError(f"There is no {what} {index}.")
    return matches[index]


def _text_edit(pattern, tag, xml, operation):
    node = _nth(pattern, xml, operation["index"], "text")
    new = f'<{tag} xml:space="preserve">' if tag == "w:t" else node.group(1)
    return (node.start(), node.end(), new + escape(operation["text"]) + node.group(3))


def _start_page_edit(xml, operation):
    node = _nth(WORD_TEXT, xml, operation["index"], "text")
    before = xml[:node.start()]
    openings = list(_PARAGRAPH_START.finditer(before))
    if not openings:
        raise RecipeError("start_page needs a text inside a paragraph.")
    opening = openings[-1]
    start, end = opening.start(), opening.end()
    # A paragraph that closes in between is one inside a text box, which
    # comes before the text in the same paragraph.
    if "</w:p>" in before[end:] or any(
        before.count(f"<{tag}>") > before.count(f"</{tag}>") for tag in ("w:tbl", "w:txbxContent")
    ):
        raise RecipeError("start_page needs a text outside tables and text boxes.")
    unread = RecipeError("start_page cannot read the properties of this paragraph.")
    if none := _NO_PROPERTIES.match(xml, end):
        end = none.end()
        properties = "<w:pPr><w:pageBreakBefore/></w:pPr>"
    elif found := _BEFORE_PAGE_BREAK.match(xml, end):
        end = found.end()
        if _PAGE_BREAK_OR_BEFORE.search(xml, end, xml.index("</w:pPr>", end)):
            # Not written the way Word does it: the break would come too early.
            raise unread
        properties = f"<w:pPr>{found.group(1)}<w:pageBreakBefore/>"
    elif "<w:pPr" in before[end:]:
        # The paragraph has properties already, and must not get two.
        raise unread
    else:
        properties = "<w:pPr><w:pageBreakBefore/></w:pPr>"
    blanks = {blank.end(): blank.start() for blank in _BLANK_PARAGRAPH.finditer(before)}
    while start in blanks:
        start = blanks[start]
    return (start, end, opening.group(0) + properties)


def _word_edits(xml, operations):
    by_row = any(operation["op"] in ("insert_cell_text", "delete_rows") for operation in operations)
    if by_row and any(table.group(0).count("<w:tbl>") > 1 for table in WORD_TABLE.finditer(xml)):
        # A row of the outer table cannot be told from a row of the inner one.
        raise RecipeError("Rows cannot be changed in a part that has a table inside a table.")
    rows = {(table, row): (start, end) for table, row, start, end in word_rows(xml)}
    edits = []
    for operation in operations:
        if operation["op"] == "set_text":
            edits.append(_text_edit(WORD_TEXT, "w:t", xml, operation))
            continue
        if operation["op"] == "start_page":
            edits.append(_start_page_edit(xml, operation))
            continue
        if operation["op"] == "delete_rows":
            for row in operation["rows"]:
                if (operation["table"], row) not in rows:
                    raise RecipeError(f"There is no table {operation['table']} row {row}.")
                start, end = rows[(operation["table"], row)]
                edits.append((start, end, ""))
            continue
        # insert_cell_text: put a run into a cell that has no text yet
        start, end = rows.get((operation["table"], operation["row"]), (None, None))
        if start is None:
            raise RecipeError(f"There is no table {operation['table']} row {operation['row']}.")
        cell = _nth(WORD_CELL, xml[start:end], operation["cell"], "cell")
        paragraph = _EMPTY_PARAGRAPH.search(cell.group(0))
        if WORD_TEXT.search(cell.group(0)) or paragraph is None:
            raise RecipeError("insert_cell_text needs a cell with one empty paragraph.")
        run = f'<w:r><w:t xml:space="preserve">{escape(operation["text"])}</w:t></w:r>'
        at = start + cell.start()
        edits.append(
            (at + paragraph.start(), at + paragraph.end(), f"<w:p{paragraph.group(1) or ''}>{run}</w:p>")
        )
    return edits


def _prepare_excel(parts, operations):
    if SHARED_STRINGS_PART not in parts:
        raise RecipeError("The file has no shared strings, so it is not an Excel file.")
    strings = parts[SHARED_STRINGS_PART].decode("utf-8")
    count = len(SHARED_STRING.findall(strings))
    edits, added, sheets, cells = [], [], {}, set()
    for operation in operations:
        item = f'<si><t xml:space="preserve">{escape(operation["text"])}</t></si>'
        if operation["op"] == "set_string":
            old = _nth(SHARED_STRING, strings, operation["index"], "string")
            edits.append((old.start(), old.end(), item))
        elif operation["op"] == "set_cell":
            if operation["sheet"] not in parts:
                raise RecipeError(f"The file has no part {shown(operation['sheet'])}.")
            if (operation["sheet"], operation["cell"]) in cells:
                raise RecipeError("Two operations change the same place.")
            cells.add((operation["sheet"], operation["cell"]))
            sheet = sheets.setdefault(operation["sheet"], parts[operation["sheet"]].decode("utf-8"))
            cell = re.compile(rf'<c r="{operation["cell"]}"([^>/]*)>(.*?)</c>', re.S)
            found = cell.search(sheet)
            if not found:
                raise RecipeError(f"Cell {operation['cell']} has no value to replace.")
            if FORMULA.search(found.group(2)):
                raise RecipeError(f"Cell {operation['cell']} holds a formula and is left alone.")
            attributes = re.sub(r'\s*\bt="[^"]*"', "", found.group(1))
            position = count + len(added)
            added.append(item)
            sheets[operation["sheet"]] = cell.sub(
                f'<c r="{operation["cell"]}"{attributes} t="s"><v>{position}</v></c>', sheet, count=1
            )
    strings = _apply(strings, edits)
    if added:
        if strings.count("</sst>") != 1:
            raise RecipeError("The workbook's text table cannot take a new entry.")
        strings = strings.replace("</sst>", "".join(added) + "</sst>")
        strings = _COUNT.sub(lambda m: f' count="{int(m.group(1)) + len(added)}"', strings, count=1)
        strings = _UNIQUE.sub(
            lambda m: f' uniqueCount="{int(m.group(1)) + len(added)}"', strings, count=1
        )
    parts[SHARED_STRINGS_PART] = strings.encode("utf-8")
    for name, sheet in sheets.items():
        parts[name] = sheet.encode("utf-8")


_WORD_OPS = ("set_text", "insert_cell_text", "delete_rows", "start_page")
_EXCEL_OPS = ("set_string", "set_cell")


def _write(destination, entries, parts):
    """Write beside the destination, then move into place, so a failed
    write leaves neither half a file nor a damaged older one."""
    folder = os.path.dirname(os.path.abspath(destination))
    handle, temporary = tempfile.mkstemp(dir=folder, suffix=".part")
    os.close(handle)
    try:
        write_package(temporary, entries, parts)
        os.replace(temporary, destination)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def prepare(source, recipe, destination, before_writing=None):
    """Apply `recipe` (a dict) to the file at `source` and write `destination`.
    `before_writing`, if given, is called with the finished parts; when it
    raises, nothing is written."""
    _check(recipe)
    if os.path.exists(destination) and os.path.samefile(source, destination):
        # The source is not in git: replacing it could not be undone.
        raise RecipeError("The output would replace the source file. Give a different output name.")
    if sha256_of(source) != recipe.get("source_sha256"):
        raise RecipeError("This recipe was written for a different file.")
    entries, parts = read_package(source)
    if REQUIRED_PART[kind_of(destination)] not in parts:
        raise RecipeError(
            "The output name does not match the file: a Word file is written as .docx "
            "and an Excel file as .xlsx."
        )
    problems = blockers(parts)
    if problems:
        raise RecipeError("This file cannot be used as a template. " + " ".join(problems))
    _scrub(parts)
    operations = recipe["operations"]

    by_part = {}
    for operation in operations:
        if operation["op"] in _WORD_OPS or operation["op"] == "set_drawing_text":
            if operation["part"] not in parts:
                raise RecipeError(f"The file has no part {shown(operation['part'])}.")
            by_part.setdefault(operation["part"], []).append(operation)
    for name, part_operations in by_part.items():
        if len({operation["op"] == "set_drawing_text" for operation in part_operations}) > 1:
            raise RecipeError("One part cannot have both drawing text and Word operations.")
        xml = parts[name].decode("utf-8")
        if part_operations[0]["op"] == "set_drawing_text":
            edits = [_text_edit(DRAWING_TEXT, "a:t", xml, op) for op in part_operations]
        else:
            edits = _word_edits(xml, part_operations)
        parts[name] = _apply(xml, edits).encode("utf-8")
    if any(operation["op"] in _EXCEL_OPS for operation in operations):
        _prepare_excel(parts, [op for op in operations if op["op"] in _EXCEL_OPS])
    if before_writing is not None:
        before_writing(parts)
    _write(destination, entries, parts)
