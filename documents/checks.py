"""Checks on a document. Each check is one function with its own tests.

A blocking result stops generation until it is fixed. A warning is shown
and staff can proceed. Checks run every time a document is shown, saved
or generated, always against the record as it is now."""

from dataclasses import dataclass

from django.utils import timezone

from . import context, paths
from .fieldlist import is_group, is_typed, missing_required, parse_values
from .models import DocumentType

BLOCKING = "blocking"
WARNING = "warning"
GAP_MONTHS = 6
PASSPORT_DAYS = 365


@dataclass(frozen=True)
class Result:
    level: str
    code: str
    message: str
    field: str = ""


CHECKS = []


def check(function):
    """Register a check: a function (document, scalars, groups) -> results."""
    CHECKS.append(function)
    return function


def _stored_values_fit(document):
    """Whether the stored values are what the entry screen would store.

    Each stored key must be a typed field of the field list, and its value
    must come back from `parse_values` without an error and unchanged. A
    typed field with no stored key has not been typed yet, which is not a
    fault: the required check reports it where it matters."""
    stored = document.values
    if not isinstance(stored, dict):
        return False
    present = [
        field
        for field in document.variant.field_list
        if not is_typed(field) or field["name"] in stored
    ]
    clean, errors = parse_values(present, stored)
    return not errors and clean == stored


def run(document):
    # Before anything reads the stored values: the values builder trusts
    # them, and a value that does not fit would raise there or be printed
    # as something else. Nothing more can be said about such a document.
    if not _stored_values_fit(document):
        return [
            Result(
                BLOCKING,
                "stored_values",
                "The values stored for this document do not fit its field list. "
                "They have to be entered again or corrected by an administrator.",
            )
        ]
    scalars, groups = context.build(document)
    results = []
    for function in CHECKS:
        results += function(document, scalars, groups)
    return results


def blocking(results):
    return [result for result in results if result.level == BLOCKING]


def _is_school_form(document):
    return document.document_type.kind == DocumentType.Kind.SCHOOL_FORM


@check
def required_empty(document, scalars, groups):
    return [
        Result(BLOCKING, "required_empty", f"A required value is missing: {key}", key)
        for key in missing_required(document.variant.field_list, scalars, groups)
    ]


@check
def one_sponsor(document, scalars, groups):
    sponsors = sum(1 for person in document.student.people.all() if person.is_sponsor)
    if sponsors == 1:
        return []
    return [
        Result(BLOCKING, "one_sponsor", f"The case must have exactly one sponsor; it has {sponsors}.")
    ]


@check
def passport_expiry(document, scalars, groups):
    expiry = document.student.passport_expiry_date
    if not _is_school_form(document) or expiry is None:
        return []
    if (expiry - timezone.localdate()).days > PASSPORT_DAYS:
        return []
    return [Result(WARNING, "passport_expiry", "The passport expires within a year.")]


@check
def education_gap(document, scalars, groups):
    if not _is_school_form(document):
        return []
    entries = [e for e in paths.read_list("education", document) if e["start_date"]]
    results = []
    for number, (before, after) in enumerate(zip(entries, entries[1:]), start=1):
        if before["end_date"] is None:
            continue
        months = (after["start_date"].year - before["end_date"].year) * 12 + (
            after["start_date"].month - before["end_date"].month
        )
        if months > GAP_MONTHS:
            results.append(
                Result(
                    WARNING,
                    "education_gap",
                    f"There are {months} months between education entries {number} and {number + 1}.",
                )
            )
    return results


@check
def too_many_rows(document, scalars, groups):
    """A form has room for `max` rows. Nothing is cut off to make them fit."""
    return [
        Result(
            BLOCKING,
            "too_many_rows",
            f"There are more rows than the form holds: {field['name']} (at most {field['max']}).",
            field["name"],
        )
        for field in document.variant.field_list
        if is_group(field) and len(groups.get(field["name"], [])) > field["max"]
    ]


@check
def no_application(document, scalars, groups):
    """A school form is made for one application. Without it there is no
    school to compare the form with, so `wrong_school` would say nothing."""
    if not _is_school_form(document) or document.application_id is not None:
        return []
    return [
        Result(
            BLOCKING,
            "no_application",
            "This school form has no application. "
            "It has to be made again from the application it is for.",
        )
    ]


@check
def wrong_school(document, scalars, groups):
    """A school form is built for one school: the one it is applying to."""
    if document.application_id is None:
        return []
    if document.variant.school_id == document.application.school_id:
        return []
    return [
        Result(
            BLOCKING, "wrong_school", "This form belongs to a different school than its application."
        )
    ]
