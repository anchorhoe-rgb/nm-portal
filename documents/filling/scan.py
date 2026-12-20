"""Find every placeholder in an Office package, and the ones that are broken."""

import re
from dataclasses import dataclass, field

from documents.formatters import FORMATTERS

from .placeholders import (
    DRAWING_PARAGRAPH,
    DRAWING_TEXT,
    PHONETIC,
    SHARED_STRING,
    SHEET_TEXT,
    WORD_PARAGRAPH,
    WORD_ROW,
    WORD_TEXT,
    Placeholder,
    broken,
    find,
)

_WORD_PART = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")
_DRAWING_PART = re.compile(r"^xl/drawings/drawing\d+\.xml$")
# Any name: a sheet is found through the workbook, not by what it is called.
_SHEET_PART = re.compile(r"^xl/worksheets/[^/]+\.xml$")
SHARED_STRINGS_PART = "xl/sharedStrings.xml"
REQUIRED_PART = {"word": "word/document.xml", "excel": SHARED_STRINGS_PART}
_STRING_OPENING = re.compile(r"<si[\s>/]")
_FORMULA = re.compile(r"<f[\s>/]")
# A formula keeps the result it was saved with, so a total would be printed
# from the template's numbers, not from the ones filled in.
FORMULAS_PROBLEM = "The workbook has formulas; the portal does not recalculate them."


def word_parts(parts):
    return [name for name in parts if _WORD_PART.match(name)]


def drawing_parts(parts):
    return [name for name in parts if _DRAWING_PART.match(name)]


def sheet_parts(parts):
    return [name for name in parts if _SHEET_PART.match(name)]


@dataclass(frozen=True)
class Found:
    placeholder: Placeholder
    part: str
    row: int | None  # which Word table row it is in, counted through the part


@dataclass
class Scan:
    found: list = field(default_factory=list)
    broken: list = field(default_factory=list)
    nested_tables: bool = False


def _in_part(name, problems):
    """Say which part of the file each problem is in."""
    return [f"{name}: {problem}" for problem in problems]


def _scan_word(name, xml, result):
    rows = [(m.start(), m.end()) for m in WORD_ROW.finditer(xml)]
    if any("<w:tbl>" in xml[start:end] for start, end in rows):
        result.nested_tables = True
    for node in WORD_TEXT.finditer(xml):
        row = next((n for n, (start, end) in enumerate(rows) if start <= node.start() < end), None)
        result.found += [Found(p, name, row) for p in find(node.group(2))]
    result.broken += _in_part(name, broken(xml, WORD_PARAGRAPH, WORD_TEXT))


def scan(kind, parts):
    """`parts` maps part names to bytes, as read_package returns them."""
    result = Scan()
    if kind == "word":
        for name in word_parts(parts):
            _scan_word(name, parts[name].decode("utf-8"), result)
        return result
    if SHARED_STRINGS_PART in parts:
        xml = PHONETIC.sub("", parts[SHARED_STRINGS_PART].decode("utf-8"))
        for node in SHEET_TEXT.finditer(xml):
            result.found += [Found(p, SHARED_STRINGS_PART, None) for p in find(node.group(2))]
        result.broken += _in_part(SHARED_STRINGS_PART, broken(xml, SHARED_STRING, SHEET_TEXT))
        if len(SHARED_STRING.findall(xml)) != len(_STRING_OPENING.findall(xml)):
            # A cell points at its text by position. A string that is not
            # counted would send every later number to the wrong cell.
            result.broken.append("The workbook's text table has an entry the portal cannot read.")
    for name in drawing_parts(parts):
        xml = parts[name].decode("utf-8")
        for node in DRAWING_TEXT.finditer(xml):
            result.found += [Found(p, name, None) for p in find(node.group(2))]
        result.broken += _in_part(name, broken(xml, DRAWING_PARAGRAPH, DRAWING_TEXT))
    return result


def structure_problems(kind, parts, scanned):
    """What the fillers cannot fill correctly, as a list of messages.

    The Word filler copies whole table rows and the Excel filler copies
    nothing, so a placeholder outside what they handle would be left in the
    output, printed as nothing, or would break the file."""
    if REQUIRED_PART[kind] not in parts:
        return [f"The file does not match its name: it is not a {kind} file."]
    problems, row_groups = [], {}
    for found in scanned.found:
        placeholder = found.placeholder
        if placeholder.group is None or placeholder.index is not None:
            continue
        if kind == "excel":
            problems.append(f"{placeholder.raw}: repeating rows are not supported in Excel; number the row.")
        elif found.row is None:
            problems.append(f"{placeholder.raw} must be inside a table row.")
        else:
            row_groups.setdefault((found.part, found.row), set()).add(placeholder.group)
    if any(len(groups) > 1 for groups in row_groups.values()):
        problems.append("A table row mixes placeholders of two repeating groups.")
    if row_groups and scanned.nested_tables:
        problems.append("Repeating rows are not supported in a file with nested tables.")
    return list(dict.fromkeys(problems))


def formatter_problems(scanned, values):
    """Formatters the fillers could not apply: an unknown one, or one for
    another type of field."""
    problems = []
    for found in scanned.found:
        placeholder = found.placeholder
        type_, formatter = values.type_of(placeholder), placeholder.formatter
        if type_ is None or formatter is None:
            continue
        if formatter not in FORMATTERS:
            problems.append(f"{placeholder.raw} uses an unknown formatter.")
        elif FORMATTERS[formatter].for_type != type_:
            problems.append(f"{placeholder.raw}: |{formatter} is for {FORMATTERS[formatter].for_type} fields.")
    return list(dict.fromkeys(problems))


def has_formulas(parts):
    """Whether any sheet of a workbook holds a formula."""
    return any(_FORMULA.search(parts[name].decode("utf-8")) for name in sheet_parts(parts))
