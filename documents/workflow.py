"""The rules for moving a document between uploaded, entered and approved."""

from django.db import transaction
from django.utils import timezone

from .models import Document


NOT_ENTERED = "Only an entered document can be approved."


class WorkflowError(Exception):
    pass


def lock(document):
    """Read the status and the approval again, and hold the row until the
    transaction ends. The copy in hand may be older than the row: someone
    else may have approved or reopened the document since it was loaded.
    Only these three fields are read, so a caller's unsaved values stay."""
    document.refresh_from_db(
        from_queryset=Document.objects.select_for_update(),
        fields=["status", "approved_by", "approved_at"],
    )


def reopen(document):
    """Values or record facts changed: the approval no longer stands and
    any generated file no longer matches. Returns True when an approval was
    withdrawn. That is read from the row under its lock, so it is right
    even when the copy in hand was loaded before the approval."""
    with transaction.atomic():
        lock(document)
        document.generated_files.filter(out_of_date=False).update(out_of_date=True)
        withdrawn = document.status == Document.Status.APPROVED
        if withdrawn:
            document.status = Document.Status.ENTERED
            document.approved_by = None
            document.approved_at = None
            document.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    return withdrawn


def approve(document, user):
    if not user.is_translator:
        raise WorkflowError("Only a translator can approve a document.")
    if not user.printed_name.strip():
        raise WorkflowError(
            "Your printed name is not set. An administrator adds it in the admin before you approve."
        )
    with transaction.atomic():
        lock(document)
        if document.status != Document.Status.ENTERED:
            raise WorkflowError(NOT_ENTERED)
        document.status = Document.Status.APPROVED
        document.approved_by = user
        document.approved_at = timezone.now()
        document.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])


def send_back(document, user):
    if not user.is_translator:
        raise WorkflowError("Only a translator can send a document back.")
    with transaction.atomic():
        lock(document)
        if document.status != Document.Status.APPROVED:
            raise WorkflowError("Only an approved document can be sent back.")
        reopen(document)
