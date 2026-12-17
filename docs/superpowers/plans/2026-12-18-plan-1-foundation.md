# Document Portal Plan 1: Template Test and Foundation — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove that the school's real Word and Excel templates can be filled and converted to PDF without damage, then build the Django foundation: Google Workspace sign-in limited to invited users, the case record (student, people, history, bank account, business, school, application), an audit log, and the student list and case record screens.

**Architecture:** One Django project (`portal`) with three apps: `accounts` (users and the sign-in rule), `cases` (the case record and its screens) and `audit` (who opened and changed what). A standalone `spike` package holds the template test; it has no Django dependency. The database is reached through `DATABASE_URL`, so the same code runs on local SQLite for tests and on Supabase PostgreSQL later.

**Tech Stack:** Python 3.13 (Docker) / 3.13+ (local), Django, django-allauth (Google sign-in), dj-database-url, psycopg 3, pytest, pytest-django, LibreOffice (inside Docker, for PDF conversion).

**Spec:** `docs/superpowers/specs/2026-12-18-document-portal-mvp-design.md`

---

## Where this plan sits

The design is built in four plans. Each ends in working, tested software.

| Plan | Covers | Spec build steps |
|---|---|---|
| **1 (this plan)** | Template test, project foundation, sign-in, case record | 1 and 2 |
| 2 | Document engine: document types, variants, field lists, entry screen, conversions, checks, approval, generation; the personal record and the tax certificate end to end | 3 and 4 |
| 3 | The remaining document types | 5 |
| 4 | Checklists, the second school, file storage hardening, deployment | 6 |

Plans 2 to 4 are written after this plan's template test, because its result fixes the template-filling method and whether PDF output is in the first version.

Carried forward: a check that a case has exactly one sponsor (Plan 2, with the other checks); admin sign-in through Google only, with the password form removed, and `DJANGO_DEBUG` defaulting to off (Plan 4, before deployment).

Not in this plan: file uploads, documents, checks, generation, the checklist screen, the document progress count on the student list, honorific stripping and Myanmar numeral/calendar conversion, deployment to a container platform, Supabase setup.

## Prerequisites

- [ ] Docker Desktop running on the build machine (Tasks 3 and 4).

- [ ] The tax certificate translation template as an Excel file (the copy with the drawn seal circle). Tasks 2 to 4 can be completed with the two templates already available, but Task 4's decision is provisional until this file has been tested.
- [ ] A Google Cloud OAuth client ID and secret for the school's Workspace, and the Workspace domain name. Needed only for the manual sign-in check in Task 8; all automated tests run without them.

## Conventions for every task

- **Shell.** Commands are PowerShell, run from `C:\YHA\018_Antigravity_workspace\nm-portal`.
- **Python.** Always the virtual environment's interpreter: `.venv\Scripts\python`.
- **Tests.** `.venv\Scripts\python -m pytest -q`. Judge by exit code 0, not by reading the output.
- **Personal data.** Real student files live only under `private\`, which is git-ignored. Tests build their own synthetic files. Never copy a real name, ID number or account number into code, tests, fixtures or commit messages.
- **Secrets.** Read from environment variables. Never written into source. `.env` is git-ignored; `.env.example` holds names only.
- **Git identity.** This repository is personal-scope. Before the first commit run `git config user.email` and confirm it is the personal address, not the bank address. If it is wrong, stop and tell the user.
- **Branch.** All work is on `feat/foundation`. Never commit on or push to `main`.
- **Before every commit.** Run `git status` and `git diff --staged` and read them.
- **Commit messages.** End each with the trailer line `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- **Push.** Do not push. The user decides when to push and open a pull request.

## File structure

```
nm-portal/
  .gitignore                     ignores private/, .env, .venv, db.sqlite3, caches
  .env.example                   names of environment variables, no values
  requirements.txt               runtime dependencies
  requirements-dev.txt           test dependencies
  pytest.ini                     pytest and pytest-django configuration
  Dockerfile                     Python + LibreOffice + Japanese fonts
  .dockerignore                  keeps private/, .env, .venv and .git out of the image
  manage.py                      Django entry point (generated)
  portal/
    settings.py                  all settings, read from environment
    urls.py                      admin, allauth, cases
    wsgi.py, asgi.py             generated
  accounts/
    models.py                    User: email, role, administrator flag
    rules.py                     find_allowed_user(): the sign-in rule
    adapters.py                  allauth adapters that apply the rule
    admin.py                     user admin
    management/commands/invite.py  create or update an invited user
    templates/accounts/refused.html
  audit/
    models.py                    AuditLog
    services.py                  record(): write one audit row
    admin.py                     read-only audit admin
  cases/
    models.py                    Student, Person, HistoryEntry, BankAccount, Business, School, Application
    ordering.py                  default family order
    forms.py                     forms for the case record
    views.py                     student list, case record, child create/edit/delete
    urls.py
    admin.py
    migrations/0002_seed_school.py   adds Edo Cultural Center
    templates/cases/*.html
  templates/base.html            shared page layout
  spike/
    fill.py                      replace text inside an Office file without rebuilding it
    convert.py                   call LibreOffice to make a PDF
    run_template_test.py         command-line driver for the template test
  tests/
    test_fill.py, test_convert.py
    test_user.py, test_rules.py, test_adapter.py, test_invite.py
    test_audit.py
    test_models.py, test_ordering.py, test_views.py
  private/                       git-ignored: real templates and test outputs
  docs/superpowers/decisions/2026-12-template-test.md   result of the template test
```

---

### Task 1: Repository setup

**Files:**
- Create: `.gitignore`, `.env.example`, `requirements.txt`, `requirements-dev.txt`, `pytest.ini`

- [ ] **Step 1: Check the git identity and create the branch**

```powershell
git config user.email
```

Expected: the personal address. If it shows an address at the bank's domain, stop and tell the user.

```powershell
git fetch origin
```

```powershell
git branch -r
```

If `origin/main` is listed, branch from it: `git switch -c feat/foundation origin/main`. If nothing is listed (the remote is empty), `main` has no commit yet and a pull request will have no base: stop and ask the user how they want `main` created before going further. Once they have answered:

```powershell
git switch -c feat/foundation
```

Expected: `Switched to a new branch 'feat/foundation'`.

- [ ] **Step 2: Create `.gitignore`**

```gitignore
# real student files and template test outputs: never commit
private/

# secrets
.env
.env.*
!.env.example

# python
.venv/
__pycache__/
*.pyc
.pytest_cache/

# local database and collected static files
db.sqlite3
staticfiles/
```

- [ ] **Step 3: Create `.env.example`**

```dotenv
# Copy to .env and fill in. Never commit .env.
DJANGO_SECRET_KEY=
DJANGO_DEBUG=1
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=
WORKSPACE_DOMAIN=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
```

- [ ] **Step 4: Create `requirements.txt`**

```text
Django>=5.2,<6.1
django-allauth[socialaccount]>=65.0,<66
dj-database-url>=2.2
psycopg[binary]>=3.2
gunicorn>=23.0
```

- [ ] **Step 5: Create `requirements-dev.txt`**

```text
-r requirements.txt
pytest>=8.3
pytest-django>=4.9
```

- [ ] **Step 6: Create `pytest.ini`**

The Django settings line is added in Task 5, once the project exists.

```ini
[pytest]
testpaths = tests
python_files = test_*.py
```

- [ ] **Step 7: Create the virtual environment and install**

```powershell
py -3 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Expected: exit code 0, ending with `Successfully installed ...`.

- [ ] **Step 8: Create the private folder**

```powershell
New-Item -ItemType Directory -Force private\templates-src, private\filled, private\out | Out-Null
```

```powershell
git status --short
```

Expected: `private/` does not appear in the output.

- [ ] **Step 9: Commit**

```powershell
git add .gitignore .env.example requirements.txt requirements-dev.txt pytest.ini docs
git status
git diff --staged
```

Check that only those files and the two documents under `docs/superpowers/` are staged, and nothing from `private/`.

```powershell
git commit -m "chore: repository setup, design document and plan 1" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 2: Fill an Office file without rebuilding it

Word and Excel files are zip archives of XML parts. Libraries that load and re-save them can drop parts they do not understand, such as drawn shapes. This task replaces text directly inside the XML and copies every other byte unchanged.

**Files:**
- Create: `spike/__init__.py`, `spike/fill.py`
- Test: `tests/__init__.py`, `tests/test_fill.py`

- [ ] **Step 1: Write the failing tests**

Create empty `spike/__init__.py` and empty `tests/__init__.py`.

Create `tests/test_fill.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_fill.py -q
```

Expected: FAIL, with `ImportError` or `ModuleNotFoundError` for `spike.fill`.

- [ ] **Step 3: Write the implementation**

Create `spike/fill.py`:

```python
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
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_fill.py -q
```

Expected: `5 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add spike tests
git status
git diff --staged
git commit -m "feat: fill Office files by replacing text inside their XML" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 3: Convert to PDF with LibreOffice

**Files:**
- Create: `spike/convert.py`, `Dockerfile`, `.dockerignore`
- Test: `tests/test_convert.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_convert.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_convert.py -q
```

Expected: FAIL, with `ImportError` for `convert`.

- [ ] **Step 3: Write the implementation**

Create `spike/convert.py`:

```python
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
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_convert.py -q
```

Expected: `2 passed`, exit code 0.

- [ ] **Step 5: Create the `Dockerfile` and `.dockerignore`**

LibreOffice and Japanese fonts live in the image, so conversion behaves the same on every machine.

Create `.dockerignore` first. Without it `COPY . .` would bake real student files and secrets into the image.

```text
private/
.env
.env.*
.venv/
.git/
db.sqlite3
staticfiles/
__pycache__/
.pytest_cache/
```

Then create `Dockerfile`:

```dockerfile
FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libreoffice-writer libreoffice-calc \
        fonts-noto-cjk fonts-ipafont fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["gunicorn", "portal.wsgi:application", "--bind", "0.0.0.0:8000"]
```

- [ ] **Step 6: Build the image**

```powershell
docker build -t nm-portal .
```

Expected: exit code 0. This takes several minutes the first time.

```powershell
docker run --rm nm-portal soffice --version
```

Expected: a line starting with `LibreOffice`.

```powershell
docker run --rm nm-portal ls -a /app
```

Expected: no `private`, `.env`, `.venv` or `.git` in the list.

- [ ] **Step 7: Commit**

```powershell
git add spike/convert.py tests/test_convert.py Dockerfile .dockerignore
git status
git diff --staged
git commit -m "feat: PDF conversion through LibreOffice and its Docker image" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 4: Run the template test on the real templates

