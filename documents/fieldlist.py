"""Field lists: what a variant's values are, and whether saved values fit.

A field list is a JSON list. A plain field looks like

    {"name": "issue_date", "label": "Date of issue", "type": "date",
     "required": true, "source": {"kind": "typed"}}

and its source is either {"kind": "record", "path": "applicant.name_en"}
(read from the case record when the file is generated) or {"kind": "typed"}
(typed from the scan), optionally with "compare": "<record path>".

A repeating group looks like

    {"name": "years", "label": "Tax years", "repeat": true, "min": 3, "max": 3,
     "fields": [{"name": "income", "label": "Income", "type": "integer",
                 "required": true}]}

A group with "source": {"kind": "record", "path": "family"} is read from the
record; without a source its rows are typed.
"""

import datetime
import re
from decimal import Decimal

from . import paths

TYPES = ("text", "date", "integer", "decimal")
CONVERSIONS = ("name", "national_id")
# Filled in by the portal itself, so a field list may not reuse the names.
SYSTEM_FIELDS = {"translator_name": "text", "translator_name_kana": "text"}

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
# A date as typed.
_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
# A whole number as typed: digits, with commas only between groups of three.
_WHOLE = r"-?(\d+|\d{1,3}(,\d{3})+)"
# A decimal as typed: a whole number with an optional point, or ".5".
_DECIMAL = _WHOLE + r"(\.\d*)?|-?\.\d+"
_FIELD_KEYS = {"name", "label", "type", "required", "source", "convert"}
_GROUP_KEYS = {"name", "label", "repeat", "min", "max", "source", "fields"}


def is_group(field):
    return bool(field.get("repeat"))


def is_typed(field):
    """True when staff type this field or group, false when the record fills it."""
    return field.get("source", {"kind": "typed"}).get("kind") == "typed"


def _common_errors(field, where, allowed_keys):
    errors = []
    extra = sorted(set(field) - allowed_keys)
    if extra:
        errors.append(f"{where}: unknown keys {', '.join(extra)}.")
    if not isinstance(field.get("label"), str) or not field["label"].strip():
        errors.append(f"{where}: needs a label.")
    return errors


def _field_errors(field, where, group_source=None, in_group=False):
    errors = _common_errors(field, where, _FIELD_KEYS)
    type_ = field.get("type")
    if type_ not in TYPES:
        errors.append(f"{where}: type must be one of {', '.join(TYPES)}.")
    if not isinstance(field.get("required"), bool):
        errors.append(f"{where}: required must be true or false.")
    convert = field.get("convert")
    if convert is not None and (convert not in CONVERSIONS or type_ != "text"):
        errors.append(f"{where}: convert must be one of {', '.join(CONVERSIONS)}, on a text field.")

    if in_group:
        if "source" in field:
            errors.append(f"{where}: a field inside a group takes its source from the group.")
        if group_source is not None:
            item_fields = paths.LISTS[group_source].item_fields
            if field["name"] not in item_fields:
                errors.append(f"{where}: the record list '{group_source}' has no such field.")
            elif item_fields[field["name"]] != type_:
                errors.append(f"{where}: type must be {item_fields[field['name']]}.")
            if convert is not None:
                errors.append(f"{where}: convert applies to typed fields only.")
        return errors

    source = field.get("source")
    if not isinstance(source, dict) or source.get("kind") not in ("record", "typed"):
        errors.append(f"{where}: source must have kind 'record' or 'typed'.")
        return errors
    if source["kind"] == "record":
        path = source.get("path")
        if set(source) != {"kind", "path"} or not paths.is_scalar(path):
            errors.append(f"{where}: unknown record path.")
        elif paths.SCALARS[path].type != type_:
            errors.append(f"{where}: type must be {paths.SCALARS[path].type}.")
        if convert is not None:
            errors.append(f"{where}: convert applies to typed fields only.")
    else:
        if set(source) - {"kind", "compare"}:
            errors.append(f"{where}: a typed source takes only 'compare'.")
        compare = source.get("compare")
        if compare is not None:
            if not paths.is_scalar(compare):
                errors.append(f"{where}: unknown record path to compare with.")
            elif paths.SCALARS[compare].type != type_:
                errors.append(f"{where}: type must be {paths.SCALARS[compare].type}.")
    return errors


def _group_errors(group, where):
    errors = _common_errors(group, where, _GROUP_KEYS)
    low, high = group.get("min"), group.get("max")
    if not (type(low) is int and type(high) is int and 0 <= low <= high and high >= 1):
        errors.append(f"{where}: min and max must be whole numbers with 0 <= min <= max.")
    group_source = None
    if "source" in group:
        source = group["source"]
        if (
            not isinstance(source, dict)
            or set(source) != {"kind", "path"}
            or source["kind"] != "record"
            or not paths.is_list(source["path"])
        ):
            errors.append(f"{where}: a group's source must be a record list.")
            return errors
        group_source = source["path"]
    fields = group.get("fields")
    if not isinstance(fields, list) or not fields:
        errors.append(f"{where}: needs at least one field.")
        return errors
    seen = set()
    for inner in fields:
        name = inner.get("name") if isinstance(inner, dict) else None
        if not isinstance(name, str) or not _NAME.match(name) or inner.get("repeat"):
            errors.append(f"{where}: every field in a group needs a plain name.")
            continue
        if name in seen:
            errors.append(f"{where}: field '{name}' appears twice.")
        seen.add(name)
        errors += _field_errors(inner, f"{where}, field '{name}'", group_source, in_group=True)
    return errors


