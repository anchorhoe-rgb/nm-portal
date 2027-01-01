"""Check a template against a variant's field list before it is accepted."""

from dataclasses import dataclass, field

from .excel import number_placeholder
from .inspect import blockers
from .package import NotOffice, kind_of, read_package
from .placeholders import SHARED_STRING
from .scan import (
    FORMULAS_PROBLEM,
    SHARED_STRINGS_PART,
    formatter_problems,
    has_formulas,
    scan,
    structure_problems,
)
from .values import Values


@dataclass
class TemplateReport:
    placeholders: list = field(default_factory=list)  # every field key found
    errors: list = field(default_factory=list)
    unused: list = field(default_factory=list)  # fields the template never prints

    @property
    def ok(self):
        return not self.errors


def _field_problems(scanned, values):
    """Placeholders that do not fit the field list: no such field, a row
    the group cannot have, or a date with no formatter to say how it is
    written."""
    problems = []
    for found in scanned.found:
        placeholder = found.placeholder
        raw = placeholder.raw
        type_ = values.type_of(placeholder)
        if type_ is None:
            problems.append(f"{raw} names a field that is not in the field list.")
            continue
        if placeholder.index is not None and placeholder.index > values.group_max[placeholder.group]:
            problems.append(f"{raw}: the group has no row {placeholder.index}.")
        if type_ == "date" and placeholder.formatter is None:
            problems.append(f"{raw} is a date and needs a formatter, for example |ymd_slash.")
    return problems


def numbered_row_problems(scanned):
    """Groups whose numbered placeholders would leave something out.

    {{group.2.field}} prints one field of row 2 and nothing else. So the
    rows must be numbered from 1 with none skipped, and every row must
    have a place for the same fields: a row or a field the template has no
    place for is left out of the document without a word. A group the
    template also prints in a repeating table row is not held to this: the
    table prints every row whole.

    Each message names a group, a row number and a field as the template
    writes them, never a value."""
    numbered, repeating = {}, set()
    for found in scanned.found:
        placeholder = found.placeholder
        if placeholder.group is None:
            continue
        if placeholder.index is None:
            repeating.add(placeholder.group)
        else:
            rows = numbered.setdefault(placeholder.group, {})
            rows.setdefault(placeholder.index, set()).add(placeholder.name)
    problems = []
    for group, rows in sorted(numbered.items()):
        if group in repeating:
            continue
        # Only the first row skipped: a row number can be as large as it is typed.
        skipped = next(number for number in range(1, len(rows) + 2) if number not in rows)
        if skipped <= len(rows):
            problems.append(f"The numbered rows of {group} have no row {skipped}.")
        every_field = set().union(*rows.values())
        for number in sorted(rows):
            for name in sorted(every_field - rows[number]):
                problems.append(
                    f"Row {number} of {group} has no placeholder for {name}, "
                    "which other rows of the group have."
                )
    return problems


def _formula_problems(kind, parts, values):
    """A workbook that takes a number into a number cell and also has a
    formula: the engine would refuse it every time a file is generated."""
    if kind != "excel" or SHARED_STRINGS_PART not in parts:
        return []
    xml = parts[SHARED_STRINGS_PART].decode("utf-8")
    numbers = any(number_placeholder(item.group(0), values) for item in SHARED_STRING.finditer(xml))
    # Like the engine, the sheets are read only when a number goes into one.
    return [FORMULAS_PROBLEM] if numbers and has_formulas(parts) else []


def validate_template(source, filename, field_list):
    """Return a TemplateReport for the template `source` (a path or binary
    file object, named `filename`).

    The rules about what the fillers can fill are the engine's own, so a
    template accepted here is not refused for its structure later. Content
    the engine never reads (tracked changes, comments, notes, inline strings,
    custom document properties, a preview picture) is refused here as
    prepare_template refuses it: Word or Excel may have saved the file again
    since it was prepared."""
    report = TemplateReport()
    try:
        kind = kind_of(filename)
        _, parts = read_package(source)
    except NotOffice as error:
        report.errors.append(str(error))
        return report

    values = Values(field_list, {}, {})
    try:
        scanned = scan(kind, parts)
        errors = (
            blockers(parts)
            + scanned.broken
            + structure_problems(kind, parts, scanned)
            + _field_problems(scanned, values)
            + numbered_row_problems(scanned)
            + formatter_problems(scanned, values)
            + _formula_problems(kind, parts, values)
        )
    except UnicodeDecodeError:
        # Office writes its parts as UTF-8. The message says nothing of the content.
        report.errors.append("A part of this file is not written the way Word and Excel write it.")
        return report
    report.errors = list(dict.fromkeys(errors))
    report.placeholders = sorted({found.placeholder.key for found in scanned.found})
    used = {f.placeholder.group or f.placeholder.name for f in scanned.found}
    report.unused = [f["name"] for f in field_list if f["name"] not in used]
    return report
