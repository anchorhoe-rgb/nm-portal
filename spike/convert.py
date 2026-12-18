"""Convert a Word or Excel file to PDF with LibreOffice."""

import subprocess
from pathlib import Path


class ConversionError(Exception):
    pass


def convert_to_pdf(src, outdir, soffice="soffice"):
    """Convert src to PDF inside outdir and return the PDF's path."""
    src, outdir = Path(src), Path(outdir)
    subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(outdir), str(src)],
        check=True,
        timeout=180,
        capture_output=True,
    )
    pdf = outdir / (src.stem + ".pdf")
    if not pdf.exists():
        raise ConversionError(f"LibreOffice produced no PDF for {src.name}")
    return pdf
