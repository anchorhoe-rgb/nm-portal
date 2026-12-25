"""Build small Word and Excel files for tests. Nothing here is a real
template: every name and number is made up."""

import zipfile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
C_NS = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
VT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
CUSTOM_PART = "docProps/custom.xml"
BINARY = bytes(range(256))

# A field list that exercises every kind of field.
FIELDS = [
    {"name": "applicant_name", "label": "Name", "type": "text", "required": True,
     "source": {"kind": "record", "path": "applicant.name_en"}},
    {"name": "birth_date", "label": "Date of birth", "type": "date", "required": False,
     "source": {"kind": "record", "path": "applicant.birth_date"}},
    {"name": "issue_date", "label": "Date of issue", "type": "date", "required": False,
     "source": {"kind": "typed"}},
    {"name": "family", "label": "Family", "repeat": True, "min": 0, "max": 20,
     "source": {"kind": "record", "path": "family"},
     "fields": [
         {"name": "name_en", "label": "Name", "type": "text", "required": False},
         {"name": "birth_date", "label": "Date of birth", "type": "date", "required": False},
     ]},
    {"name": "years", "label": "Years", "repeat": True, "min": 2, "max": 2,
     "fields": [
         {"name": "label", "label": "Year", "type": "text", "required": True},
         {"name": "income", "label": "Income", "type": "integer", "required": True},
         {"name": "rate", "label": "Rate", "type": "decimal", "required": False},
     ]},
]


def run(text):
    return f"<w:r><w:t>{text}</w:t></w:r>"


def para(*texts):
    """A paragraph with one run per text."""
    return "<w:p>" + "".join(run(text) for text in texts) + "</w:p>"


def row(*cells):
    """A table row with one cell per text."""
    return "<w:tr>" + "".join(f"<w:tc>{para(cell)}</w:tc>" for cell in cells) + "</w:tr>"


def table(*rows):
    return "<w:tbl>" + "".join(rows) + "</w:tbl>"


def document_xml(body):
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}"><w:body>{body}</w:body></w:document>'
    )


def custom_properties_xml(*names):
    """The part Word and Excel keep custom document properties in, with
    one made-up property for each name. With no name it holds none."""
    properties = "".join(
        f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{pid}" name="{name}">'
        f"<vt:lpwstr>OLD VALUE {pid}</vt:lpwstr></property>"
        for pid, name in enumerate(names, start=2)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Properties xmlns="{C_NS}" xmlns:vt="{VT_NS}">{properties}</Properties>'
    )


def _write(path, files, extra):
    """`extra` maps a part name to its content, to add or replace parts."""
    files.update(extra or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return path


def make_docx(path, body, extra=None):
    files = {
        "[Content_Types].xml": "<Types/>",
        "word/document.xml": document_xml(body),
        "word/media/image1.bin": BINARY,
    }
    return _write(path, files, extra)


def shared_strings_xml(items):
    """`items` are texts, or whole <si> elements for special cases."""
    body = "".join(item if item.startswith("<si") else f"<si><t>{item}</t></si>" for item in items)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<sst xmlns="{S_NS}" count="{len(items)}" uniqueCount="{len(items)}">{body}</sst>'
    )


def sheet_xml(cells):
    """`cells` maps a cell such as "B2" to a shared string position (int),
    to a number written as text ("12000") or to a formula ("=A1*2")."""
    body = ""
    for ref, value in cells.items():
        if isinstance(value, str) and value.startswith("="):
            body += f'<c r="{ref}" s="2"><f>{value[1:]}</f><v>0</v></c>'
            continue
        kind = ' t="s"' if isinstance(value, int) else ""
        body += f'<c r="{ref}" s="2"{kind}><v>{value}</v></c>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{S_NS}"><sheetData><row r="1">{body}</row></sheetData></worksheet>'
    )


def drawing_xml(text):
    return f"<xdr:wsDr><xdr:sp><xdr:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></xdr:txBody></xdr:sp></xdr:wsDr>"


def make_xlsx(path, items, cells, drawing=None, extra=None):
    files = {
        "[Content_Types].xml": "<Types/>",
        "xl/workbook.xml": '<workbook><sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>',
        "xl/sharedStrings.xml": shared_strings_xml(items),
        "xl/worksheets/sheet1.xml": sheet_xml(cells),
    }
    if drawing is not None:
        files["xl/drawings/drawing1.xml"] = drawing_xml(drawing)
    files["xl/printerSettings/printerSettings1.bin"] = BINARY
    return _write(path, files, extra)


def read_part(path, name):
    with zipfile.ZipFile(path) as archive:
        return archive.read(name)


def text_of(path, name):
    return read_part(path, name).decode("utf-8")