This task uses real student files. Everything stays under `private\`. Nothing from it is committed except the short decision note in Step 6, which contains no personal data.

**Files:**
- Create: `spike/run_template_test.py`
- Create: `docs/superpowers/decisions/2026-12-template-test.md`
- Local only, not committed: `private/templates-src/*`, `private/template-test.json`, `private/filled/*`, `private/out/*`

- [ ] **Step 1: Write the driver**

Create `spike/run_template_test.py`:

```python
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
```

The driver prints how many replacements were not found, never the text itself, so no personal data reaches the terminal log.

- [ ] **Step 2: Put the real templates in place**

Ask the user to copy these three files into `private\templates-src\` under the names shown. The first two are in the sample student folder; the third comes from the school.

| Save as | Source |
|---|---|
| `personal-record.docx` | The sample's personal record Word file (`3.履歴書.docx`) |
| `graduation.xlsx` | The sample's graduation certificate Excel file (`5_最終学歴卒業書翻訳_大卒(仮).xlsx`) |
| `tax-certificate.xlsx` | The tax certificate translation as an Excel file, with the drawn seal circle |

If `tax-certificate.xlsx` is not yet available, continue with the other two and mark the result provisional in Step 6.

- [ ] **Step 3: Write the replacement list**

Create `private\template-test.json`. For each file choose three to five values that appear in it (a name, a date, an amount, a line of Japanese wording) and replace each with an obviously different test value of similar length. For the tax certificate include the text inside the seal circle. Shape:

```json
{
  "personal-record.docx": {"<a name in the file>": "TEST PERSON ONE"},
  "graduation.xlsx": {"<a name in the file>": "TEST PERSON ONE"},
  "tax-certificate.xlsx": {"<the seal text>": "（テスト印あり）"}
}
```

Choose distinctive text (names, wording). For Excel files do not use bare numbers or dates: Excel stores amounts as numbers and dates as serial numbers, so they will not be found as text, and a short digit string can match cell references and corrupt the file. Record under Findings that number and date cells need a different method. No new value may contain another entry's old text, because replacements are applied one after another.

- [ ] **Step 4: Run the test inside the image**

Rebuild first, so the image contains the driver written in Step 1:

```powershell
docker build -t nm-portal .
```

```powershell
docker run --rm -v "${PWD}\private:/work" nm-portal python -m spike.run_template_test /work/template-test.json
```

Expected: one line per file with a replacement count and a PDF name. Exit code 0 means every replacement was found; exit code 1 means at least one was not, which is itself a finding to record.

- [ ] **Step 5: Compare by eye**

For each file, open `private\out\<name>.pdf` beside the PDF the staff made by hand from the same template, and check:

1. The page count is the same.
2. Every drawn shape is present, in particular the seal circle on the tax certificate.
3. Japanese text uses a proper Japanese font, with no empty boxes.
4. Table borders, column widths and line breaks match closely enough for a school to accept.
5. The replaced values appear, and nothing else changed.
6. Open the filled `.xlsx` and `.docx` from `private\filled\` in Microsoft Office: they open without a repair prompt.

- [ ] **Step 6: Record the result**

Create `docs/superpowers/decisions/2026-12-template-test.md`. Fill each cell from what was observed. Do not include any personal data.

```markdown
# Template test result

Date: <date run>
Status: <final | provisional, tax certificate not yet tested>

| Check | Personal record (Word) | Graduation certificate (Excel) | Tax certificate (Excel) |
|---|---|---|---|
| All replacements found | | | |
| Opens in Office without repair | | | |
| Page count matches | | | |
| Drawn shapes present | | | |
| Japanese font correct | | | |
| Layout acceptable | | | |

## Findings

<One line per problem seen, for example text split across runs, phonetic
guide text left stale in Excel, a column too narrow in the PDF.>

## Decisions

- Template-filling method: <replace text inside the file's XML | other, and why>
- PDF output in the first version: <yes | no, Word and Excel only>
- Follow-ups for Plan 2: <for example how placeholders must be typed so they
  are never split across runs>
```

- [ ] **Step 7: Show the user and get the decision**

Show the user the filled PDFs in `private\out\` and the completed note. The two lines under "Decisions" are the user's to confirm. Do not start Plan 2 until they have.

- [ ] **Step 8: Commit**

```powershell
git add spike/run_template_test.py docs/superpowers/decisions/2026-12-template-test.md
git status
git diff --staged
```

Read the staged diff and confirm it contains no names, ID numbers, account numbers or amounts from real files.

```powershell
git commit -m "feat: template test driver and its result" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 5: Django project

**Files:**
- Create: `manage.py`, `portal/` (generated), `templates/base.html`
- Modify: `portal/settings.py` (replace entirely), `portal/urls.py` (replace entirely), `pytest.ini`
- Test: `tests/test_project.py`

- [ ] **Step 1: Generate the project**

```powershell
.venv\Scripts\django-admin startproject portal .
```

Expected: `manage.py` and a `portal\` folder with `settings.py`, `urls.py`, `wsgi.py`, `asgi.py`.

- [ ] **Step 2: Point pytest at the settings**

Replace `pytest.ini` with:

```ini
[pytest]
DJANGO_SETTINGS_MODULE = portal.settings
testpaths = tests
python_files = test_*.py
```

- [ ] **Step 3: Write the failing test**

Create `tests/test_project.py`:

```python
from django.conf import settings


def test_secret_key_is_not_hardcoded_for_production():
    assert "django-insecure" not in settings.SECRET_KEY


def test_database_is_configured():
    assert settings.DATABASES["default"]["ENGINE"]


def test_workspace_domain_setting_exists():
    assert isinstance(settings.WORKSPACE_DOMAIN, str)
```

- [ ] **Step 4: Run the test to verify it fails**

```powershell
.venv\Scripts\python -m pytest tests/test_project.py -q
```

Expected: FAIL. The generated settings contain a `django-insecure` key and no `WORKSPACE_DOMAIN`.

- [ ] **Step 5: Replace `portal/settings.py`**

The `accounts`, `audit` and `cases` apps and the allauth entries are added in later tasks, so each task leaves a working project.

```python
"""Settings for the document portal. Everything environment-specific
comes from environment variables; nothing secret is written here."""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is not 1")
    SECRET_KEY = "local-development-only"

ALLOWED_HOSTS = [
    host
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host
]

WORKSPACE_DOMAIN = os.environ.get("WORKSPACE_DOMAIN", "example.test")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "portal.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "portal.wsgi.application"

DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Yangon"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
```

- [ ] **Step 6: Replace `portal/urls.py`**

```python
from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
]
```

- [ ] **Step 7: Create `templates/base.html`**

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}Document portal{% endblock %}</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; color: #1f2328; }
    header { display: flex; gap: 1rem; align-items: center; padding: .75rem 1.5rem; border-bottom: 1px solid #d0d7de; }
    header a { color: inherit; text-decoration: none; font-weight: 600; }
    header .spacer { flex: 1; }
    main { max-width: 1000px; margin: 0 auto; padding: 1.5rem; }
    table { border-collapse: collapse; width: 100%; margin: .5rem 0 1.5rem; }
    th, td { text-align: left; padding: .4rem .6rem; border-bottom: 1px solid #d0d7de; vertical-align: top; }
    h2 { margin-top: 2rem; }
    form p { margin: .6rem 0; }
    label { display: block; font-weight: 600; margin-bottom: .2rem; }
    input, select, textarea { font: inherit; padding: .35rem; max-width: 100%; }
    .button, button { font: inherit; padding: .4rem .9rem; border: 1px solid #8c959f; border-radius: 6px; background: #f6f8fa; color: inherit; text-decoration: none; cursor: pointer; }
    .errorlist { color: #b42318; }
    .muted { color: #57606a; }
  </style>
</head>
<body>
  <header>
    <a href="/">Document portal</a>
    <span class="spacer"></span>
    {% if user.is_authenticated %}
      <span class="muted">{{ user.email }}</span>
      {% if user.is_staff %}<a href="/admin/">Admin</a>{% endif %}
      <form method="post" action="/accounts/logout/">{% csrf_token %}<button type="submit">Sign out</button></form>
    {% endif %}
  </header>
  <main>{% block content %}{% endblock %}</main>
</body>
</html>
```

- [ ] **Step 8: Run the tests and Django's own check**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (10 so far), exit code 0.

```powershell
.venv\Scripts\python manage.py check
```

Expected: `System check identified no issues (0 silenced).`

- [ ] **Step 9: Commit**

```powershell
git add manage.py portal templates pytest.ini tests/test_project.py
git status
git diff --staged
git commit -m "feat: Django project with settings read from the environment" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 6: The user model

The custom user model must exist before the first migration is applied, so it comes before any other app.

**Files:**
- Create: `accounts/__init__.py`, `accounts/apps.py`, `accounts/models.py`, `accounts/admin.py`, `accounts/migrations/__init__.py`
- Modify: `portal/settings.py`
- Test: `tests/test_user.py`

- [ ] **Step 1: Create the app skeleton**

```powershell
.venv\Scripts\python manage.py startapp accounts
```

Delete the generated `accounts\views.py` and `accounts\tests.py`; neither is used.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_user.py`:

```python
import pytest

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_email_is_lowercased_and_used_as_username():
    user = User.objects.create(email="  Staff.One@Example.Test ")

    assert user.email == "staff.one@example.test"
    assert user.username == "staff.one@example.test"


def test_default_role_is_staff_without_admin_access():
    user = User.objects.create(email="a@example.test")

    assert user.role == User.Role.STAFF
    assert user.is_administrator is False
    assert user.is_staff is False
    assert user.is_superuser is False


def test_administrator_flag_grants_admin_access():
    user = User.objects.create(email="b@example.test", is_administrator=True)

    assert user.is_staff is True
    assert user.is_superuser is True


def test_removing_administrator_flag_removes_admin_access():
    user = User.objects.create(email="c@example.test", is_administrator=True)

    user.is_administrator = False
    user.save()
    user.refresh_from_db()

    assert user.is_staff is False
    assert user.is_superuser is False


def test_is_translator():
    staff = User.objects.create(email="d@example.test")
    translator = User.objects.create(email="e@example.test", role=User.Role.TRANSLATOR)

    assert staff.is_translator is False
    assert translator.is_translator is True
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_user.py -q
```

Expected: FAIL, with an import error for `accounts.models.User` or an error that `accounts` is not an installed app.

- [ ] **Step 4: Write the model**

Replace `accounts/models.py`:

```python
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A person allowed to sign in. The row itself is the invitation:
    sign-in is refused for any address that has no active user."""

    class Role(models.TextChoices):
        STAFF = "staff", "Staff"
        TRANSLATOR = "translator", "Translator"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF)
    is_administrator = models.BooleanField(
        default=False,
        help_text="Can manage users, schools, checklists and templates in the admin.",
    )

    @property
    def is_translator(self):
        return self.role == self.Role.TRANSLATOR

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.username = self.email
        # Django's own flags follow the administrator flag, so there is
        # one switch to think about, not three.
        self.is_staff = self.is_administrator
        self.is_superuser = self.is_administrator
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email
```

- [ ] **Step 5: Register the app and the user model**

In `portal/settings.py`, add `"accounts",` as the last entry of `INSTALLED_APPS`, and add this line directly below the `INSTALLED_APPS` list:

```python
AUTH_USER_MODEL = "accounts.User"
```

- [ ] **Step 6: Write the admin**

Replace `accounts/admin.py`:

```python
from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "role", "is_administrator", "is_active", "last_login")
    list_filter = ("role", "is_administrator", "is_active")
    search_fields = ("email",)
    fields = ("email", "role", "is_administrator", "is_active")

    def save_model(self, request, obj, form, change):
        if not change:
            # The portal stores no passwords; people sign in with Google.
            obj.set_unusable_password()
        super().save_model(request, obj, form, change)
```

- [ ] **Step 7: Create and apply the migration**

```powershell
.venv\Scripts\python manage.py makemigrations accounts
```

Expected: `accounts\migrations\0001_initial.py` is created.

```powershell
.venv\Scripts\python manage.py migrate
```

Expected: exit code 0, every migration `OK`.

- [ ] **Step 8: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (15 so far), exit code 0.

- [ ] **Step 9: Commit**

```powershell
git add accounts portal/settings.py tests/test_user.py
git status
git diff --staged
git commit -m "feat: user model with role and administrator flag" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 7: The sign-in rule and the invite command

**Files:**
- Create: `accounts/rules.py`, `accounts/management/__init__.py`, `accounts/management/commands/__init__.py`, `accounts/management/commands/invite.py`
- Test: `tests/test_rules.py`, `tests/test_invite.py`

- [ ] **Step 1: Write the failing tests for the rule**

Create `tests/test_rules.py`:

```python
import pytest

from accounts.models import User
from accounts.rules import find_allowed_user

pytestmark = pytest.mark.django_db
DOMAIN = "school.test"


def test_invited_active_user_on_the_domain_is_allowed():
    user = User.objects.create(email="staff@school.test")

    assert find_allowed_user("staff@school.test", DOMAIN) == user


def test_match_ignores_case_and_surrounding_spaces():
    user = User.objects.create(email="staff@school.test")

    assert find_allowed_user("  Staff@School.TEST ", DOMAIN) == user


def test_address_on_another_domain_is_refused_even_if_invited():
    User.objects.create(email="someone@gmail.test")

    assert find_allowed_user("someone@gmail.test", DOMAIN) is None


def test_domain_must_match_exactly_not_as_a_suffix():
    User.objects.create(email="x@evilschool.test")

    assert find_allowed_user("x@evilschool.test", "school.test") is None


def test_uninvited_address_on_the_domain_is_refused():
    assert find_allowed_user("stranger@school.test", DOMAIN) is None


def test_inactive_user_is_refused():
    User.objects.create(email="left@school.test", is_active=False)

    assert find_allowed_user("left@school.test", DOMAIN) is None


def test_empty_address_is_refused():
    assert find_allowed_user("", DOMAIN) is None
    assert find_allowed_user(None, DOMAIN) is None
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_rules.py -q
```

Expected: FAIL, with an import error for `accounts.rules`.

- [ ] **Step 3: Write the rule**

Create `accounts/rules.py`:

```python
"""Who may sign in. Two locks: the address must be on the school's
Workspace domain, and it must belong to an active, invited user."""

from .models import User


def find_allowed_user(email, allowed_domain):
    """Return the invited user for this address, or None if sign-in is refused."""
    email = (email or "").strip().lower()
    local, _, domain = email.rpartition("@")
    if not local or domain != allowed_domain.strip().lower():
        return None
    return User.objects.filter(email=email, is_active=True).first()
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_rules.py -q
```

Expected: `7 passed`, exit code 0.

- [ ] **Step 5: Write the failing tests for the invite command**

Create `tests/test_invite.py`:

```python
import pytest
from django.core.management import call_command

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_invite_creates_a_user_with_no_usable_password():
    call_command("invite", "New.Person@School.Test")

    user = User.objects.get(email="new.person@school.test")
    assert user.role == User.Role.STAFF
    assert user.is_administrator is False
    assert user.has_usable_password() is False


def test_invite_can_set_role_and_administrator():
    call_command("invite", "t@school.test", "--role", "translator", "--administrator")

    user = User.objects.get(email="t@school.test")
    assert user.role == User.Role.TRANSLATOR
    assert user.is_administrator is True
    assert user.is_staff is True


def test_invite_updates_an_existing_user_and_reactivates_them():
    User.objects.create(email="back@school.test", is_active=False)

    call_command("invite", "back@school.test", "--role", "translator")

    user = User.objects.get(email="back@school.test")
    assert user.is_active is True
    assert user.role == User.Role.TRANSLATOR
    assert User.objects.count() == 1
```

- [ ] **Step 6: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_invite.py -q
```

Expected: FAIL, with `Unknown command: 'invite'`.

- [ ] **Step 7: Write the command**

Create empty `accounts/management/__init__.py` and `accounts/management/commands/__init__.py`.

Create `accounts/management/commands/invite.py`:

```python
from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Invite a person to sign in, or update an existing invitation."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument(
            "--role",
            choices=[choice for choice, _ in User.Role.choices],
            default=User.Role.STAFF,
        )
        parser.add_argument("--administrator", action="store_true")

    def handle(self, *args, email, role, administrator, **options):
        email = email.strip().lower()
        user = User.objects.filter(email=email).first()
        created = user is None
        if created:
            user = User(email=email)
            user.set_unusable_password()
        user.role = role
        if administrator:
            # Only ever grants. Removing the flag is done in the admin.
            user.is_administrator = True
        user.is_active = True
        user.save()
        verb = "Invited" if created else "Updated"
        self.stdout.write(f"{verb} one user as {role}.")
```

The command does not echo the address, so invitations do not accumulate in terminal logs.

- [ ] **Step 8: Run all tests**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (25 so far), exit code 0.

- [ ] **Step 9: Commit**

```powershell
git add accounts tests/test_rules.py tests/test_invite.py
git status
git diff --staged
git commit -m "feat: sign-in rule and invite command" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 8: Google sign-in

django-allauth handles the exchange with Google. Our adapter applies the rule from Task 7. The automated tests exercise the adapter with stand-in objects and never contact Google.

allauth's setting names have changed between releases. Before writing the settings, open the documentation for the installed version (`.venv\Scripts\python -m pip show django-allauth` gives the version) and confirm each allauth setting below still exists under that name. `manage.py check` in Step 6 reports deprecated or unknown ones.

**Files:**
- Create: `accounts/adapters.py`, `accounts/templates/accounts/refused.html`
- Modify: `portal/settings.py`, `portal/urls.py`
- Test: `tests/test_adapter.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_adapter.py`:

```python
from types import SimpleNamespace

import pytest
from allauth.core.exceptions import ImmediateHttpResponse
from django.test import RequestFactory

from accounts.adapters import AccountAdapter, WorkspaceAdapter
from accounts.models import User

pytestmark = pytest.mark.django_db


class FakeSocialLogin:
    def __init__(self, email, is_existing=False):
        self.user = SimpleNamespace(email=email)
        self.is_existing = is_existing
        self.connected_to = None

    def connect(self, request, user):
        self.connected_to = user


@pytest.fixture
def request_(settings):
    settings.WORKSPACE_DOMAIN = "school.test"
    return RequestFactory().get("/accounts/google/login/callback/")


def test_invited_user_is_connected_on_first_sign_in(request_):
    user = User.objects.create(email="staff@school.test")
    login = FakeSocialLogin("staff@school.test")

    WorkspaceAdapter().pre_social_login(request_, login)

    assert login.connected_to == user


def test_returning_user_is_not_connected_again(request_):
    User.objects.create(email="staff@school.test")
    login = FakeSocialLogin("staff@school.test", is_existing=True)

    WorkspaceAdapter().pre_social_login(request_, login)

    assert login.connected_to is None


def test_uninvited_address_is_refused_with_403(request_):
    login = FakeSocialLogin("stranger@school.test")

    with pytest.raises(ImmediateHttpResponse) as caught:
        WorkspaceAdapter().pre_social_login(request_, login)

    assert caught.value.response.status_code == 403
    assert login.connected_to is None


def test_address_outside_the_domain_is_refused(request_):
    User.objects.create(email="someone@gmail.test")
    login = FakeSocialLogin("someone@gmail.test")

    with pytest.raises(ImmediateHttpResponse):
        WorkspaceAdapter().pre_social_login(request_, login)


def test_deactivated_returning_user_is_refused(request_):
    User.objects.create(email="left@school.test", is_active=False)
    login = FakeSocialLogin("left@school.test", is_existing=True)

    with pytest.raises(ImmediateHttpResponse):
        WorkspaceAdapter().pre_social_login(request_, login)


def test_nobody_can_sign_themselves_up(request_):
    assert WorkspaceAdapter().is_open_for_signup(request_, FakeSocialLogin("x@school.test")) is False
    assert AccountAdapter().is_open_for_signup(request_) is False
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_adapter.py -q
```

Expected: FAIL, with an import error for `accounts.adapters`.

- [ ] **Step 3: Write the adapters**

Create `accounts/adapters.py`:

```python
from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.shortcuts import render

from .rules import find_allowed_user


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return False


class WorkspaceAdapter(DefaultSocialAccountAdapter):
    """Apply the sign-in rule after Google has identified the person
    and before a session is created."""

    def is_open_for_signup(self, request, sociallogin):
        return False

    def pre_social_login(self, request, sociallogin):
        user = find_allowed_user(sociallogin.user.email, settings.WORKSPACE_DOMAIN)
        if user is None:
            response = render(request, "accounts/refused.html", status=403)
            raise ImmediateHttpResponse(response)
        if not sociallogin.is_existing:
            sociallogin.connect(request, user)
```

- [ ] **Step 4: Write the refusal page**

Create `accounts/templates/accounts/refused.html`:

```html
{% extends "base.html" %}
{% block title %}Sign-in refused{% endblock %}
{% block content %}
  <h1>Sign-in refused</h1>
  <p>This Google account is not on the list of people invited to the document portal.</p>
  <p>Ask an administrator to invite your work address, then try again.</p>
{% endblock %}
```

- [ ] **Step 5: Add allauth to the settings and URLs**

In `portal/settings.py`:

Add to `INSTALLED_APPS`, before `"accounts"`:

```python
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
```

Add to `MIDDLEWARE`, directly after `"django.contrib.messages.middleware.MessageMiddleware"`:

```python
    "allauth.account.middleware.AccountMiddleware",
```

Add at the end of the file:

```python
SITE_ID = 1

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

LOGIN_URL = "/accounts/google/login/"
LOGIN_REDIRECT_URL = "/"
ACCOUNT_LOGOUT_REDIRECT_URL = "/"

ACCOUNT_ADAPTER = "accounts.adapters.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "accounts.adapters.WorkspaceAdapter"
SOCIALACCOUNT_ONLY = True
ACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_LOGIN_ON_GET = True

SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": [
            {
                "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
                "secret": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
                "key": "",
            }
        ],
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"hd": WORKSPACE_DOMAIN, "prompt": "select_account"},
    }
}
```

The `hd` parameter only asks Google to show accounts on that domain. It is a convenience, not a protection; the protection is the rule in `accounts/rules.py`.

Replace `portal/urls.py`:

```python
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
]
```

- [ ] **Step 6: Migrate, check and run the tests**

```powershell
.venv\Scripts\python manage.py migrate
```

Expected: exit code 0; new migrations for `account`, `socialaccount` and `sites` are applied.

```powershell
.venv\Scripts\python manage.py check
```

Expected: `System check identified no issues`. If it warns that an allauth setting is deprecated or unknown, replace it with the name the installed version's documentation gives, and re-run.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (31 so far), exit code 0.

- [ ] **Step 7: Manual sign-in check (needs the school's Google credentials)**

Skip this step if the prerequisites are not yet available, and say so in the task report. It is repeated in Plan 4 before deployment.

1. The user creates `.env` from `.env.example` and fills in `WORKSPACE_DOMAIN`, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. In the Google Cloud console the OAuth client's authorised redirect URI is `http://localhost:8000/accounts/google/login/callback/`. Do not print or read back the secret.
2. Load the variables into the session and invite the user's own work address:

```powershell
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=.' } | ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
```

```powershell
.venv\Scripts\python manage.py invite <the user's work address> --administrator
```

```powershell
.venv\Scripts\python manage.py runserver
```

3. Open `http://localhost:8000/accounts/google/login/?next=/admin/`. Expected: Google's account chooser, then, after choosing the invited account, the Django admin. (Opening `/admin/` directly shows Django's own password form instead, and `/` is empty until Task 12.)
4. Sign out with the "Sign out" button, then open `http://localhost:8000/accounts/google/login/` and choose a Google account that was not invited. Expected: the "Sign-in refused" page.

- [ ] **Step 8: Commit**

```powershell
git add accounts portal tests/test_adapter.py
git status
git diff --staged
```

Confirm the staged diff contains no client ID, secret or real domain name.

```powershell
git commit -m "feat: Google Workspace sign-in limited to invited users" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 9: The audit log

**Files:**
- Create: `audit/__init__.py`, `audit/apps.py`, `audit/models.py`, `audit/services.py`, `audit/admin.py`, `audit/migrations/`
- Modify: `portal/settings.py`
- Test: `tests/test_audit.py`

The `student` link is added in Task 10, when the `Student` model exists.

- [ ] **Step 1: Create the app skeleton**

```powershell
.venv\Scripts\python manage.py startapp audit
```

Delete the generated `audit\views.py` and `audit\tests.py`. Add `"audit",` to the end of `INSTALLED_APPS` in `portal/settings.py`.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_audit.py`:

```python
import pytest

from accounts.models import User
from audit.models import AuditLog
from audit.services import record

pytestmark = pytest.mark.django_db


def test_record_writes_one_row():
    user = User.objects.create(email="staff@school.test")

    entry = record(user, AuditLog.Action.UPDATE, target="person", detail="birth date")

    assert AuditLog.objects.count() == 1
    assert entry.user == user
    assert entry.action == "update"
    assert entry.target == "person"
    assert entry.detail == "birth date"
    assert entry.at is not None


def test_rows_are_listed_newest_first():
    user = User.objects.create(email="staff@school.test")
    first = record(user, AuditLog.Action.VIEW)
    second = record(user, AuditLog.Action.VIEW)

    assert list(AuditLog.objects.all()) == [second, first]


def test_row_survives_deletion_of_the_user():
    user = User.objects.create(email="gone@school.test")
    record(user, AuditLog.Action.VIEW)

    user.delete()

    entry = AuditLog.objects.get()
    assert entry.user is None
    assert entry.user_email == "gone@school.test"
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_audit.py -q
```

Expected: FAIL, with an import error for `AuditLog`.

- [ ] **Step 4: Write the model and the service**

Replace `audit/models.py`:

```python
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """One row each time someone opens, changes or approves something."""

    class Action(models.TextChoices):
        VIEW = "view", "Viewed"
        CREATE = "create", "Created"
        UPDATE = "update", "Updated"
        DELETE = "delete", "Deleted"
        APPROVE = "approve", "Approved"

    at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    user_email = models.EmailField()
    action = models.CharField(max_length=20, choices=Action.choices)
    target = models.CharField(max_length=50, blank=True)
    detail = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-at", "-id"]

    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M} {self.user_email} {self.action} {self.target}"
```

Create `audit/services.py`:

```python
from .models import AuditLog


def record(user, action, target="", detail="", **links):
    """Write one audit row. `links` carries optional foreign keys such as student=..."""
    return AuditLog.objects.create(
        user=user,
        user_email=user.email,
        action=action,
        target=target,
        detail=detail,
        **links,
    )
```

`detail` names what kind of thing changed (for example "birth date"). It never holds the value itself, so the log does not become a second copy of personal data.

Replace `audit/admin.py`:

```python
from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("at", "user_email", "action", "target", "detail")
    list_filter = ("action", "target")
    search_fields = ("user_email",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
```

- [ ] **Step 5: Create the migration and run the tests**

```powershell
.venv\Scripts\python manage.py makemigrations audit
```

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (34 so far), exit code 0.

- [ ] **Step 6: Commit**

```powershell
git add audit portal/settings.py tests/test_audit.py
git status
git diff --staged
git commit -m "feat: audit log" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 10: The case record models

**Files:**
- Create: `cases/__init__.py`, `cases/apps.py`, `cases/models.py`, `cases/admin.py`, `cases/migrations/`
- Modify: `portal/settings.py`, `audit/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Create the app skeleton**

```powershell
.venv\Scripts\python manage.py startapp cases
```

Delete the generated `cases\tests.py`. Keep `cases\views.py`; it is filled in Task 12. Add `"cases",` to `INSTALLED_APPS` in `portal/settings.py`, before `"audit"`.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_models.py`:

```python
import datetime

import pytest
from django.db import IntegrityError

from audit.models import AuditLog
from audit.services import record
from accounts.models import User
from cases.models import (
    Application,
    BankAccount,
    Business,
    HistoryEntry,
    Person,
    School,
    Student,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    student = Student.objects.create(intake="2027-04")
    Person.objects.create(student=student, role=Person.Role.SELF, name_en="test student")
    return student


def test_person_name_is_stored_in_capitals_with_single_spaces(student):
    person = Person.objects.create(
        student=student, role=Person.Role.FATHER, name_en="  test   father  "
    )

    assert person.name_en == "TEST FATHER"


def test_applicant_is_the_person_with_role_self(student):
    Person.objects.create(student=student, role=Person.Role.MOTHER, name_en="Test Mother")

    assert student.applicant.name_en == "TEST STUDENT"
    assert str(student) == "TEST STUDENT (2027-04)"


def test_student_without_applicant_has_a_readable_name():
    student = Student.objects.create(intake="2027-04")

    assert student.applicant is None
    assert str(student) == "Unnamed student (2027-04)"


def test_a_student_can_have_only_one_applicant(student):
    with pytest.raises(IntegrityError):
        Person.objects.create(student=student, role=Person.Role.SELF, name_en="Second")


def test_sponsor_is_a_flag_on_a_person(student):
    mother = Person.objects.create(
        student=student, role=Person.Role.MOTHER, name_en="Test Mother", is_sponsor=True
    )

    assert student.sponsor == mother


def test_bank_account_and_business_belong_to_a_person(student):
    mother = Person.objects.create(student=student, role=Person.Role.MOTHER, name_en="M")
    account = BankAccount.objects.create(person=mother, bank="AYA Bank", account_number="000111")
    business = Business.objects.create(person=mother, name="Test Trading")

    assert list(mother.bank_accounts.all()) == [account]
    assert list(mother.businesses.all()) == [business]


def test_history_entries_are_ordered_by_start_date(student):
    later = HistoryEntry.objects.create(
        student=student,
        kind=HistoryEntry.Kind.EDUCATION,
        place_name="University",
        start_date=datetime.date(2021, 12, 1),
    )
    earlier = HistoryEntry.objects.create(
        student=student,
        kind=HistoryEntry.Kind.EDUCATION,
        place_name="Primary school",
        start_date=datetime.date(2007, 6, 1),
    )

    assert list(student.history.all()) == [earlier, later]


def test_a_student_applies_to_a_school_only_once(student):
    school = School.objects.create(name="Test School")
    Application.objects.create(student=student, school=school)

    with pytest.raises(IntegrityError):
        Application.objects.create(student=student, school=school)


def test_edo_cultural_center_is_seeded():
    assert School.objects.filter(name="Edo Cultural Center").exists()


def test_audit_row_can_point_at_a_student(student):
    user = User.objects.create(email="staff@school.test")

    entry = record(user, AuditLog.Action.VIEW, student=student)

    assert entry.student == student
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_models.py -q
```

Expected: FAIL, with an import error for `cases.models`.

- [ ] **Step 4: Write the models**

Replace `cases/models.py`:

```python
from django.db import models
from django.db.models import Q


class Student(models.Model):
    """One student's case. Facts about people live on Person."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUBMITTED = "submitted", "Submitted"
        CLOSED = "closed", "Closed"

    intake = models.CharField(max_length=20, help_text="For example 2027-04")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    passport_number = models.CharField(max_length=30, blank=True)
    passport_issue_date = models.DateField(null=True, blank=True)
    passport_expiry_date = models.DateField(null=True, blank=True)
    passport_authority = models.CharField(max_length=100, blank=True)
    place_of_birth = models.CharField(max_length=100, blank=True)
    study_purpose_ja = models.TextField("Reason for study (Japanese)", blank=True)
    plan_after_study = models.TextField(blank=True)
    exchange_rate = models.DecimalField(
        "Exchange rate (yen per kyat)", max_digits=12, decimal_places=6, null=True, blank=True
    )
    exchange_rate_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @property
    def applicant(self):
        # Loops over people.all() so a prefetch on the list page is reused.
        return next((p for p in self.people.all() if p.role == Person.Role.SELF), None)

    @property
    def sponsor(self):
        return next((p for p in self.people.all() if p.is_sponsor), None)

    def __str__(self):
        applicant = self.applicant
        name = applicant.name_en if applicant else "Unnamed student"
        return f"{name} ({self.intake})"


class Person(models.Model):
    """Everyone in a case, including the student. The sponsor is a person
    with is_sponsor set, never a separate record."""

    class Role(models.TextChoices):
        SELF = "self", "Student"
        FATHER = "father", "Father"
        MOTHER = "mother", "Mother"
        SIBLING = "sibling", "Sibling"
        OTHER = "other", "Other"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    class MaritalStatus(models.TextChoices):
        SINGLE = "single", "Single"
        MARRIED = "married", "Married"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="people")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_sponsor = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(
        default=0, help_text="Position in family lists. Set automatically; change to reorder."
    )
    name_en = models.CharField("Name (English)", max_length=200)
    national_id = models.CharField("National ID number", max_length=50, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True)
    father_name = models.CharField("Father's name", max_length=200, blank=True)
    ethnicity = models.CharField(max_length=50, blank=True)
    religion = models.CharField(max_length=50, blank=True)
    occupation = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=50, blank=True)
    marital_status = models.CharField(max_length=10, choices=MaritalStatus.choices, blank=True)
    annual_income = models.DecimalField(
        "Annual income (kyat)", max_digits=16, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["student"], condition=Q(role="self"), name="one_applicant_per_student"
            )
        ]
        verbose_name_plural = "people"

    def save(self, *args, **kwargs):
        self.name_en = " ".join(self.name_en.upper().split())
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name_en} ({self.get_role_display()})"


class HistoryEntry(models.Model):
    """Schooling, Japanese study, employment and past visits to Japan."""

    class Kind(models.TextChoices):
        EDUCATION = "education", "Education"
        JAPANESE_STUDY = "japanese_study", "Japanese study"
        EMPLOYMENT = "employment", "Employment"
        JAPAN_ENTRY = "japan_entry", "Visit to Japan"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="history")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    place_name = models.CharField("School, company or purpose", max_length=200)
    address = models.CharField(max_length=300, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    ongoing = models.BooleanField(default=False)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["start_date", "id"]
        verbose_name_plural = "history entries"

    def __str__(self):
        return f"{self.get_kind_display()}: {self.place_name}"


class BankAccount(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="bank_accounts")
    bank = models.CharField(max_length=100)
    account_number = models.CharField(max_length=50)
    account_type = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.bank} account"


class Business(models.Model):
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="businesses")
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    licence_number = models.CharField(max_length=50, blank=True)

    class Meta:
        verbose_name_plural = "businesses"

    def __str__(self):
        return self.name


class School(models.Model):
    name = models.CharField(max_length=200, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Application(models.Model):
    """A student applying to one school."""

    class Status(models.TextChoices):
        PREPARING = "preparing", "Preparing"
        SUBMITTED = "submitted", "Submitted"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="applications")
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="applications")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREPARING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["student", "school"], name="one_application_per_school")
        ]

    def __str__(self):
        return f"{self.student} to {self.school}"
```

- [ ] **Step 5: Link the audit log to a student**

In `audit/models.py`, add this field to `AuditLog`, directly below `action`:

```python
    student = models.ForeignKey(
        "cases.Student", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
```

- [ ] **Step 6: Create the migrations**

```powershell
.venv\Scripts\python manage.py makemigrations cases audit
```

Expected: `cases\migrations\0001_initial.py` and a second migration in `audit\migrations\`.

- [ ] **Step 7: Seed Edo Cultural Center**

```powershell
.venv\Scripts\python manage.py makemigrations cases --empty --name seed_school
```

Replace the generated `cases/migrations/0002_seed_school.py` with:

```python
from django.db import migrations


def add_school(apps, schema_editor):
    School = apps.get_model("cases", "School")
    School.objects.get_or_create(name="Edo Cultural Center")


def remove_school(apps, schema_editor):
    School = apps.get_model("cases", "School")
    School.objects.filter(name="Edo Cultural Center", applications__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("cases", "0001_initial")]
    operations = [migrations.RunPython(add_school, remove_school)]
```

- [ ] **Step 8: Write the admin**

Replace `cases/admin.py`:

```python
from django.contrib import admin

from .models import School

# Only setup data is in the admin. Student data is edited on the case
# record screen, where every view and change is written to the audit log.
admin.site.register(School)
```

- [ ] **Step 9: Migrate and run the tests**

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (44 so far), exit code 0.

- [ ] **Step 10: Commit**

```powershell
git add cases audit portal/settings.py tests/test_models.py
git status
git diff --staged
git commit -m "feat: case record models and the first school" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 11: Default family order

Family lists are ordered father, mother, then everyone else from oldest to youngest. Staff can change the order by editing `sort_order`.

**Files:**
- Create: `cases/ordering.py`
- Test: `tests/test_ordering.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_ordering.py`:

```python
import datetime

import pytest

from cases.models import Person, Student
from cases.ordering import apply_default_order, default_order

pytestmark = pytest.mark.django_db


def person(student, role, name, born=None):
    return Person.objects.create(student=student, role=role, name_en=name, birth_date=born)


@pytest.fixture
def student():
    return Student.objects.create(intake="2027-04")


def test_father_then_mother_then_others_oldest_first(student):
    person(student, Person.Role.SELF, "Student", datetime.date(2002, 6, 1))
    younger = person(student, Person.Role.SIBLING, "Younger", datetime.date(2006, 11, 15))
    mother = person(student, Person.Role.MOTHER, "Mother", datetime.date(1971, 10, 29))
    older = person(student, Person.Role.SIBLING, "Older", datetime.date(1999, 1, 1))
    father = person(student, Person.Role.FATHER, "Father", datetime.date(1973, 12, 30))

    assert default_order(student.people.all()) == [father, mother, older, younger]


def test_the_student_is_not_part_of_the_family_list(student):
    applicant = person(student, Person.Role.SELF, "Student")

    assert applicant not in default_order(student.people.all())


def test_people_without_a_birth_date_come_last(student):
    unknown = person(student, Person.Role.SIBLING, "Unknown")
    known = person(student, Person.Role.SIBLING, "Known", datetime.date(2005, 1, 1))

    assert default_order(student.people.all()) == [known, unknown]


def test_apply_default_order_numbers_the_family_from_one(student):
    applicant = person(student, Person.Role.SELF, "Student")
    sibling = person(student, Person.Role.SIBLING, "Sibling", datetime.date(2005, 1, 1))
    father = person(student, Person.Role.FATHER, "Father", datetime.date(1970, 1, 1))

    apply_default_order(student)

    for p in (applicant, sibling, father):
        p.refresh_from_db()
    assert (applicant.sort_order, father.sort_order, sibling.sort_order) == (0, 1, 2)
    assert list(student.people.all()) == [applicant, father, sibling]
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_ordering.py -q
```

Expected: FAIL, with an import error for `cases.ordering`.

- [ ] **Step 3: Write the implementation**

Create `cases/ordering.py`:

```python
"""The default order of family members: father, mother, then everyone
else from oldest to youngest. People without a birth date come last."""

import datetime

from .models import Person

_ROLE_RANK = {Person.Role.FATHER: 0, Person.Role.MOTHER: 1}


def default_order(people):
    """Return the family members (not the student) in default order."""
    family = [p for p in people if p.role != Person.Role.SELF]

    def key(p):
        return (
            _ROLE_RANK.get(p.role, 2),
            p.birth_date is None,
            p.birth_date or datetime.date.max,
            p.pk or 0,
        )

    return sorted(family, key=key)


def apply_default_order(student):
    """Number the family 1..n in default order. The student keeps 0."""
    for position, person in enumerate(default_order(student.people.all()), start=1):
        if person.sort_order != position:
            person.sort_order = position
            person.save(update_fields=["sort_order"])
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_ordering.py -q
```

Expected: `4 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add cases/ordering.py tests/test_ordering.py
git status
git diff --staged
git commit -m "feat: default family order" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 12: Student list and new student

**Files:**
- Create: `cases/forms.py`, `cases/urls.py`, `cases/templates/cases/student_list.html`, `cases/templates/cases/student_new.html`
- Modify: `cases/views.py` (replace entirely), `portal/urls.py`
- Test: `tests/test_views.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_views.py`:

```python
import pytest
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from cases.models import Person, Student

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return User.objects.create(email="staff@school.test")


@pytest.fixture
def signed_in(client, user):
    client.force_login(user)
    return client


def make_student(name, intake="2027-04", passport=""):
    student = Student.objects.create(intake=intake, passport_number=passport)
    Person.objects.create(student=student, role=Person.Role.SELF, name_en=name)
    return student


def test_student_list_requires_sign_in(client):
    response = client.get(reverse("cases:student_list"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/google/login/")


def test_student_list_shows_students(signed_in):
    make_student("First Student")
    make_student("Second Student")

    response = signed_in.get(reverse("cases:student_list"))

    assert response.status_code == 200
    assert b"FIRST STUDENT" in response.content
    assert b"SECOND STUDENT" in response.content


def test_student_list_searches_by_name_and_passport(signed_in):
    make_student("Alpha Person", passport="MA000001")
    make_student("Beta Person", passport="MB000002")

    by_name = signed_in.get(reverse("cases:student_list"), {"q": "alpha"})
    by_passport = signed_in.get(reverse("cases:student_list"), {"q": "MB0000"})

    assert b"ALPHA PERSON" in by_name.content and b"BETA PERSON" not in by_name.content
    assert b"BETA PERSON" in by_passport.content and b"ALPHA PERSON" not in by_passport.content


def test_student_list_filters_by_intake(signed_in):
    make_student("April Student", intake="2027-04")
    make_student("October Student", intake="2027-10")

    response = signed_in.get(reverse("cases:student_list"), {"intake": "2027-10"})

    assert b"OCTOBER STUDENT" in response.content
    assert b"APRIL STUDENT" not in response.content


def test_new_student_creates_the_case_and_its_applicant(signed_in, user):
    response = signed_in.post(
        reverse("cases:student_new"), {"name_en": "new student", "intake": "2027-04"}
    )

    student = Student.objects.get()
    assert response.status_code == 302
    assert response["Location"] == reverse("cases:student_detail", args=[student.pk])
    assert student.applicant.name_en == "NEW STUDENT"
    entry = AuditLog.objects.get()
    assert (entry.user, entry.action, entry.student, entry.target) == (
        user,
        "create",
        student,
        "student",
    )


def test_new_student_requires_a_name(signed_in):
    response = signed_in.post(reverse("cases:student_new"), {"name_en": "", "intake": "2027-04"})

    assert response.status_code == 200
    assert Student.objects.count() == 0
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_views.py -q
```

Expected: FAIL, with `NoReverseMatch` or "'cases' is not a registered namespace".

- [ ] **Step 3: Write the form**

Create `cases/forms.py`:

```python
from django import forms


class StudentCreateForm(forms.Form):
    name_en = forms.CharField(label="Student name (English)", max_length=200)
    intake = forms.CharField(label="Intake", max_length=20, help_text="For example 2027-04")
```

- [ ] **Step 4: Write the views**

Replace `cases/views.py`:

```python
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect
from django.views.generic import FormView, ListView

from audit.models import AuditLog
from audit.services import record

from .forms import StudentCreateForm
from .models import Person, Student


class StudentListView(LoginRequiredMixin, ListView):
    template_name = "cases/student_list.html"
    context_object_name = "students"
    paginate_by = 50

    def get_queryset(self):
        students = Student.objects.prefetch_related("people")
        q = self.request.GET.get("q", "").strip()
        intake = self.request.GET.get("intake", "").strip()
        if q:
            students = students.filter(
                Q(people__role=Person.Role.SELF, people__name_en__icontains=q)
                | Q(passport_number__icontains=q)
            ).distinct()
        if intake:
            students = students.filter(intake=intake)
        return students

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["intake"] = self.request.GET.get("intake", "")
        context["intakes"] = (
            Student.objects.order_by("-intake").values_list("intake", flat=True).distinct()
        )
        return context


class StudentCreateView(LoginRequiredMixin, FormView):
    template_name = "cases/student_new.html"
    form_class = StudentCreateForm

    def form_valid(self, form):
        with transaction.atomic():
            student = Student.objects.create(intake=form.cleaned_data["intake"].strip())
            Person.objects.create(
                student=student, role=Person.Role.SELF, name_en=form.cleaned_data["name_en"]
            )
            record(self.request.user, AuditLog.Action.CREATE, target="student", student=student)
        return redirect("cases:student_detail", pk=student.pk)
```

- [ ] **Step 5: Write the URLs**

Create `cases/urls.py`. The detail route points at the list view for now so that `reverse` works; Task 13 replaces it.

```python
from django.urls import path

from . import views

app_name = "cases"

urlpatterns = [
    path("", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_new"),
    path("students/<int:pk>/", views.StudentListView.as_view(), name="student_detail"),
]
```

In `portal/urls.py`, add as the last entry of `urlpatterns`:

```python
    path("", include("cases.urls")),
```

- [ ] **Step 6: Write the templates**

Create `cases/templates/cases/student_list.html`:

```html
{% extends "base.html" %}
{% block title %}Students{% endblock %}
{% block content %}
  <h1>Students</h1>
  <form method="get">
    <input type="search" name="q" value="{{ q }}" placeholder="Name or passport number" aria-label="Search">
    <select name="intake" aria-label="Intake">
      <option value="">All intakes</option>
      {% for value in intakes %}
        <option value="{{ value }}" {% if value == intake %}selected{% endif %}>{{ value }}</option>
      {% endfor %}
    </select>
    <button type="submit">Search</button>
    <a class="button" href="{% url 'cases:student_new' %}">Add student</a>
  </form>
  <table>
    <thead><tr><th>Name</th><th>Intake</th><th>Status</th><th>Passport</th></tr></thead>
    <tbody>
      {% for student in students %}
        <tr>
          <td><a href="{% url 'cases:student_detail' student.pk %}">{{ student.applicant.name_en|default:"Unnamed student" }}</a></td>
          <td>{{ student.intake }}</td>
          <td>{{ student.get_status_display }}</td>
          <td>{{ student.passport_number }}</td>
        </tr>
      {% empty %}
        <tr><td colspan="4" class="muted">No students found.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  {% if is_paginated %}
    <p>
      {% if page_obj.has_previous %}<a href="?page={{ page_obj.previous_page_number }}&q={{ q|urlencode }}&intake={{ intake|urlencode }}">Previous</a>{% endif %}
      Page {{ page_obj.number }} of {{ page_obj.paginator.num_pages }}
      {% if page_obj.has_next %}<a href="?page={{ page_obj.next_page_number }}&q={{ q|urlencode }}&intake={{ intake|urlencode }}">Next</a>{% endif %}
    </p>
  {% endif %}
{% endblock %}
```

Create `cases/templates/cases/student_new.html`:

```html
{% extends "base.html" %}
{% block title %}Add student{% endblock %}
{% block content %}
  <h1>Add student</h1>
  <form method="post">
    {% csrf_token %}
    {{ form.as_p }}
    <button type="submit">Create</button>
    <a class="button" href="{% url 'cases:student_list' %}">Cancel</a>
  </form>
{% endblock %}
```

- [ ] **Step 7: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (54 so far), exit code 0.

- [ ] **Step 8: Commit**

```powershell
git add cases portal/urls.py tests/test_views.py
git status
git diff --staged
git commit -m "feat: student list and new student" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 13: The case record screen

One screen shows the whole case. Each part (people, history, bank accounts, businesses, applications) is added, edited and deleted through one shared set of views, chosen by a `kind` in the URL.

**Files:**
- Modify: `cases/forms.py`, `cases/views.py`, `cases/urls.py`
- Create: `cases/templates/cases/student_detail.html`, `cases/templates/cases/student_form.html`, `cases/templates/cases/child_form.html`, `cases/templates/cases/child_confirm_delete.html`
- Test: `tests/test_views.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_views.py`:

```python
from cases.models import Application, BankAccount, School  # noqa: E402


def detail(student):
    return reverse("cases:student_detail", args=[student.pk])


def test_case_record_shows_the_case_and_logs_the_view(signed_in, user):
    student = make_student("Case Student")
    Person.objects.create(student=student, role=Person.Role.FATHER, name_en="Case Father")

    response = signed_in.get(detail(student))

    assert response.status_code == 200
    assert b"CASE STUDENT" in response.content
    assert b"CASE FATHER" in response.content
    entry = AuditLog.objects.get()
    assert (entry.user, entry.action, entry.student) == (user, "view", student)


def test_case_record_requires_sign_in(client):
    student = make_student("Case Student")

    assert client.get(detail(student)).status_code == 302


def test_edit_student_updates_passport_details(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-10", "status": "active", "passport_number": "MX123456"},
    )

    student.refresh_from_db()
    assert response.status_code == 302
    assert (student.intake, student.passport_number) == ("2027-10", "MX123456")
    assert AuditLog.objects.filter(action="update", target="student").count() == 1


def test_add_person_puts_them_in_default_family_order(signed_in):
    student = make_student("Case Student")
    add = reverse("cases:child_add", args=[student.pk, "person"])

    signed_in.post(add, {"role": "sibling", "name_en": "Sibling", "birth_date": "2005-01-01", "sort_order": 0})
    signed_in.post(add, {"role": "father", "name_en": "Father", "birth_date": "1970-01-01", "sort_order": 0})

    names = [p.name_en for p in student.people.exclude(role="self")]
    assert names == ["FATHER", "SIBLING"]
    assert AuditLog.objects.filter(action="create", target="person").count() == 2


def test_second_applicant_is_rejected_with_a_form_error(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:child_add", args=[student.pk, "person"]),
        {"role": "self", "name_en": "Another", "sort_order": 0},
    )

    assert response.status_code == 200
    assert b"already has a student record" in response.content
    assert student.people.count() == 1


def test_edit_person(signed_in):
    student = make_student("Case Student")
    father = Person.objects.create(student=student, role="father", name_en="Father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "Father", "occupation": "Merchant", "sort_order": 1},
    )

    father.refresh_from_db()
    assert father.occupation == "Merchant"


def test_changing_a_birth_date_reorders_the_family(signed_in):
    student = make_student("Case Student")
    add = reverse("cases:child_add", args=[student.pk, "person"])
    signed_in.post(add, {"role": "sibling", "name_en": "First", "birth_date": "2001-01-01", "sort_order": 0})
    signed_in.post(add, {"role": "sibling", "name_en": "Second", "birth_date": "2005-01-01", "sort_order": 0})
    second = student.people.get(name_en="SECOND")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", second.pk]),
        {"role": "sibling", "name_en": "Second", "birth_date": "1999-01-01", "sort_order": second.sort_order},
    )

    names = [p.name_en for p in student.people.exclude(role="self")]
    assert names == ["SECOND", "FIRST"]


def test_the_applicant_cannot_change_role(signed_in):
    student = make_student("Case Student")
    applicant = student.applicant

    response = signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", applicant.pk]),
        {"role": "sibling", "name_en": "Case Student", "sort_order": 0},
    )

    applicant.refresh_from_db()
    assert response.status_code == 200
    assert b"cannot change role" in response.content
    assert applicant.role == "self"


def test_bank_account_can_only_be_given_to_a_person_in_this_case(signed_in):
    student = make_student("Case Student")
    mother = Person.objects.create(student=student, role="mother", name_en="Mother")
    outsider = Person.objects.create(
        student=make_student("Other Student"), role="mother", name_en="Outsider"
    )
    add = reverse("cases:child_add", args=[student.pk, "bank"])

    refused = signed_in.post(add, {"person": outsider.pk, "bank": "AYA Bank", "account_number": "1"})
    accepted = signed_in.post(add, {"person": mother.pk, "bank": "AYA Bank", "account_number": "2"})

    assert refused.status_code == 200
    assert accepted.status_code == 302
    assert list(BankAccount.objects.values_list("person", flat=True)) == [mother.pk]


def test_add_application_and_reject_a_duplicate(signed_in):
    student = make_student("Case Student")
    school = School.objects.get(name="Edo Cultural Center")
    add = reverse("cases:child_add", args=[student.pk, "application"])

    first = signed_in.post(add, {"school": school.pk, "status": "preparing"})
    second = signed_in.post(add, {"school": school.pk, "status": "preparing"})

    assert first.status_code == 302
    assert second.status_code == 200
    assert b"already applying to this school" in second.content
    assert Application.objects.count() == 1


def test_child_of_another_student_cannot_be_edited_through_this_case(signed_in):
    student = make_student("Case Student")
    other_person = Person.objects.create(
        student=make_student("Other Student"), role="father", name_en="Other Father"
    )

    response = signed_in.get(
        reverse("cases:child_edit", args=[student.pk, "person", other_person.pk])
    )

    assert response.status_code == 404


def test_delete_person_logs_it(signed_in):
    student = make_student("Case Student")
    sibling = Person.objects.create(student=student, role="sibling", name_en="Sibling")

    response = signed_in.post(
        reverse("cases:child_delete", args=[student.pk, "person", sibling.pk])
    )

    assert response.status_code == 302
    assert not Person.objects.filter(pk=sibling.pk).exists()
    assert AuditLog.objects.filter(action="delete", target="person").count() == 1


def test_the_applicant_cannot_be_deleted(signed_in):
    student = make_student("Case Student")

    response = signed_in.post(
        reverse("cases:child_delete", args=[student.pk, "person", student.applicant.pk])
    )

    assert response.status_code == 404
    assert student.people.count() == 1


def test_unknown_kind_is_not_found(signed_in):
    student = make_student("Case Student")

    response = signed_in.get(reverse("cases:child_add", args=[student.pk, "nonsense"]))

    assert response.status_code == 404
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_views.py -q
```

Expected: FAIL, with `NoReverseMatch` for `student_edit` and `child_add`.

- [ ] **Step 3: Write the forms**

Replace `cases/forms.py`:

```python
from django import forms

from .models import Application, BankAccount, Business, HistoryEntry, Person, Student


def _date():
    return forms.DateInput(attrs={"type": "date"})


class StudentCreateForm(forms.Form):
    name_en = forms.CharField(label="Student name (English)", max_length=200)
    intake = forms.CharField(label="Intake", max_length=20, help_text="For example 2027-04")


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "intake",
            "status",
            "passport_number",
            "passport_issue_date",
            "passport_expiry_date",
            "passport_authority",
            "place_of_birth",
            "study_purpose_ja",
            "plan_after_study",
            "exchange_rate",
            "exchange_rate_date",
        ]
        widgets = {
            "passport_issue_date": _date(),
            "passport_expiry_date": _date(),
            "exchange_rate_date": _date(),
        }


class StudentScopedForm(forms.ModelForm):
    """Base for forms that add or edit one part of a student's case."""

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        if "person" in self.fields:
            # Only people in this case can hold its accounts and businesses.
            self.fields["person"].queryset = student.people.all()

    def save(self, commit=True):
        obj = super().save(commit=False)
        if hasattr(obj, "student_id") and obj.student_id is None:
            obj.student = self.student
        if commit:
            obj.save()
        return obj


class PersonForm(StudentScopedForm):
    class Meta:
        model = Person
        fields = [
            "role",
            "name_en",
            "is_sponsor",
            "national_id",
            "birth_date",
            "gender",
            "father_name",
            "ethnicity",
            "religion",
            "occupation",
            "address",
            "phone",
            "marital_status",
            "annual_income",
            "sort_order",
        ]
        widgets = {"birth_date": _date()}

    def clean_role(self):
        role = self.cleaned_data["role"]
        was_applicant = bool(self.instance.pk) and self.instance.role == Person.Role.SELF
        if was_applicant and role != Person.Role.SELF:
            raise forms.ValidationError("The student's own record cannot change role.")
        if role == Person.Role.SELF:
            others = self.student.people.filter(role=Person.Role.SELF)
            if self.instance.pk:
                others = others.exclude(pk=self.instance.pk)
            if others.exists():
                raise forms.ValidationError("This case already has a student record.")
        return role


class HistoryEntryForm(StudentScopedForm):
    class Meta:
        model = HistoryEntry
        fields = ["kind", "place_name", "address", "start_date", "end_date", "ongoing", "note"]
        widgets = {"start_date": _date(), "end_date": _date()}


class BankAccountForm(StudentScopedForm):
    class Meta:
        model = BankAccount
        fields = ["person", "bank", "account_number", "account_type"]


class BusinessForm(StudentScopedForm):
    class Meta:
        model = Business
        fields = ["person", "name", "address", "licence_number"]


class ApplicationForm(StudentScopedForm):
    class Meta:
        model = Application
        fields = ["school", "status"]

    def clean_school(self):
        school = self.cleaned_data["school"]
        others = self.student.applications.filter(school=school)
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise forms.ValidationError("This student is already applying to this school.")
        return school
```

- [ ] **Step 4: Write the views**

Replace `cases/views.py`:

```python
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, UpdateView

from audit.models import AuditLog
from audit.services import record

from .forms import (
    ApplicationForm,
    BankAccountForm,
    BusinessForm,
    HistoryEntryForm,
    PersonForm,
    StudentCreateForm,
    StudentForm,
)
from .models import Application, BankAccount, Business, HistoryEntry, Person, Student
from .ordering import apply_default_order

# The parts of a case that are added, edited and deleted on the case record.
# kind in the URL -> (model, form, label shown to staff)
KINDS = {
    "person": (Person, PersonForm, "person"),
    "history": (HistoryEntry, HistoryEntryForm, "history entry"),
    "bank": (BankAccount, BankAccountForm, "bank account"),
    "business": (Business, BusinessForm, "business"),
    "application": (Application, ApplicationForm, "application"),
}
_HELD_BY_PERSON = (BankAccount, Business)


class StudentListView(LoginRequiredMixin, ListView):
    template_name = "cases/student_list.html"
    context_object_name = "students"
    paginate_by = 50

    def get_queryset(self):
        students = Student.objects.prefetch_related("people")
        q = self.request.GET.get("q", "").strip()
        intake = self.request.GET.get("intake", "").strip()
        if q:
            students = students.filter(
                Q(people__role=Person.Role.SELF, people__name_en__icontains=q)
                | Q(passport_number__icontains=q)
            ).distinct()
        if intake:
            students = students.filter(intake=intake)
        return students

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        context["intake"] = self.request.GET.get("intake", "")
        context["intakes"] = (
            Student.objects.order_by("-intake").values_list("intake", flat=True).distinct()
        )
        return context


class StudentCreateView(LoginRequiredMixin, FormView):
    template_name = "cases/student_new.html"
    form_class = StudentCreateForm

    def form_valid(self, form):
        with transaction.atomic():
            student = Student.objects.create(intake=form.cleaned_data["intake"].strip())
            Person.objects.create(
                student=student, role=Person.Role.SELF, name_en=form.cleaned_data["name_en"]
            )
            record(self.request.user, AuditLog.Action.CREATE, target="student", student=student)
        return redirect("cases:student_detail", pk=student.pk)


class StudentDetailView(LoginRequiredMixin, DetailView):
    model = Student
    template_name = "cases/student_detail.html"
    context_object_name = "student"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        student = self.object
        context["people"] = student.people.all()
        context["history"] = student.history.all()
        context["bank_accounts"] = BankAccount.objects.filter(
            person__student=student
        ).select_related("person")
        context["businesses"] = Business.objects.filter(person__student=student).select_related(
            "person"
        )
        context["applications"] = student.applications.select_related("school")
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        record(request.user, AuditLog.Action.VIEW, target="student", student=self.object)
        return response


class StudentUpdateView(LoginRequiredMixin, UpdateView):
    model = Student
    form_class = StudentForm
    template_name = "cases/student_form.html"
    context_object_name = "student"

    def form_valid(self, form):
        self.object = form.save()
        record(
            self.request.user,
            AuditLog.Action.UPDATE,
            target="student",
            detail=", ".join(form.changed_data)[:200],
            student=self.object,
        )
        return redirect("cases:student_detail", pk=self.object.pk)


class ChildMixin(LoginRequiredMixin):
    """Shared by the add, edit and delete views for one part of a case."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if kwargs["kind"] not in KINDS:
            raise Http404("Unknown part of a case")
        self.kind = kwargs["kind"]
        # Not form_class: the delete view must keep Django's empty confirm form.
        self.model, self.child_form_class, self.kind_label = KINDS[self.kind]
        self.student = get_object_or_404(Student, pk=kwargs["student_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        # Only rows that belong to the student in the URL.
        if self.model in _HELD_BY_PERSON:
            return self.model.objects.filter(person__student=self.student)
        return self.model.objects.filter(student=self.student)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["student"] = self.student
        context["kind_label"] = self.kind_label
        return context

    def get_success_url(self):
        return reverse("cases:student_detail", args=[self.student.pk])

    def log(self, action, detail=""):
        record(
            self.request.user, action, target=self.kind, detail=detail[:200], student=self.student
        )


class ChildFormMixin(ChildMixin):
    template_name = "cases/child_form.html"

    def get_form_class(self):
        return self.child_form_class

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["student"] = self.student
        return kwargs


class ChildCreateView(ChildFormMixin, CreateView):
    def form_valid(self, form):
        self.object = form.save()
        if self.model is Person:
            apply_default_order(self.student)
        self.log(AuditLog.Action.CREATE)
        return redirect(self.get_success_url())


class ChildUpdateView(ChildFormMixin, UpdateView):
    def form_valid(self, form):
        self.object = form.save()
        changed = set(form.changed_data)
        # A new birth date or role re-orders the family, unless the order
        # itself was set by hand in the same edit.
        if self.model is Person and changed & {"birth_date", "role"} and "sort_order" not in changed:
            apply_default_order(self.student)
        self.log(AuditLog.Action.UPDATE, ", ".join(form.changed_data))
        return redirect(self.get_success_url())


class ChildDeleteView(ChildMixin, DeleteView):
    template_name = "cases/child_confirm_delete.html"

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.model is Person:
            # The student's own record is removed only with the whole case.
            queryset = queryset.exclude(role=Person.Role.SELF)
        return queryset

    def form_valid(self, form):
        self.object.delete()
        self.log(AuditLog.Action.DELETE)
        return redirect(self.get_success_url())
```

`detail` in the audit log lists the names of the changed fields, never their values.

- [ ] **Step 5: Write the URLs**

Replace `cases/urls.py`:

```python
from django.urls import path

from . import views

app_name = "cases"

urlpatterns = [
    path("", views.StudentListView.as_view(), name="student_list"),
    path("students/new/", views.StudentCreateView.as_view(), name="student_new"),
    path("students/<int:pk>/", views.StudentDetailView.as_view(), name="student_detail"),
    path("students/<int:pk>/edit/", views.StudentUpdateView.as_view(), name="student_edit"),
    path(
        "students/<int:student_pk>/<str:kind>/new/",
        views.ChildCreateView.as_view(),
        name="child_add",
    ),
    path(
        "students/<int:student_pk>/<str:kind>/<int:pk>/edit/",
        views.ChildUpdateView.as_view(),
        name="child_edit",
    ),
    path(
        "students/<int:student_pk>/<str:kind>/<int:pk>/delete/",
        views.ChildDeleteView.as_view(),
        name="child_delete",
    ),
]
```

- [ ] **Step 6: Write the templates**

Create `cases/templates/cases/student_detail.html`:

```html
{% extends "base.html" %}
{% block title %}{{ student }}{% endblock %}
{% block content %}
  <p><a href="{% url 'cases:student_list' %}">All students</a></p>
  <h1>{{ student.applicant.name_en|default:"Unnamed student" }}</h1>
  <p class="muted">Intake {{ student.intake }} · {{ student.get_status_display }}</p>

  <h2>Case details</h2>
  <table>
    <tr><th>Passport number</th><td>{{ student.passport_number }}</td></tr>
    <tr><th>Issued / expires</th><td>{{ student.passport_issue_date|date:"Y-m-d" }} / {{ student.passport_expiry_date|date:"Y-m-d" }}</td></tr>
    <tr><th>Issuing authority</th><td>{{ student.passport_authority }}</td></tr>
    <tr><th>Place of birth</th><td>{{ student.place_of_birth }}</td></tr>
    <tr><th>Exchange rate</th><td>{{ student.exchange_rate|default_if_none:"" }} {% if student.exchange_rate_date %}({{ student.exchange_rate_date|date:"Y-m-d" }}){% endif %}</td></tr>
  </table>
  <p><a class="button" href="{% url 'cases:student_edit' student.pk %}">Edit case details</a></p>

  <h2>People</h2>
  <table>
    <thead><tr><th>Name</th><th>Role</th><th>Born</th><th>ID number</th><th>Occupation</th><th></th></tr></thead>
    <tbody>
      {% for person in people %}
        <tr>
          <td>{{ person.name_en }}{% if person.is_sponsor %} <span class="muted">(sponsor)</span>{% endif %}</td>
          <td>{{ person.get_role_display }}</td>
          <td>{{ person.birth_date|date:"Y-m-d" }}</td>
          <td>{{ person.national_id }}</td>
          <td>{{ person.occupation }}</td>
          <td>
            <a href="{% url 'cases:child_edit' student.pk 'person' person.pk %}">Edit</a>
            {% if person.role != "self" %}· <a href="{% url 'cases:child_delete' student.pk 'person' person.pk %}">Delete</a>{% endif %}
          </td>
        </tr>
      {% endfor %}
    </tbody>
  </table>
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'person' %}">Add person</a></p>

  <h2>History</h2>
  <table>
    <thead><tr><th>Kind</th><th>Name</th><th>Address</th><th>From</th><th>To</th><th></th></tr></thead>
    <tbody>
      {% for entry in history %}
        <tr>
          <td>{{ entry.get_kind_display }}</td>
          <td>{{ entry.place_name }}</td>
          <td>{{ entry.address }}</td>
          <td>{{ entry.start_date|date:"Y-m" }}</td>
          <td>{% if entry.ongoing %}Until now{% else %}{{ entry.end_date|date:"Y-m" }}{% endif %}</td>
          <td>
            <a href="{% url 'cases:child_edit' student.pk 'history' entry.pk %}">Edit</a>
            · <a href="{% url 'cases:child_delete' student.pk 'history' entry.pk %}">Delete</a>
          </td>
        </tr>
      {% empty %}
        <tr><td colspan="6" class="muted">Nothing entered yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'history' %}">Add history entry</a></p>

  <h2>Bank accounts</h2>
  <table>
    <thead><tr><th>Holder</th><th>Bank</th><th>Account number</th><th>Type</th><th></th></tr></thead>
    <tbody>
      {% for account in bank_accounts %}
        <tr>
          <td>{{ account.person.name_en }}</td>
          <td>{{ account.bank }}</td>
          <td>{{ account.account_number }}</td>
          <td>{{ account.account_type }}</td>
          <td>
            <a href="{% url 'cases:child_edit' student.pk 'bank' account.pk %}">Edit</a>
            · <a href="{% url 'cases:child_delete' student.pk 'bank' account.pk %}">Delete</a>
          </td>
        </tr>
      {% empty %}
        <tr><td colspan="5" class="muted">Nothing entered yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'bank' %}">Add bank account</a></p>

  <h2>Businesses</h2>
  <table>
    <thead><tr><th>Owner</th><th>Name</th><th>Address</th><th>Licence</th><th></th></tr></thead>
    <tbody>
      {% for business in businesses %}
        <tr>
          <td>{{ business.person.name_en }}</td>
          <td>{{ business.name }}</td>
          <td>{{ business.address }}</td>
          <td>{{ business.licence_number }}</td>
          <td>
            <a href="{% url 'cases:child_edit' student.pk 'business' business.pk %}">Edit</a>
            · <a href="{% url 'cases:child_delete' student.pk 'business' business.pk %}">Delete</a>
          </td>
        </tr>
      {% empty %}
        <tr><td colspan="5" class="muted">Nothing entered yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'business' %}">Add business</a></p>

  <h2>Applications</h2>
  <table>
    <thead><tr><th>School</th><th>Status</th><th></th></tr></thead>
    <tbody>
      {% for application in applications %}
        <tr>
          <td>{{ application.school.name }}</td>
          <td>{{ application.get_status_display }}</td>
          <td>
            <a href="{% url 'cases:child_edit' student.pk 'application' application.pk %}">Edit</a>
            · <a href="{% url 'cases:child_delete' student.pk 'application' application.pk %}">Delete</a>
          </td>
        </tr>
      {% empty %}
        <tr><td colspan="3" class="muted">Not applying to any school yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'application' %}">Add application</a></p>
{% endblock %}
```

Create `cases/templates/cases/student_form.html`:

```html
{% extends "base.html" %}
{% block title %}Edit case details{% endblock %}
{% block content %}
  <h1>Edit case details</h1>
  <form method="post">
    {% csrf_token %}
    {{ form.as_p }}
    <button type="submit">Save</button>
    <a class="button" href="{% url 'cases:student_detail' student.pk %}">Cancel</a>
  </form>
{% endblock %}
```

Create `cases/templates/cases/child_form.html`:

```html
{% extends "base.html" %}
{% block title %}{% if object %}Edit{% else %}Add{% endif %} {{ kind_label }}{% endblock %}
{% block content %}
  <h1>{% if object %}Edit{% else %}Add{% endif %} {{ kind_label }}</h1>
  <p class="muted">{{ student }}</p>
  <form method="post">
    {% csrf_token %}
    {{ form.as_p }}
    <button type="submit">Save</button>
    <a class="button" href="{% url 'cases:student_detail' student.pk %}">Cancel</a>
  </form>
{% endblock %}
```

Create `cases/templates/cases/child_confirm_delete.html`:

```html
{% extends "base.html" %}
{% block title %}Delete {{ kind_label }}{% endblock %}
{% block content %}
  <h1>Delete {{ kind_label }}</h1>
  <p>Delete <strong>{{ object }}</strong> from the case of {{ student }}? This cannot be undone.</p>
  <form method="post">
    {% csrf_token %}
    <button type="submit">Delete</button>
    <a class="button" href="{% url 'cases:student_detail' student.pk %}">Cancel</a>
  </form>
{% endblock %}
```

- [ ] **Step 7: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: all tests pass (68), exit code 0.

Known limit: adding a person re-applies the default family order to the whole case, which overwrites an order set by hand. Set a hand order after everyone has been added.

- [ ] **Step 8: Commit**

```powershell
git add cases tests/test_views.py
git status
git diff --staged
git commit -m "feat: case record screen with add, edit and delete for each part" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 14: Final check of the whole plan

- [ ] **Step 1: Run every automated check**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `68 passed`, exit code 0.

```powershell
.venv\Scripts\python manage.py check
```

Expected: `System check identified no issues`.

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Expected: `No changes detected`, exit code 0.

- [ ] **Step 2: Confirm nothing private is tracked**

```powershell
git ls-files private .env db.sqlite3
```

Expected: no output.

```powershell
git status --short
```

Expected: no output (a clean working tree).

- [ ] **Step 3: Walk through the screens by hand**

Start the server and sign in. With Google credentials available, sign in as in Task 8 Step 7. Without them, create a local-only password for an invited test address and sign in through `/admin/`. This is for the local machine only: a password bypasses the Google rule, so never do it on a deployed database. `changepassword` asks for the password at the keyboard, so the user runs it, not an agent.

```powershell
.venv\Scripts\python manage.py invite local.tester@example.test --administrator
```

```powershell
.venv\Scripts\python manage.py changepassword local.tester@example.test
```

```powershell
.venv\Scripts\python manage.py runserver
```

Then, using made-up data only:

1. Open `http://localhost:8000/`. Add a student.
2. On the case record, add a father, a mother and two siblings with birth dates. Confirm the order is father, mother, older sibling, younger sibling.
3. Mark the mother as sponsor. Add a bank account and a business for her.
4. Add two history entries and an application to Edo Cultural Center.
5. Edit the case details and add a passport number. Search for the student by that number on the list.
6. Open `/admin/` → Audit logs. Confirm there is a row for each action above, and that no row shows a value such as a name or number in its detail column.

- [ ] **Step 4: Report**

Tell the user, with the command output as evidence:

- the test count and exit code;
- the template test decisions from Task 4, and whether they are final or provisional;
- whether the Google sign-in check in Task 8 Step 7 was done or skipped;
- that the work is on `feat/foundation`, not pushed.

Do not push or merge. The user decides when to push the branch and open a pull request.
