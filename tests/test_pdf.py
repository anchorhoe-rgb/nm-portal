import subprocess
import sys

import pytest

from documents import pdf


def test_available_follows_the_setting(settings):
    settings.SOFFICE_BINARY = "no-such-program-anywhere"
    assert pdf.available() is False

    settings.SOFFICE_BINARY = sys.executable
    assert pdf.available() is True


def test_runs_libreoffice_and_returns_the_pdf(tmp_path, monkeypatch, settings):
    settings.SOFFICE_BINARY = "soffice-test"
    src = tmp_path / "file.docx"
    src.write_bytes(b"x")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        (tmp_path / "file.pdf").write_bytes(b"%PDF-1.7")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = pdf.convert_to_pdf(src, tmp_path)

    command, kwargs = calls[0]
    assert result == tmp_path / "file.pdf"
    assert command[0] == "soffice-test"
    assert command[1].startswith("-env:UserInstallation=file://")
    assert command[2:] == ["--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(src)]
    assert kwargs["check"] is True and kwargs["timeout"] == 180


def test_no_pdf_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda command, **kwargs: None)

    with pytest.raises(pdf.ConversionError, match="produced no PDF"):
        pdf.convert_to_pdf(tmp_path / "file.docx", tmp_path)


def test_a_failing_libreoffice_is_an_error(tmp_path, monkeypatch):
    def fail(command, **kwargs):
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(subprocess, "run", fail)

    with pytest.raises(pdf.ConversionError, match="could not convert"):
        pdf.convert_to_pdf(tmp_path / "file.docx", tmp_path)
