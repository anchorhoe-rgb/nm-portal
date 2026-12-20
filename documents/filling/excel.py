"""Fill the parts of an Excel file: shared strings, sheets and drawings."""

import re
from decimal import Decimal
from xml.sax.saxutils import escape

from .placeholders import DRAWING_TEXT, PHONETIC, SHARED_STRING, SHEET_TEXT, find, substitute

_CELL = re.compile(r"<c ([^>/]*)>(.*?)</c>", re.S)
_STRING_REF = re.compile(r"<v>(\d+)</v>")
_STRING_TYPE = re.compile(r'\s*\bt="s"')
_NUMBER_TYPES = ("integer", "decimal")


def _is_number(value):
    """Whether a value may be written into a number cell as it stands.

    A number cell's text is not escaped, so only a real whole number or a
    finite decimal goes there. Anything else that ended up in a number field
    (text, True, a float, NaN) is written as text, escaped, in a text cell."""
    if isinstance(value, Decimal):
        return value.is_finite()
    return type(value) is int  # not bool, which Python also counts as an int


def _escaped(values):
    def value_for(placeholder):
        text = values.text(placeholder)
        return None if text is None else escape(text)

    return value_for


def number_placeholder(item, values):
    """The placeholder a number cell is made from, or None. `item` is one
    shared string: it qualifies when it is exactly one placeholder of a
    number field, with no formatter."""
    text = "".join(node.group(2) for node in SHEET_TEXT.finditer(PHONETIC.sub("", item)))
    placeholders = find(text)
    if len(placeholders) != 1:
        return None
    only = placeholders[0]
    if text.strip() == only.raw and only.formatter is None and values.type_of(only) in _NUMBER_TYPES:
        return only
    return None


def fill_shared_strings(xml, values):
    """Return (xml, numbers). Placeholders in each string are replaced.

    A string that is exactly one placeholder of a number field is emptied
    instead, and its position and number are returned in `numbers`, so the
    sheet can hold a real number there. A changed string loses its phonetic
    guide, which described the old text."""
    numbers, position = {}, -1

    def fill(match):
        nonlocal position
        position += 1
        item = PHONETIC.sub("", match.group(0))
        text = "".join(node.group(2) for node in SHEET_TEXT.finditer(item))
        placeholders = find(text)
        if not placeholders:
            return match.group(0)
        only = number_placeholder(item, values)
        if only is not None and _is_number(values.get(only)):
            numbers[position] = values.text(only)
            return "<si><t></t></si>"
        return SHEET_TEXT.sub(
            lambda node: node.group(1) + substitute(node.group(2), _escaped(values)) + node.group(3),
            item,
        )

    return SHARED_STRING.sub(fill, xml), numbers


def fill_sheet(xml, numbers):
    """Turn each cell that points at a string in `numbers` into a number cell."""

    def fill(match):
        attributes, body = match.groups()
        reference = _STRING_REF.search(body)
        if not _STRING_TYPE.search(attributes) or reference is None:
            return match.group(0)
        number = numbers.get(int(reference.group(1)))
        if number is None:
            return match.group(0)
        return f"<c {_STRING_TYPE.sub('', attributes)}><v>{number}</v></c>"

    return _CELL.sub(fill, xml)


def fill_drawing(xml, values):
    return DRAWING_TEXT.sub(
        lambda node: node.group(1) + substitute(node.group(2), _escaped(values)) + node.group(3), xml
    )
