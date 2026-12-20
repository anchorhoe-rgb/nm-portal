"""Produce the Office file, and the PDF when it can be made, for a document."""

import contextlib
import io
import tempfile
from pathlib import Path

from django.core.files import File
from django.db import transaction

from . import checks, context, pdf, workflow
from .fieldlist import validate_field_list
from .filling.engine import fill
from .filling.package import NotOffice, kind_of, read_package
from .filling.scan import scan
from .filling.validate import numbered_row_problems
from .models import Document, GeneratedFile

# Every message is fixed text for staff. None carries a value from the
# record, a path or a person's name.
NOT_APPROVED = "Only an approved document can be generated."
NO_APPROVER = (
    "This document has no approving translator. "
    "A translator has to send it back and approve it again."
)
NO_PRINTED_NAME = (
    "The translator who approved this document has no printed name. "
    "An administrator sets the name on the translator's account."
)
BAD_FIELD_LIST = "This form's field list is not valid. An administrator has to correct it."
NO_TEMPLATE = "This document has no template yet. An administrator uploads one."
UNREADABLE_TEMPLATE = (
    "This document's template file cannot be read. An administrator has to upload it again."
)
INCONSISTENT_ROWS = (
    "This template's numbered rows are not consistent. "
    "An administrator has to upload a corrected template."
)
CHANGED = (
    "The document changed while the file was being made, so no file was kept. "
    "It has to be approved again."
)
PDF_SKIPPED = "The PDF was skipped: LibreOffice is not installed on this machine."
PDF_FAILED = "The PDF could not be made. The Office file is ready."


class GenerationError(Exception):
    def __init__(self, messages):
        super().__init__("; ".join(messages))
        self.messages = messages


def _rows_filled(rows):
    """How many rows are printed: up to the last one that holds a value.
    Empty rows after it, such as a form's blank lines, print nothing."""
    filled = [
        number
        for number, row in enumerate(rows, start=1)
        if any(value not in (None, "") for value in row.values())
    ]
    return filled[-1] if filled else 0


def _scan(data, filename):
    """Every placeholder of the template whose bytes are `data`."""
    _, parts = read_package(io.BytesIO(data))
    return scan(kind_of(filename), parts)


def _groups_cut_short(scanned, groups):
    """Names of the groups with a row the template has no place for.

    {{group.2.field}} prints row 2 and nothing else, so a template numbered
    up to row 3 would leave a fourth row out without a word. A group the
    template prints in a repeating table row has room for every row."""
    numbered, repeating = {}, set()
    for found in scanned.found:
        placeholder = found.placeholder
        if placeholder.group is None:
            continue
        if placeholder.index is None:
            repeating.add(placeholder.group)
        else:
            numbered.setdefault(placeholder.group, set()).add(placeholder.index)
    return [
        name
        for name, rows in sorted(numbered.items())
        if name not in repeating
        and not rows.issuperset(range(1, _rows_filled(groups.get(name, [])) + 1))
    ]


def _read(template):
    """The bytes of the stored template file."""
    try:
        with template.file.open("rb") as source:
            return source.read()
    except FileNotFoundError:
        # The error names the place on disk, so it is not passed on.
        raise GenerationError([UNREADABLE_TEMPLATE]) from None


def _discard(generated):
    """Take the files of a GeneratedFile that is not kept out of storage
    again. A file that cannot be removed must not hide why it is not kept."""
    for stored in (generated.office_file, generated.pdf_file):
        if stored:
            with contextlib.suppress(Exception):
                stored.delete(save=False)


def generate(document, user, *, on_saved=None):
    """Fill the newest template of the document's variant and store the
    result. Returns the GeneratedFile; its `pdf_note` says why there is no
    PDF when there is none. Raises GenerationError with messages for staff.

    The file is kept only if the approval it was made under still stands
    when it is recorded; it then becomes the document's one current file.

    `on_saved`, when given, is called with the saved GeneratedFile in the
    transaction that saves it, for what must be recorded with the file. If
    it raises, nothing is kept and its exception is passed on as it is."""
    if document.status != Document.Status.APPROVED:
        raise GenerationError([NOT_APPROVED])
    approver = document.approved_by
    if approver is None:
        raise GenerationError([NO_APPROVER])
    if not approver.printed_name.strip():
        raise GenerationError([NO_PRINTED_NAME])
    approval = (document.status, approver.pk, document.approved_at)
    variant = document.variant
    # A field list saved without being checked would break the checks below.
    if validate_field_list(variant.field_list, variant.document_type.core_fields):
        raise GenerationError([BAD_FIELD_LIST])
    failures = checks.blocking(checks.run(document))
    if failures:
        raise GenerationError([failure.message for failure in failures])
    template = variant.templates.first()
    if template is None:
        raise GenerationError([NO_TEMPLATE])

    scalars, groups = context.build(document)
    name = f"{document.document_type.code}-{document.pk}{Path(template.file.name).suffix.lower()}"
    generated = GeneratedFile(document=document, template=template, created_by=user)
    generated.pdf_note = ""
    try:
        # A folder that cannot be removed must not replace a file that is kept.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            office = Path(folder) / name
            data = _read(template)
            try:
                report = fill(
                    io.BytesIO(data), template.file.name, office, variant.field_list, scalars, groups
                )
                scanned = _scan(data, template.file.name) if report.ok else None
            except (NotOffice, UnicodeDecodeError):
                # Not a Word or Excel file, or one with a part that is not
                # UTF-8 text: a file stored without the upload's checks.
                raise GenerationError([UNREADABLE_TEMPLATE]) from None
            if not report.ok:
                raise GenerationError(report.messages())
            # The upload refuses such a template. One stored without that
            # check would print a row with a field, or a whole row, left out.
            if numbered_row_problems(scanned):
                raise GenerationError([INCONSISTENT_ROWS])
            cut_short = _groups_cut_short(scanned, groups)
            if cut_short:
                raise GenerationError(
                    [
                        f"There are more rows than the template has room for: {group}. "
                        "An administrator has to upload a template with more rows."
                        for group in cut_short
                    ]
                )
            with office.open("rb") as handle:
                generated.office_file.save(name, File(handle), save=False)
            if not pdf.available():
                generated.pdf_note = PDF_SKIPPED
            else:
                try:
                    made = pdf.convert_to_pdf(office, folder)
                except pdf.ConversionError:
                    generated.pdf_note = PDF_FAILED
                else:
                    with made.open("rb") as handle:
                        generated.pdf_file.save(f"{office.stem}.pdf", File(handle), save=False)
        # Filling and converting take time, and the approval can be withdrawn
        # meanwhile. The row is read again under the lock the workflow uses.
        with transaction.atomic():
            workflow.lock(document)
            if (document.status, document.approved_by_id, document.approved_at) != approval:
                raise GenerationError([CHANGED])
            document.generated_files.filter(out_of_date=False).update(out_of_date=True)
            generated.save()
            if on_saved is not None:
                on_saved(generated)
    except BaseException:
        # FieldFile.save writes to storage at once, before any row exists.
        _discard(generated)
        raise
    return generated
