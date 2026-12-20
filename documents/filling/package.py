"""Read and write an Office file as a zip package of parts.

A .docx or .xlsx file is a zip archive. Only the parts the filler changes
are rewritten; every other part is copied byte for byte, so drawn shapes,
images, fonts and printer settings survive."""

import zipfile
import zlib


class NotOffice(Exception):
    pass


def kind_of(filename):
    """'word' or 'excel', decided by the file name."""
    name = str(filename).lower()
    if name.endswith(".docx"):
        return "word"
    if name.endswith(".xlsx"):
        return "excel"
    raise NotOffice("Templates must be .docx or .xlsx files.")


def read_package(source):
    """Return (entries, parts): the zip entries in order, and name -> bytes.
    `source` is a path or a binary file object."""
    try:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            parts = {entry.filename: archive.read(entry.filename) for entry in entries}
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError):
        # Not a zip, a damaged one, a password-protected one, or one packed
        # in a way Python cannot unpack.
        raise NotOffice("This is not a Word or Excel file.") from None
    if len(parts) != len(entries):
        # Two parts with one name: only one of them could be written back.
        raise NotOffice("This file holds two parts with the same name.")
    return entries, parts


def write_package(destination, entries, parts):
    """Write the parts back in their original order."""
    with zipfile.ZipFile(destination, "w") as archive:
        for entry in entries:
            archive.writestr(entry, parts[entry.filename])
