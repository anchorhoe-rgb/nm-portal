"""Placeholders: {{name}}, {{name|formatter}}, {{group.field}} inside a
repeating table row, and {{group.2.field}} for row 2 of a fixed-size group.

Placeholders are looked for only inside text nodes, never in tags or
attributes: <w:t> in Word, <t> in Excel shared strings, <a:t> in drawings."""

import re
from collections import Counter
from dataclasses import dataclass

PATTERN = re.compile(
    r"\{\{\s*([a-z][a-z0-9_]*)(?:\.([a-z0-9_]+))?(?:\.([a-z0-9_]+))?\s*"
    r"(?:\|\s*([a-z0-9_]+)\s*)?\}\}"
)

WORD_TEXT = re.compile(r"(<w:t(?: [^>]*)?>)([^<]*)(</w:t>)")
WORD_PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.S)
WORD_ROW = re.compile(r"<w:tr[ >].*?</w:tr>", re.S)
SHEET_TEXT = re.compile(r"(<t(?: [^>]*)?>)([^<]*)(</t>)")
SHARED_STRING = re.compile(r"<si>.*?</si>|<si/>", re.S)
PHONETIC = re.compile(r"<rPh\b.*?</rPh>|<phoneticPr\b[^>]*/>", re.S)
DRAWING_TEXT = re.compile(r"(<a:t(?: [^>]*)?>)([^<]*)(</a:t>)")
DRAWING_PARAGRAPH = re.compile(r"<a:p>.*?</a:p>", re.S)


@dataclass(frozen=True)
class Placeholder:
    raw: str  # as written, for example "{{years.2.income}}"
    group: str | None
    index: int | None  # row number from 1, for {{group.2.field}}
    name: str
    formatter: str | None

    @property
    def key(self):
        """The field it names, without spacing or formatter: "years.2.income"."""
        parts = [self.group, self.index, self.name]
        return ".".join(str(part) for part in parts if part is not None)


def _parse(match):
    first, second, third, formatter = match.groups()
    if third is not None:
        # Rows count from 1. Row 0 names nothing, and read as a list index
        # it would quietly give the last row.
        if not second.isdigit() or int(second) < 1:
            return None
        return Placeholder(match.group(0), first, int(second), third, formatter)
    if second is not None:
        return Placeholder(match.group(0), first, None, second, formatter)
    return Placeholder(match.group(0), None, None, first, formatter)


def find(text):
    """Every well-formed placeholder in a piece of text, in order."""
    found = (_parse(match) for match in PATTERN.finditer(text))
    return [placeholder for placeholder in found if placeholder is not None]


def substitute(text, replace):
    """Replace each placeholder in `text` with replace(placeholder). When
    replace returns None the placeholder is left as it is."""

    def swap(match):
        placeholder = _parse(match)
        if placeholder is None:
            return match.group(0)
        new = replace(placeholder)
        return match.group(0) if new is None else new

    return PATTERN.sub(swap, text)


def broken(xml, paragraph, text):
    """Placeholders that cannot be filled because they are not typed as one
    piece: split across text runs, or with a brace missing. Returns
    messages. `paragraph` and `text` are the patterns for this kind of part.

    A message names a placeholder or a position, never the text around it:
    in a real template that text can be a person's details."""
    problems = []
    for number, block in enumerate(paragraph.finditer(xml), start=1):
        pieces = [node.group(2) for node in text.finditer(block.group(0))]
        joined = "".join(pieces)
        whole = Counter(p.raw for p in find(joined))
        inside = Counter(p.raw for piece in pieces for p in find(piece))
        for raw in whole - inside:
            problems.append(f"{raw} is split across text runs; type it again in one go.")
        # Take out only what can be filled. "{{a.b.c}}" has the shape of a
        # placeholder but names nothing, so it stays in and is reported.
        rest = PATTERN.sub(lambda match: "" if _parse(match) else match.group(0), joined)
        if "{{" in rest or "}}" in rest:
            problems.append(f"A placeholder is not written correctly in text block {number} of this part.")
    return problems
