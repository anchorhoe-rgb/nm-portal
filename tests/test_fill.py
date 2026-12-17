import zipfile

from spike.fill import replace_in_package

SHARED = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<sst><si><t>OLD NAME</t></si><si><t>Rice &amp; Co</t></si>"
    "<si><t>OLD NAME</t></si></sst>"
)
DRAWING = b"<xdr:wsDr><xdr:sp><a:t>SEAL TEXT</a:t></xdr:sp></xdr:wsDr>"
BINARY = bytes(range(256))


def make_package(path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/sharedStrings.xml", SHARED)
        z.writestr("xl/drawings/drawing1.xml", DRAWING)
        z.writestr("xl/printerSettings/printerSettings1.bin", BINARY)


def read(path, name):
    with zipfile.ZipFile(path) as z:
        return z.read(name)


def test_replaces_text_and_counts_occurrences(tmp_path):
    src, dst = tmp_path / "in.xlsx", tmp_path / "out.xlsx"
    make_package(src)

    counts = replace_in_package(src, dst, {"OLD NAME": "NEW NAME"})

    assert counts == {"OLD NAME": 2}
    text = read(dst, "xl/sharedStrings.xml").decode("utf-8")
    assert "OLD NAME" not in text
    assert text.count("NEW NAME") == 2


def test_leaves_other_parts_byte_identical(tmp_path):
    src, dst = tmp_path / "in.xlsx", tmp_path / "out.xlsx"
    make_package(src)

    replace_in_package(src, dst, {"OLD NAME": "NEW NAME"})

    assert read(dst, "xl/drawings/drawing1.xml") == DRAWING
    assert read(dst, "xl/printerSettings/printerSettings1.bin") == BINARY
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst) as b:
        assert a.namelist() == b.namelist()


def test_escapes_xml_special_characters(tmp_path):
    src, dst = tmp_path / "in.xlsx", tmp_path / "out.xlsx"
    make_package(src)

    counts = replace_in_package(src, dst, {"Rice & Co": "Tea & <Sons>"})

    assert counts == {"Rice & Co": 1}
    text = read(dst, "xl/sharedStrings.xml").decode("utf-8")
    assert "Tea &amp; &lt;Sons&gt;" in text


def test_reports_zero_for_text_not_found(tmp_path):
    src, dst = tmp_path / "in.xlsx", tmp_path / "out.xlsx"
    make_package(src)

    counts = replace_in_package(src, dst, {"MISSING": "X"})

    assert counts == {"MISSING": 0}


def test_replaces_text_inside_drawings(tmp_path):
    src, dst = tmp_path / "in.xlsx", tmp_path / "out.xlsx"
    make_package(src)

    counts = replace_in_package(src, dst, {"SEAL TEXT": "NEW SEAL"})

    assert counts == {"SEAL TEXT": 1}
    assert b"NEW SEAL" in read(dst, "xl/drawings/drawing1.xml")
