from pathlib import Path

import pytest

from spike import convert


def test_builds_the_libreoffice_command(tmp_path, monkeypatch):
    calls = []

    def fake_run(cmd, check, timeout, capture_output):
        calls.append((cmd, check, timeout))
        (tmp_path / "out" / "form.pdf").write_bytes(b"%PDF")

    (tmp_path / "out").mkdir()
    monkeypatch.setattr(convert.subprocess, "run", fake_run)

    result = convert.convert_to_pdf(tmp_path / "form.xlsx", tmp_path / "out")

    assert result == tmp_path / "out" / "form.pdf"
    cmd, check, timeout = calls[0]
    assert cmd == [
        "soffice",
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(tmp_path / "out"),
        str(tmp_path / "form.xlsx"),
    ]
    assert check is True
    assert timeout == 180


def test_raises_when_no_pdf_was_produced(tmp_path, monkeypatch):
    monkeypatch.setattr(convert.subprocess, "run", lambda *a, **k: None)

    with pytest.raises(convert.ConversionError):
        convert.convert_to_pdf(tmp_path / "form.xlsx", tmp_path)
