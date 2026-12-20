"""Fill the text of a Word part (word/document.xml, headers, footers)."""

from xml.sax.saxutils import escape

from .placeholders import WORD_ROW, WORD_TEXT, find, substitute


def row_group(row_xml):
    """The repeating groups named by {{group.field}} placeholders in a table row."""
    groups = set()
    for node in WORD_TEXT.finditer(row_xml):
        groups |= {p.group for p in find(node.group(2)) if p.group and p.index is None}
    return groups


def _replace(xml, values, group=None, row=None):
    """Replace placeholders inside text nodes. {{group.field}} is filled
    only for `group`, from `row`."""

    def value_for(placeholder):
        if placeholder.group and placeholder.index is None:
            if placeholder.group != group:
                return None
            text = values.text(placeholder, row)
        else:
            text = values.text(placeholder)
        return None if text is None else escape(text)

    return WORD_TEXT.sub(
        lambda node: node.group(1) + substitute(node.group(2), value_for) + node.group(3), xml
    )


def _expand_rows(xml, values):
    """Copy each block of repeating rows once per row of its group, and
    fill the part as it goes: each copy from its row, the rest as it stands.

    A block is the table rows, one straight after another, that hold
    placeholders of the same group. With no rows to print it is removed."""
    out, position = [], 0
    block, block_group = [], None

    def flush():
        nonlocal block, block_group
        if block:
            text = "".join(block)
            for row in values.groups.get(block_group, []):
                out.append(_replace(text, values, block_group, row))
        block, block_group = [], None

    for match in WORD_ROW.finditer(xml):
        groups = row_group(match.group(0))
        group = next(iter(groups)) if len(groups) == 1 else None
        between = xml[position : match.start()]
        if between or group != block_group:
            flush()
        out.append(_replace(between, values))
        if group is None:
            out.append(_replace(match.group(0), values))
        else:
            block.append(match.group(0))
            block_group = group
        position = match.end()
    flush()
    out.append(_replace(xml[position:], values))
    return "".join(out)


def fill_word_part(xml, values):
    """Fill every placeholder in the part, each piece of it exactly once.

    Nothing that has been written is read again, so a value that itself
    looks like a placeholder is printed as typed and never filled."""
    return _expand_rows(xml, values)
