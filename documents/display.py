"""A document's values as text, for the review screen."""

import hashlib
import json

from . import context
from .fieldlist import is_group, is_typed
from .formatters import render


def describe(document):
    """Return (fields, tables). `fields` is a list of (label, text, origin)
    with origin "record" or "typed". `tables` is one dict per repeating
    group: label, origin, headers and rows of text."""
    scalars, groups = context.build(document)
    fields, tables = [], []
    for field in document.variant.field_list:
        origin = "typed" if is_typed(field) else "record"
        if not is_group(field):
            fields.append((field["label"], render(scalars[field["name"]]), origin))
            continue
        tables.append(
            {
                "label": field["label"],
                "origin": origin,
                "headers": [inner["label"] for inner in field["fields"]],
                "rows": [
                    [render(row[inner["name"]]) for inner in field["fields"]]
                    for row in groups[field["name"]]
                ],
            }
        )
    return fields, tables


def fingerprint(document):
    """A digest of everything the review screen shows of a document: which
    variant it is, that variant's field list and the values built from the
    record and from what was typed. The screen hands it to the Approve
    button, and an approval is taken only while it is still the same, so a
    translator never approves facts other than the ones they were shown.

    Only the digest leaves the server; it cannot be turned back into a value."""
    scalars, groups = context.build(document)
    seen = {
        "variant": document.variant_id,
        "field_list": document.variant.field_list,
        "scalars": scalars,
        "groups": groups,
    }
    canonical = json.dumps(seen, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
