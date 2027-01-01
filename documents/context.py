"""The values a document prints: read from the record, or typed and stored."""

from . import paths
from .fieldlist import is_group, is_typed, to_native


def build(document):
    """Return (scalars, groups) for a document, as Python values.

    A group with fewer rows than its `min` is padded with empty rows, so a
    form keeps its blank lines and a required value in them is noticed."""
    stored = document.values or {}
    scalars, groups = {}, {}
    for field in document.variant.field_list:
        name = field["name"]
        if not is_group(field):
            if is_typed(field):
                scalars[name] = to_native(field["type"], stored.get(name))
            else:
                scalars[name] = paths.read_scalar(field["source"]["path"], document)
            continue
        inner = field["fields"]
        if is_typed(field):
            rows = [
                {f["name"]: to_native(f["type"], row.get(f["name"])) for f in inner}
                for row in stored.get(name, [])
            ]
        else:
            rows = [
                {f["name"]: row[f["name"]] for f in inner}
                for row in paths.read_list(field["source"]["path"], document)
            ]
        while len(rows) < field["min"]:
            rows.append({f["name"]: None for f in inner})
        groups[name] = rows
    translator = document.approved_by
    scalars["translator_name"] = translator.printed_name if translator else ""
    scalars["translator_name_kana"] = translator.printed_name_kana if translator else ""
    return scalars, groups
