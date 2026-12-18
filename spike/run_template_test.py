"""Fill real templates and convert them to PDF, for a visual comparison.

Usage (inside the Docker image, with private/ mounted at /work):
    python -m spike.run_template_test /work/template-test.json

The JSON file maps each source file name to the replacements to make:
    {"tax-certificate.xlsx": {"OLD TEXT": "NEW TEXT"}}
Source files are read from <dir>/templates-src, filled copies are written
to <dir>/filled and PDFs to <dir>/out, where <dir> is the JSON file's folder.
"""

import json
import sys
from pathlib import Path

from spike.convert import convert_to_pdf
from spike.fill import replace_in_package


def main(config_path):
    config_path = Path(config_path)
    base = config_path.parent
    # utf-8-sig: Windows editors often save JSON with a byte-order mark.
    plan = json.loads(config_path.read_text(encoding="utf-8-sig"))
    ok = True
    for name, replacements in plan.items():
        src = base / "templates-src" / name
        filled = base / "filled" / name
        counts = replace_in_package(src, filled, replacements)
        missing = [old for old, n in counts.items() if n == 0]
        pdf = convert_to_pdf(filled, base / "out")
        print(f"{name}: {sum(counts.values())} replacements, PDF {pdf.name}")
        if missing:
            ok = False
            print(f"  NOT FOUND ({len(missing)}): text split across runs or absent")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
