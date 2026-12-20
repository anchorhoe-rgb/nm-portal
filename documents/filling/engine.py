"""Fill a Word or Excel template with a document's values."""

import re
from dataclasses import dataclass, field

from documents.fieldlist import missing_required
from documents.formatters import FORMATTERS

from .excel import fill_drawing, fill_shared_strings, fill_sheet
from .package import kind_of, read_package, write_package
from .scan import (
    SHARED_STRINGS_PART,
    drawing_parts,
    scan,
    sheet_parts,
    structure_problems,
    word_parts,
)
from .values import Values
from .word import fill_word_part


_FORMULA = re.compile(r"<f[\s>/]")


@dataclass
class FillReport:
    unknown: list = field(default_factory=list)  # placeholders naming no field
    broken: list = field(default_factory=list)  # what the filler cannot fill correctly
    missing: list = field(default_factory=list)  # required fields with no value

    @property
    def ok(self):
        return not (self.unknown or self.broken or self.missing)

    def messages(self):
        lines = [f"The template has a placeholder for an unknown field: {raw}" for raw in self.unknown]
        lines += self.broken
        lines += [f"A required value is missing: {key}" for key in self.missing]
        return lines


def _formatter_problems(scanned, values):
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


def fill(source, filename, destination, field_list, scalars, groups):
    """Fill the template `source` (a path or binary file object, named
    `filename`) and write the result to `destination`.

    Returns a FillReport. When the report is not ok, nothing is written.

    The template is checked here as well as when it is uploaded: a file
    that reaches this point unchecked, or whose field list has changed
    since, must be refused and never written wrongly."""
    kind = kind_of(filename)
    entries, parts = read_package(source)
    values = Values(field_list, scalars, groups)
    scanned = scan(kind, parts)
    report = FillReport(
        unknown=sorted({f.placeholder.raw for f in scanned.found if values.type_of(f.placeholder) is None}),
        broken=scanned.broken + structure_problems(kind, parts, scanned) + _formatter_problems(scanned, values),
        missing=missing_required(field_list, scalars, groups),
    )
    if not report.ok:
        return report

    def rewrite(name, fill_part):
        parts[name] = fill_part(parts[name].decode("utf-8")).encode("utf-8")

    if kind == "word":
        for name in word_parts(parts):
            rewrite(name, lambda xml: fill_word_part(xml, values))
    else:
        numbers = {}
        if SHARED_STRINGS_PART in parts:
            xml, numbers = fill_shared_strings(parts[SHARED_STRINGS_PART].decode("utf-8"), values)
            parts[SHARED_STRINGS_PART] = xml.encode("utf-8")
        if numbers:
            if any(_FORMULA.search(parts[name].decode("utf-8")) for name in sheet_parts(parts)):
                # A formula keeps the result it was saved with, so a total
                # would be printed from the template's numbers, not these.
                report.broken.append("The workbook has formulas; the portal does not recalculate them.")
                return report
            for name in sheet_parts(parts):
                rewrite(name, lambda xml: fill_sheet(xml, numbers))
        for name in drawing_parts(parts):
            rewrite(name, lambda xml: fill_drawing(xml, values))
    write_package(destination, entries, parts)
    return report
