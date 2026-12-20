"""Named record paths: the only way a field list reaches the case record.

A field list never walks model attributes freely. It names a path from this
registry, and each path says which record columns it reads. That list of
columns is what marks a document out of date when the record changes.

Change tokens look like "person.name_en" (a column changed), "person.added"
and "person.deleted". The first part is the kind used in the case record's
URLs: person, history, business, student.
"""

from dataclasses import dataclass
from typing import Callable

from cases.models import HistoryEntry, Person

# Fixed wording printed on forms. Plan 3 moves these to the glossary.
SEX_LABELS = {"male": "男 (Male)", "female": "女 (Female)"}
MARITAL_LABELS = {"single": "未婚 (Unmarried)", "married": "既婚 (Married)"}
_RELATIONSHIPS = {"self": "SELF", "father": "FATHER", "mother": "MOTHER", "other": "OTHER"}
_SIBLINGS = {"male": "BROTHER", "female": "SISTER"}


def _relationship(person):
    if person.role == Person.Role.SIBLING:
        return _SIBLINGS.get(person.gender, "SIBLING")
    return _RELATIONSHIPS[person.role]


def _end_text(entry):
    """The 'date left' cell of a history row, as the school forms print it."""
    if entry.ongoing:
        return "UNTIL NOW"
    if entry.end_date is None:
        return ""
    return f"{entry.end_date.year} / Y {entry.end_date.month:02d}/M"


def _column(name):
    return lambda obj: getattr(obj, name)


# field -> (type, columns it reads, how to read it)
_PERSON = {
    "name_en": ("text", ("name_en",), _column("name_en")),
    "national_id": ("text", ("national_id",), _column("national_id")),
    "birth_date": ("date", ("birth_date",), _column("birth_date")),
    "address": ("text", ("address",), _column("address")),
    "occupation": ("text", ("occupation",), _column("occupation")),
    "father_name": ("text", ("father_name",), _column("father_name")),
    "phone": ("text", ("phone",), _column("phone")),
    "sex_label": ("text", ("gender",), lambda p: SEX_LABELS.get(p.gender, "")),
    "marital_label": (
        "text",
        ("marital_status",),
        lambda p: MARITAL_LABELS.get(p.marital_status, ""),
    ),
}
_FAMILY = dict(_PERSON, relationship=("text", ("role", "gender"), _relationship))
_STUDENT = {
    "passport_number": ("text", ("passport_number",), _column("passport_number")),
    "passport_issue_date": ("date", ("passport_issue_date",), _column("passport_issue_date")),
    "passport_expiry_date": ("date", ("passport_expiry_date",), _column("passport_expiry_date")),
    "passport_authority": ("text", ("passport_authority",), _column("passport_authority")),
    "place_of_birth": ("text", ("place_of_birth",), _column("place_of_birth")),
}
_BUSINESS = {
    "name": ("text", ("name",), _column("name")),
    "address": ("text", ("address",), _column("address")),
    "licence_number": ("text", ("licence_number",), _column("licence_number")),
}
_HISTORY = {
    "place_name": ("text", ("place_name",), _column("place_name")),
    "address": ("text", ("address",), _column("address")),
    "start_date": ("date", ("start_date",), _column("start_date")),
    "end_date": ("date", ("end_date",), _column("end_date")),
    "end_text": ("text", ("end_date", "ongoing"), _end_text),
    "note": ("text", ("note",), _column("note")),
}

# root -> (kind used in change tokens, fields, extra tokens that change who the root is)
_ROOTS = {
    "applicant": ("person", _PERSON, ()),
    # A person added with the sponsor box ticked becomes the sponsor.
    "sponsor": ("person", _PERSON, ("person.is_sponsor", "person.added", "person.deleted")),
    "subject_person": ("person", _PERSON, ("person.deleted",)),
    "student": ("student", _STUDENT, ()),
    "subject_business": ("business", _BUSINESS, ("business.deleted",)),
}
_HISTORY_LISTS = {
    "education": HistoryEntry.Kind.EDUCATION,
    "japanese_study": HistoryEntry.Kind.JAPANESE_STUDY,
    "employment": HistoryEntry.Kind.EMPLOYMENT,
    "japan_entries": HistoryEntry.Kind.JAPAN_ENTRY,
}


@dataclass(frozen=True)
class Scalar:
    type: str
    root: str
    read: Callable
    depends: frozenset


@dataclass(frozen=True)
class RecordList:
    item_fields: dict  # field name -> type
    readers: dict  # field name -> how to read it from one row
    depends: frozenset
    rows: Callable  # student -> the rows, in printing order


def _tokens(kind, fields):
    return {f"{kind}.{column}" for _, columns, _ in fields.values() for column in columns}


def _build_scalars():
    scalars = {}
    for root, (kind, fields, extra) in _ROOTS.items():
        for name, (type_, columns, read) in fields.items():
            depends = frozenset({f"{kind}.{c}" for c in columns} | set(extra))
            scalars[f"{root}.{name}"] = Scalar(type_, root, read, depends)
    return scalars


def _family_rows(student):
    return [p for p in student.people.all() if p.role != Person.Role.SELF]


def _history_rows(kind):
    return lambda student: [e for e in student.history.all() if e.kind == kind]


def _build_lists():
    lists = {
        "family": RecordList(
            item_fields={name: spec[0] for name, spec in _FAMILY.items()},
            readers={name: spec[2] for name, spec in _FAMILY.items()},
            depends=frozenset(
                _tokens("person", _FAMILY)
                | {"person.added", "person.deleted", "person.role", "person.sort_order"}
            ),
            rows=_family_rows,
        )
    }
    for name, kind in _HISTORY_LISTS.items():
        lists[name] = RecordList(
            item_fields={field: spec[0] for field, spec in _HISTORY.items()},
            readers={field: spec[2] for field, spec in _HISTORY.items()},
            depends=frozenset(
                _tokens("history", _HISTORY)
                | {"history.added", "history.deleted", "history.kind"}
            ),
            rows=_history_rows(kind),
        )
    return lists


SCALARS = _build_scalars()
LISTS = _build_lists()


def is_scalar(path):
    return isinstance(path, str) and path in SCALARS


def is_list(path):
    return isinstance(path, str) and path in LISTS


def depends(path):
    """The change tokens that make a document reading this path out of date."""
    entry = SCALARS.get(path) or LISTS.get(path)
    if entry is None:
        raise KeyError(path)
    return entry.depends


def _root(document, root):
    student = document.student
    if root == "applicant":
        return student.applicant
    if root == "sponsor":
        return student.sponsor
    if root == "student":
        return student
    return getattr(document, root)


def read_scalar(path, document):
    """The record's value for a scalar path, or None when there is none."""
    scalar = SCALARS[path]
    obj = _root(document, scalar.root)
    if obj is None:
        return None
    return scalar.read(obj)


def read_list(path, document):
    """The rows of a list path, each a dict of field name -> value."""
    record_list = LISTS[path]
    return [
        {name: read(row) for name, read in record_list.readers.items()}
        for row in record_list.rows(document.student)
    ]
