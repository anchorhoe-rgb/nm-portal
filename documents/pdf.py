"""Convert a Word or Excel file to PDF with LibreOffice."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings


class ConversionError(Exception):
    pass


def available():
    """True when LibreOffice is installed. It is in the Docker image, and
    usually not on a developer's Windows machine."""
    return shutil.which(settings.SOFFICE_BINARY) is not None


def convert_to_pdf(src, outdir):
    """Convert src to PDF inside outdir and return the PDF's path.
    `outdir` must hold no PDF of that name: a folder made for this one
    conversion."""
    src, outdir = Path(src), Path(outdir)
    # Its own profile folder, so two conversions at once do not collide. A
    # folder that cannot be removed must not replace the conversion's result.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        command = [
            settings.SOFFICE_BINARY,
            f"-env:UserInstallation={Path(profile).as_uri()}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(outdir),
            str(src),
        ]
        try:
            subprocess.run(command, check=True, timeout=180, capture_output=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
            raise ConversionError(f"LibreOffice could not convert {src.name}") from error
    pdf = outdir / (src.stem + ".pdf")
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise ConversionError(f"LibreOffice produced no PDF for {src.name}")
    return pdf
