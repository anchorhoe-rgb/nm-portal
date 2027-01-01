"""Mark documents out of date when the case record changes under them."""

from audit.models import AuditLog
from audit.services import record

from . import paths
from .workflow import reopen


def reads(field_list):
    """Every change token that affects what this field list prints or compares."""
    tokens = set()
    for field in field_list:
        source = field.get("source", {})
        path = source.get("path") or source.get("compare")
        if path is not None:
            tokens |= paths.depends(path)
    return frozenset(tokens)


def record_changed(user, student, tokens):
    """Call after `user` changes the case record. `tokens` name what
    changed, for example {"person.birth_date"} or {"history.added"}. Every
    document of the student that prints or compares one of them goes back
    to entered and its generated files are flagged. A withdrawn approval is
    written to the audit log against the document, with the names of what
    changed and never a value. Returns the documents touched."""
    tokens = set(tokens)
    touched = []
    for document in student.documents.select_related("variant"):
        hit = reads(document.variant.field_list) & tokens
        if not hit:
            continue
        reopen_and_log(user, document, hit)
        touched.append(document)
    return touched


def reopen_and_log(user, document, changed):
    """Send `document` back for approval because of `changed`, the names
    of what changed under it. Its generated files are flagged, and an
    approval that was withdrawn is written to the audit log against the
    document, with those names and never a value. Returns True when an
    approval was withdrawn."""
    # The copy in hand may be older than the row: reopen decides under the
    # row's lock whether there was an approval to withdraw.
    withdrawn = reopen(document)
    if withdrawn:
        record(
            user,
            AuditLog.Action.UPDATE,
            target="document",
            detail=("approval withdrawn: " + ", ".join(sorted(changed)))[:200],
            student_id=document.student_id,
            document=document,
        )
    return withdrawn
