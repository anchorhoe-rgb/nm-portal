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
    """Convert src to PDF inside outdir and return the PDF's path."""
    src, outdir = Path(src), Path(outdir)
    with tempfile.TemporaryDirectory() as profile:
        # Its own profile folder, so two conversions at once do not collide.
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
    if not pdf.exists():
        raise ConversionError(f"LibreOffice produced no PDF for {src.name}")
    return pdf