def validate_field_list(field_list, core_fields=()):
    """Return a list of problems with a field list. Empty means it is valid."""
    if not isinstance(field_list, list):
        return ["The field list must be a list."]
    errors, seen = [], set()
    for position, field in enumerate(field_list, start=1):
        name = field.get("name") if isinstance(field, dict) else None
        if not isinstance(name, str) or not _NAME.match(name):
            errors.append(
                f"Field {position}: name must be lower-case letters, digits and underscores."
            )
            continue
        where = f"Field '{name}'"
        if name in seen:
            errors.append(f"{where}: appears twice.")
        seen.add(name)
        if name in SYSTEM_FIELDS:
            errors.append(f"{where}: this name is reserved.")
        errors += _group_errors(field, where) if is_group(field) else _field_errors(field, where)
    if not isinstance(core_fields, (list, tuple)):
        errors.append("The core fields must be a list of field names.")
        core_fields = ()
    for core in core_fields:
        if not isinstance(core, str) or core not in seen:
            errors.append(f"Core field '{core}' is missing.")
    return errors


def parse_value(type_, value):
    """Turn one typed value into what is stored as JSON.

    Text is stored as text, a date as "YYYY-MM-DD", a whole number as a
    number and a decimal as text, so no precision is lost. Nothing typed is
    stored as "" for text and null for the rest. Raises ValueError."""
    if isinstance(value, str):
        value = value.strip()
    if value is None or value == "":
        return "" if type_ == "text" else None
    if type_ == "text":
        if not isinstance(value, str):
            raise ValueError("Enter text.")
        return value
    if type_ == "date":
        # A datetime is also a date in Python, but it would be stored with its
        # time part and could not be read back, so it is refused.
        if isinstance(value, datetime.datetime):
            raise ValueError("Enter a date as YYYY-MM-DD.")
        if isinstance(value, datetime.date):
            return value.isoformat()
        # Only YYYY-MM-DD: fromisoformat alone also takes "20110820" and week dates.
        if not isinstance(value, str) or not re.fullmatch(_DATE, value):
            raise ValueError("Enter a date as YYYY-MM-DD.")
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError("Enter a date as YYYY-MM-DD.") from None
    if isinstance(value, (bool, float)):
        raise ValueError("Enter a number.")
    # Only plain digits count as a number. A comma is taken out only where it
    # groups thousands, so "12,5" is refused and never read as 125, and an
    # exponent such as "1e3" is refused and never read as 1000.
    text = str(value)
    if type_ == "integer":
        if not re.fullmatch(_WHOLE, text):
            raise ValueError("Enter a whole number.")
        return int(text.replace(",", ""))
    if not re.fullmatch(_DECIMAL, text):
        raise ValueError("Enter a number.")
    return format(Decimal(text.replace(",", "")), "f")


def to_native(type_, stored):
    """The Python value for a stored value: a date or Decimal where it applies."""
    if stored is None or stored == "":
        return stored
    if type_ == "date":
        return datetime.date.fromisoformat(stored)
    if type_ == "decimal":
        return Decimal(stored)
    return stored


def parse_values(field_list, raw):
    """Check typed values against a field list.

    Returns (clean, errors). `clean` is what to store; `errors` maps a field
    key such as "issue_date" or "years.2.income" to a message. An empty
    required field is not an error here: it is a blocking check, so a
    half-entered document can still be saved."""
    if not isinstance(raw, dict):
        return {}, {"": "Values must be an object."}
    clean, errors, typed_names = {}, {}, set()
    for field in field_list:
        name = field["name"]
        if not is_typed(field):
            continue
        typed_names.add(name)
        if not is_group(field):
            try:
                clean[name] = parse_value(field["type"], raw.get(name))
            except ValueError as error:
                errors[name] = str(error)
            continue
        rows = raw.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            errors[name] = "Must be a list of rows."
            continue
        if not field["min"] <= len(rows) <= field["max"]:
            errors[name] = f"Needs between {field['min']} and {field['max']} rows."
        inner_names = {inner["name"] for inner in field["fields"]}
        clean[name] = []
        for number, row in enumerate(rows, start=1):
            clean_row = {}
            for extra in sorted(set(row) - inner_names):
                errors[f"{name}.{number}.{extra}"] = "This is not a field of this group."
            for inner in field["fields"]:
                try:
                    clean_row[inner["name"]] = parse_value(inner["type"], row.get(inner["name"]))
                except ValueError as error:
                    errors[f"{name}.{number}.{inner['name']}"] = str(error)
            clean[name].append(clean_row)
    for key in raw:
        if key not in typed_names:
            errors[key] = "This is not a typed field of this document."
    return clean, errors


def missing_required(field_list, scalars, groups):
    """Keys of required fields that have no value, for example
    ["issue_date", "years.2.income"]. `scalars` and `groups` are the values
    about to be printed."""
    missing = []
    for field in field_list:
        name = field["name"]
        if not is_group(field):
            if field["required"] and scalars.get(name) in (None, ""):
                missing.append(name)
            continue
        rows = groups.get(name, [])
        if len(rows) < field["min"]:
            missing.append(name)
        for number, row in enumerate(rows, start=1):
            for inner in field["fields"]:
                if inner["required"] and row.get(inner["name"]) in (None, ""):
                    missing.append(f"{name}.{number}.{inner['name']}")
    return missing
