"""Replace text inside a Word or Excel file without rebuilding the file.

A .docx or .xlsx file is a zip archive of XML parts. This module rewrites
only the text of the XML parts and copies every other part byte for byte,
so drawn shapes, images and printer settings survive.
"""

import zipfile
from xml.sax.saxutils import escape

TEXT_PREFIXES = ("word/", "xl/")


def _is_text_part(name):
    return name.endswith(".xml") and name.startswith(TEXT_PREFIXES)


def replace_in_package(src, dst, replacements):
    """Copy src to dst, replacing each key of replacements with its value.

    Returns a dict mapping each key to the number of times it was found.
    A count of 0 means the text was not present as one unbroken run and
    needs attention.
    """
    counts = {old: 0 for old in replacements}
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if _is_text_part(item.filename):
                text = data.decode("utf-8")
                for old, new in replacements.items():
                    old_xml, new_xml = escape(old), escape(new)
                    found = text.count(old_xml)
                    if found:
                        counts[old] += found
                        text = text.replace(old_xml, new_xml)
                data = text.encode("utf-8")
            zout.writestr(item, data)
    return counts
