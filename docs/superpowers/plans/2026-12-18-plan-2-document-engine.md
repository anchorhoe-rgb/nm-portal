# Document Portal Plan 2: Document Engine, Personal Record and Tax Certificate — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the part of the portal that turns a case record into finished files: document types with field lists, a template-filling engine for Word and Excel, checks, translator approval and generation to Office and PDF. Prove it end to end on two real documents: the personal record (履歴書, a school form filled entirely from the case record) and the tax certificate (納税証明書, a translation typed from a scan).

**Architecture:** One new Django app, `documents`. Its catalogue (`DocumentType`, `Variant`, `Template`) says what can be produced and with which fields; its work tables (`Document`, `GeneratedFile`) hold one student's instance and its outputs. A variant's field list is JSON. Each field is either read from the case record through a small registry of named paths, or typed from a scan and optionally compared with a named path. The same registry says which record columns a document depends on, so a change on the case record sends the affected documents back for approval. The filling engine (`documents/filling/`) treats an Office file as a zip of XML parts, replaces `{{placeholders}}` inside text nodes only and copies every other part byte for byte. Real templates, which still hold a past student's values, are turned into placeholder templates by committed recipes of positions; the templates themselves never enter the repository.

**Tech Stack:** Python 3.13 (Docker and CI) / 3.13+ (local), Django 6, PostgreSQL 16 (CI) and SQLite (local), pytest, pytest-django, LibreOffice inside Docker for PDF. No new Python dependency.

**Spec:** `docs/superpowers/specs/2026-12-18-document-portal-mvp-design.md` (sections 6 to 10 and 14). Template test result: `docs/superpowers/decisions/2026-12-template-test.md`.

---

## Where this plan sits

The design is built in four plans. Each ends in working, tested software.

| Plan | Covers | Spec build steps | State |
|---|---|---|---|
| 1 | Template test, project foundation, sign-in, case record | 1 and 2 | Done, merged |
| **2 (this plan)** | Document engine: document types, variants, field lists, entry screen, conversions, checks, approval, generation; the personal record and the tax certificate end to end | 3 and 4 | Milestones A and B done, merged. Milestone C next |
| 3 | The remaining document types | 5 | |
| 4 | Checklists, the second school, file storage hardening, deployment | 6 | |

**Carried forward from Plan 1, and where it lands:**

- A check that a case has exactly one sponsor: Task 20.
- Admin sign-in through Google only, with the password form removed, and `DJANGO_DEBUG` defaulting to off: still Plan 4, before deployment.

**Follow-ups from the template test, and where each lands:**

| Follow-up | Where |
|---|---|
| Purpose-made placeholders, each typed in one go; no real sample value used as a marker | Tasks 6, 10 and 13: `{{name}}` placeholders, a validator that rejects one split across runs, and recipes that write each placeholder as one run |
| Dates filled as separate year, month and day | Task 5: the `year`, `month2` and `day2` formatters |
| Decide how number and date cells in Excel are filled, and test it | Task 8: a cell that holds exactly one number placeholder becomes a real number cell, addressed through its shared string, never by searching for digits. Dates are always written as text |
| Remove phonetic guide text when a Japanese phrase is replaced | Task 8 |
| Gothic face in the Word file, second-page position, seal text weight and wrapping, table border weight | Task 35, time-boxed |

**What Plan 2 hands on:**

- To Plan 3: `subject_bank_account` on `Document`; the other ten document types, each a catalogue entry, a recipe and, where needed, new record paths and checks; among them the documents that are kept as an original only and never translated or filled (photo, passport, Japanese test result, university recommendation), which need an upload with no entry screen and no template; changing whose document a translation is, and deleting a document, neither of which this plan has a screen for; the glossary table, which replaces the fixed wording in `documents/paths.py`; Myanmar-calendar date conversion; yen amounts from the exchange rate; repeating rows in Excel (the household list); the "bank account holder is the sponsor" and "balance certificate older than a month" checks; a way to record a spouse's name, which the personal record prints as a fixed dash.
- To Plan 4: Supabase Storage in place of the local media folder, including removal of files whose rows were deleted; the checklist screen and the "missing" state; the document progress count on the student list; the "download as a set" screen; the second school; deployment. For deployment: gunicorn's worker timeout (30 seconds by default) must be set above the 180-second limit `documents/pdf.py` gives one conversion, or a slow conversion kills the request.

**Not in this plan:** the other ten document types, school requirement checklists and the checklist screen, the second school, the glossary table, Myanmar-calendar date conversion, yen amounts from the exchange rate, Supabase Storage, deployment, the "download as a set" screen, AI pre-fill.

**Milestones A and B are history.** Their tasks (1 to 26) show the plan as it was before it was built. Reviews and the owner's decisions changed the code afterwards, so where a listing in those tasks differs from the repository, the repository is right. Do not copy code from them. Milestone C (Tasks 27 to 36) was corrected on 2027-01-01 against the code in `dev` after Milestone B.

## Decisions this plan makes where the design was silent

Each was needed once the real templates and the existing code were read. Raise any you disagree with before starting.

| Topic | Decision | Why |
|---|---|---|
| Conversions per field | A typed text field may carry `"convert": "name"` or `"convert": "national_id"`. Numerals are converted in every typed value | The field list has to say which text fields are names; the type alone cannot |
| Translator's name | `User` gets `printed_name` and also `printed_name_kana` | The tax certificate prints the translator's name twice, once in katakana |
| "Until now" in history rows | The history paths offer a ready-made text field, `end_text`, which is "UNTIL NOW" for an entry still going on and otherwise the leaving date as the school form prints it | A cell cannot hold either a formatted date or fixed words with formatters alone |
| Blank rows on forms | A group with fewer rows than its `min` is padded with empty rows. `min` therefore means "rows always printed". A required field in a padded row is reported as missing | The personal record keeps a blank line for "no employment"; an applicant with no family entered must still be caught |
| Recipe operations | Besides the three in the design, recipes can put text into an empty Word table cell (`insert_cell_text`) and turn an Excel number cell into a placeholder (`set_cell`) | The real templates have empty cells and plain number cells, which have no text run or shared string to point at |
| Fixed wording on forms | Sex, marital status and relationship are printed from small fixed tables in `documents/paths.py`, in the wording the Edo form uses | The glossary is Plan 3 |
| Sending back | A translator sends an approved document back to entered. An entered document is simply left unapproved | The design names only this move |
| Where "out of date" is stored | The flag is on each generated file (`GeneratedFile.out_of_date`), and the document itself returns to entered. The spec put a flag on the document | A document can have several generated files, and "entered" already says the approval no longer stands. One flag on the document would say the same thing twice |
| Out-of-date files | A generated file that is out of date cannot be downloaded | So a stale file is not sent to a school by mistake |
| Withdrawn approvals | When a change on the case record withdraws an approval, an audit row is written against the document: "approval withdrawn" and the names of what changed | Otherwise the translator has no way to see why their approval disappeared |
| Passport and education warnings | Shown on school forms only | They concern the application, not a translated paper |
| Education gap | More than 6 months between one entry's end and the next entry's start | School holidays are shorter. Staff should confirm the number |
| National ID format | `12/ABCDEF(N)123456`. A typed ID that cannot be put in this form is refused, and the township letters must be typed in English | One consistent format needs a rule; Burmese township letters need a lookup table that does not exist yet |
| Honorifics | One leading U, Daw, Maung, Mg, Ma or Ko is removed from a typed name when a name is left. A doubled word (Maung Maung, Ma Ma Lay) is kept as a name. A typed name that is already the name on the case record is kept whole, so a person whose name begins with Maung, Ma or Ko can be entered. The comparison with the record applies the same rule to both sides | The rule runs on every save, so it must not eat names |
| Names on school forms (decided, see the next table) | A name read from the case record prints on a school form as staff typed it there, honorific included. The record keeps it in capitals with single spaces. This plan does not change the case record's person form and does not strip anything from record names | The owner confirmed it. Staff type names on the case record the way they should print |
| Replacing a scan | The entry screen can replace a translation's scan, under the same type and size rules. An approved document returns to entered. The old file stays in the media folder | A wrong page uploaded by mistake must be correctable without the admin |
| What `prepare_template` cleans and refuses | It blanks the author, last editor, title, subject, keywords, description, category, company and manager in the document properties and removes the folder path Excel saves in the workbook. It refuses a file with tracked changes, comments, footnote or endnote text, cell comments, inline strings, custom document properties or a preview picture. An upload in the admin is refused for the same hidden content | The filling engine never reads those parts, so a past student's data could stay in them unseen |
| Deleting from the case record | Deleting a person or business empties the document's subject link and the checks then block. An application that has documents cannot be deleted by itself, and its school cannot be changed (owner, Milestone B; the plan first said that its forms go with it) | The existing delete screens must keep working |

### Decided by the owner while Milestones A and B were built

| Topic | Decision | Why |
|---|---|---|
| Names on school forms | Printed as typed on the case record, in capitals, honorific included. This closes the open question above | Staff type names there the way they should print |
| Approving | An approval is refused when the document changed since the review screen was opened. The screen sends a digest of what it showed, in a field named `seen` | A translator approves only what they saw |
| Accounts that approved a document | Cannot be deleted, only switched off | Their name is on the document |
| Templates | Nobody deletes a template in the admin. Numbered rows must run from 1 with the same fields in every row | Generated files point at their template, and a skipped row or field would be left out without a word |
| Row minimums on the personal record | Kept as they are, and explained in the code | The form keeps its blank lines |
| Layout of the personal record | The name starts right after its label. Page 2 always starts on a new page. Empty rows keep their date marks | The spaces before the name pushed a long name onto a second line, and page 2 moved with the number of rows |
| Translator without a katakana name | Cannot approve a translation until an administrator fills it in. School forms do not need it (Task 31) | The tax certificate prints it, and a blank could go unnoticed |
| Printed name changed after an approval | A newly generated file prints the current name. Files already generated stay as they are | A corrected spelling needs no new approval |

### Left open by the reviews of Milestones A and B

Small points, none of them blocking. Those with a task are written into it.

| Point | Where |
|---|---|
| The digest behind `seen` does not cover the scan, and its description claims more than it covers | Task 32 |
| No test fails when the row lock in `workflow.lock` is removed | Task 31 |
| No test checks that a committed recipe holds positions and placeholders only | Task 33 |
| The review screen says "a translator approves this document" to a translator when its values cannot be read | Task 32 |
| `generated_path` keeps a fixed file name, which a storage that overwrites files would replace | Plan 4, with Supabase Storage |
| A generated file or a replaced scan that no row names any more can stay in the media folder | Plan 4, with the removal of orphan files |
| Two staff typing the same translation at the same time: the later save wins. Each save is in the audit log | No task yet |
| Generation does not repeat the search for hidden content that the upload makes | No task yet |
| "Last change" in the approval queue does not move when only the case record changes | No task yet |
| `start_page`: an unclosed `<w:pPr>` gives a general error message, a shaded empty paragraph counts as empty, and nested tables are not tested with it | When `documents/filling/recipe.py` is next changed |
| The seed migrations read the live `documents/catalogue.py`: once a seed is merged, a change to its entry needs a new data migration | Rule for every later change |
| Amounts are accepted with commas between groups of three only. `12,00,000` is refused with a message, never misread | Staff confirm in Task 36 |

## Prerequisites

- [ ] The pull requests for Plan 1 and for CI are merged into `dev`. Check with `git fetch origin` and `git log origin/dev --oneline -3`.
- [ ] This plan document is in `dev`. It gets there through its own docs pull request (branch `docs/plan-2-document-engine`), reviewed and merged by the user before Task 1. No task of this plan commits the plan file.
- [ ] Docker Desktop running on the build machine (Tasks 34 and 35 only).
- [ ] The two real templates under `private\edit-src\`: `3.履歴書.docx` and `7_納税証明書翻訳.xlsx`. Needed for Tasks 25, 33, 34 and 35; every automated test runs without them.
- [ ] The hand-made PDFs `private\reference\personal-record.pdf` and `private\reference\tax-certificate.pdf` (Task 34).

## Conventions for every task

- **Shell.** Commands are PowerShell, run from `C:\YHA\018_Antigravity_workspace\nm-portal`.
- **Python.** Always the virtual environment's interpreter: `.venv\Scripts\python`.
- **Tests.** `.venv\Scripts\python -m pytest -q`. Judge by exit code 0, not by reading the output.
- **Personal data.** Real student files live only under `private\`, which is git-ignored and docker-ignored. Tests build their own synthetic files. Never copy a real name, ID number, address, account number, amount or date into code, tests, fixtures, recipes, commit messages or pull request text. The repository is public.
- **Who touches `private\`.** An agent reaches files under `private\` through two commands only: `inspect_template` without options, which prints structure (part names, positions, lengths, placeholders) and no text, and `prepare_template`, which prints placeholder names. An agent never runs `inspect_template --show-text`, never opens, reads, unzips or converts a file under `private\` in any other way, and never asks for its contents to be pasted. Every step that says "the user checks" is done by the user, in their own terminal or in Word or Excel; the agent stops and waits for the user's answer. The user answers with positions and yes or no, never with the text.
- **Secrets.** Read from environment variables. Never written into source and never printed.
- **Git identity.** This repository commits as `anchorhoe-rgb` with the address `370348592+anchorhoe-rgb@users.noreply.github.com`. That is the owner's decision of 2026-12-18 for this repository, and here it takes precedence over the identity table in the user's global rules file. Before the first commit run `git config user.email` and confirm it is exactly that. If it is not, stop and tell the user.
- **Git flow.** Run `git fetch origin` first. Every branch is cut from `origin/dev`. The plan has three milestones, each its own branch and its own pull request into `dev`. Never commit on or push to `dev`, `staging` or `main`. Never merge a pull request. Never force-push.
- **Staging files.** `git add` always names explicit paths, as each commit step does. Never `git add -A` or `git add .`. Under `.claude/`, only the review setup is tracked (`agents/`, `hooks/` and `settings.json`); everything else there is local to the build machine and git-ignored, and no task in this plan adds to it.
- **Clean working tree.** Where a step expects `git status --short` to show nothing, it shows nothing; a step that says "or only `?? .claude/`" was written before that folder was ignored. Anything shown is a file that should have been committed or should not exist.
- **Push.** Pushing a branch and opening its pull request happens at the end of each milestone, and only after the user says to.
- **CI.** Runs on every pull request: tests on PostgreSQL 16, the system check, the migration check, the Docker build and the private-file guard. Every migration and every JSON query in this plan must work on both SQLite and PostgreSQL; the plan uses no database-specific feature.
- **Before every commit.** Run `git status` and `git diff --staged`, read them, and confirm no personal data. Then run both reviews of the mandatory review gate in `CLAUDE.md`, in its order, and commit only when both approve: from the Bash tool, as a command of its own. The commit steps below do not repeat this.
- **Commit messages.** End each with the `Co-Authored-By` trailer of the Claude model that does the work. The commit steps below show the one in use when the plan was written.
- **Test counts.** "Expected: `N passed`" was measured when this plan was written; for Tasks 27 to 33 and 36 it was measured again on 2027-01-01, on SQLite, by applying those tasks to a copy of `dev`. If an earlier task was changed in review the number may differ; the exit code is what counts.

## File structure

```
nm-portal/
  .env.example                     adds MEDIA_ROOT and SOFFICE_BINARY (names only)
  portal/
    settings.py                    adds the documents app, MEDIA_ROOT, the upload limit, SOFFICE_BINARY
    urls.py                        adds the documents URLs
  accounts/
    models.py                      adds printed_name and printed_name_kana to User
    admin.py                       shows the two fields
  audit/
    models.py                      adds the nullable document link
  cases/
    views.py                       tells documents when the record changes; lists a student's documents
    templates/cases/student_detail.html   adds the Documents section
  templates/base.html              shows messages; adds the Approvals link for translators
  documents/
    apps.py
    paths.py                       named record paths: what a field list may read, and what each depends on
    fieldlist.py                   validates a field list; parses typed values; finds missing required values
    formatters.py                  year, month2, day2, ymd_slash, dmy_slash, jp_date, upper
    models.py                      DocumentType, Variant, Template, Document, GeneratedFile
    admin.py                       document types, variants and templates, for administrators
    catalogue.py                   the personal record's and tax certificate's field lists, for the seeds
    context.py                     the values a document prints: from the record, typed, or from the portal
    workflow.py                    approve, send back, reopen
    staleness.py                   record_changed(): marks documents out of date and logs a withdrawn approval
    checks.py                      the registry of checks and the checks of this plan
    pdf.py                         LibreOffice conversion
    generation.py                  fill the newest template, store the Office file and the PDF
    display.py                     a document's values as text for the review screen
    forms.py                       the form that starts a school form
    views.py                       start a school form, review, approve, send back, generate, download, queue
    conversions.py                 numerals, names without honorifics, national ID numbers
    uploads.py                     which scans are accepted, and their stored names
    entry.py                       save_values(): convert, validate, store, reopen
    translation_forms.py           the forms that start a translation and replace a scan; the entry form built from a field list
    translation_views.py           start a translation, entry screen, serve and replace the scan
    urls.py
    filling/
      package.py                   read and write an Office zip, copying untouched parts byte for byte
      placeholders.py              the placeholder syntax and the text-node patterns
      values.py                    how a placeholder reads its value
      word.py                      text and repeating rows in Word parts
      excel.py                     shared strings, number cells, phonetic guides, drawings
      scan.py                      every placeholder in a package, and the broken ones
      engine.py                    fill(): the one entry point, with its report
      validate.py                  validate_template(): a template against a field list
      inspect.py                   the listing inspect_template prints; what makes a file unusable as a template
      recipe.py                    prepare(): clean a real template and apply a recipe to it
    management/commands/
      inspect_template.py
      prepare_template.py
    recipes/
      personal-record-edo.json     positions and placeholders for the real personal record
      tax-certificate.json         positions and placeholders for the real tax certificate
    migrations/
      0001_initial.py              catalogue tables (generated)
      0002_seed_personal_record.py
      0003_document.py             Document and GeneratedFile (generated)
      0004_seed_tax_certificate.py
    templates/documents/
      start.html                   start a school form or a translation
      document_detail.html         review: checks, values, approval, files
      document_entry.html          typed entry with the scan beside the fields
      approval_queue.html
  tests/
    conftest.py                    sends uploads and generated files to a temporary folder
    office.py                      builds small Word and Excel files for tests
    factories.py                   a made-up case, documents and templates
    test_documents_setup.py, test_paths.py, test_fieldlist.py, test_values.py, test_formatters.py
    test_placeholders.py, test_fill_word.py, test_fill_excel.py, test_engine.py
    test_template_validate.py, test_catalogue_models.py, test_inspect.py, test_recipe.py
    test_catalogue.py, test_document_models.py, test_context.py, test_workflow.py
    test_staleness.py, test_checks.py, test_pdf.py, test_generation.py, test_document_views.py
    test_end_to_end_personal_record.py, test_recipes.py
    test_conversions.py, test_uploads.py, test_entry.py, test_checks_translation.py
    test_translation_approval.py, test_translation_views.py, test_end_to_end_tax_certificate.py
  private/                         git-ignored: real templates, prepared templates, media, acceptance outputs
  docs/superpowers/decisions/2026-12-plan-2-acceptance.md   result of the by-hand acceptance run
```

`spike/` is left exactly as it is. Nothing in `documents` imports from it.

## How the pieces fit

Read this once before Task 1; the tasks then build it bottom-up.

1. **A field list** (JSON on `Variant`) names every value a format prints. A plain field has `name`, `label`, `type` (`text`, `date`, `integer`, `decimal`), `required` and a `source`: `{"kind": "record", "path": "applicant.name_en"}` or `{"kind": "typed"}`, the latter optionally with `"compare": "subject_person.name_en"`. A repeating group has `repeat: true`, `min`, `max`, `fields`, and optionally `"source": {"kind": "record", "path": "family"}`.
2. **A named path** (`documents/paths.py`) is the only way a field list reaches the case record. Scalar paths look like `applicant.birth_date`, `sponsor.name_en`, `subject_person.national_id`, `student.passport_number`, `subject_business.name`. List paths are `family`, `education`, `japanese_study`, `employment` and `japan_entries`. Each path declares the change tokens it depends on, such as `person.birth_date` or `history.added`.
3. **A template** is a `.docx` or `.xlsx` with placeholders: `{{name}}`, `{{name|formatter}}`, `{{group.field}}` inside a Word table row that repeats, and `{{group.2.field}}` for row 2 of a fixed-size group.
4. **Stored values** (`Document.values`) hold typed fields only, in the field list's shape: text as text, a date as `"YYYY-MM-DD"`, an integer as a number, a decimal as text. Record fields are never stored; they are read when the document is shown or generated.
5. **States.** `uploaded`, `entered` and `approved` are stored. "Missing" and "generated" are worked out: a document is generated when it is approved and has a generated file that is not out of date.

---

## Milestone A: the engine

Branch `feat/document-engine`, one pull request into `dev`. At the end of this milestone the portal can describe a document type, validate a field list and a template, fill Word and Excel templates, and prepare a real template with a recipe. Nothing is visible to staff yet except three new sections in the admin.

---

### Task 1: Branch, settings and the documents app

**Files:**
- Create: `documents/__init__.py`, `documents/apps.py`, `documents/migrations/__init__.py`, `tests/conftest.py`
- Modify: `portal/settings.py`, `.env.example`
- Test: `tests/test_documents_setup.py`

- [ ] **Step 1: Check the git identity and create the branch**

```powershell
git config user.email
```

Expected: exactly `370348592+anchorhoe-rgb@users.noreply.github.com`. If it shows anything else, stop and tell the user.

```powershell
git fetch origin
git switch -c feat/document-engine origin/dev
```

Expected: `Switched to a new branch 'feat/document-engine'`.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `109 passed`, exit code 0. This is the starting point left by Plan 1.

- [ ] **Step 2: Write the failing tests**

Create `tests/conftest.py`. It applies to every test, so no test ever writes an upload or a generated file under `private/`:

```python
import pytest


@pytest.fixture(autouse=True)
def media_in_a_temporary_folder(settings, tmp_path):
    """Tests never write uploads or generated files under private/."""
    settings.MEDIA_ROOT = tmp_path / "media"
```

Create `tests/test_documents_setup.py`:

```python
from pathlib import Path

from django.apps import apps
from django.conf import settings


def test_the_documents_app_is_installed():
    assert apps.is_installed("documents")


def test_uploads_are_limited_to_twenty_megabytes():
    assert settings.MAX_UPLOAD_BYTES == 20 * 1024 * 1024


def test_libreoffice_is_found_by_a_setting():
    assert isinstance(settings.SOFFICE_BINARY, str) and settings.SOFFICE_BINARY


def test_tests_never_write_into_the_private_folder():
    assert "private" not in Path(settings.MEDIA_ROOT).parts
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_documents_setup.py -q
```

Expected: FAIL, the app is not installed and `settings` has no `MAX_UPLOAD_BYTES`.

- [ ] **Step 4: Create the app and its settings**

Create two empty files: `documents/__init__.py` and `documents/migrations/__init__.py`.

Create `documents/apps.py`:

```python
from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "documents"
```

In `portal/settings.py`, add the app to the end of `INSTALLED_APPS`. Replace:

```python
    "audit",
]
```

with:

```python
    "audit",
    "documents",
]
```

Add to the end of `portal/settings.py`:

```python
# Scans, templates and generated files. They are never served by URL: every
# file goes through a signed-in view that writes an audit row. Supabase
# Storage replaces this folder in Plan 4.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT") or BASE_DIR / "private" / "media")
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
SOFFICE_BINARY = os.environ.get("SOFFICE_BINARY", "soffice")
```

Add to the end of `.env.example`:

```dotenv
# Folder for scans, templates and generated files. Default: private/media
MEDIA_ROOT=
# LibreOffice program. Default: soffice
SOFFICE_BINARY=
```

There is deliberately no `MEDIA_URL` and no URL route for the folder. Files are reached only through views that check sign-in and write an audit row (Tasks 23 and 32).

- [ ] **Step 5: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_documents_setup.py -q
```

Expected: `4 passed`, exit code 0.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `113 passed`, exit code 0. The 109 from Plan 1 plus the new ones.

- [ ] **Step 6: Commit**

```powershell
git add documents portal/settings.py .env.example tests/conftest.py tests/test_documents_setup.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: documents app, media folder and upload limit settings" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 2: Named record paths

A field list must not walk model attributes freely: a typo would read the wrong fact, and nothing could tell which documents a record change affects. This task builds the registry of paths a field list may name. Each path knows its type, how to read its value and which changes on the case record make it stale.

Change tokens are plain strings. `person.birth_date` means "a person's birth date changed"; `person.added` and `person.deleted` mean what they say. The first part is the kind the case record's URLs already use: `person`, `history`, `business`, `student`.

`paths.py` reads three attributes from whatever it is given: `student`, `subject_person` and `subject_business`. The `Document` model that has them arrives in Task 16, so these tests use a stand-in object.

**Files:**
- Create: `documents/paths.py`
- Test: `tests/test_paths.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_paths.py`:

```python
import datetime
from types import SimpleNamespace

import pytest

from cases.models import Business, HistoryEntry, Person, Student
from documents import paths

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    student = Student.objects.create(intake="2027-04", passport_number="MT000001")
    Person.objects.create(
        student=student, role="self", name_en="Test Person One", gender="male",
        birth_date=datetime.date(2003, 5, 17), marital_status="single",
    )
    return student


def doc(student, **subjects):
    """Stands in for a Document: paths only read these three attributes."""
    return SimpleNamespace(
        student=student,
        subject_person=subjects.get("subject_person"),
        subject_business=subjects.get("subject_business"),
    )


def test_reads_the_applicant(student):
    assert paths.read_scalar("applicant.name_en", doc(student)) == "TEST PERSON ONE"
    assert paths.read_scalar("applicant.birth_date", doc(student)) == datetime.date(2003, 5, 17)
    assert paths.read_scalar("applicant.sex_label", doc(student)) == "男 (Male)"
    assert paths.read_scalar("applicant.marital_label", doc(student)) == "未婚 (Unmarried)"


def test_reads_the_student_and_the_subjects(student):
    mother = Person.objects.create(student=student, role="mother", name_en="Test Person Two")
    business = Business.objects.create(person=mother, name="Example Company")
    document = doc(student, subject_person=mother, subject_business=business)

    assert paths.read_scalar("student.passport_number", document) == "MT000001"
    assert paths.read_scalar("subject_person.name_en", document) == "TEST PERSON TWO"
    assert paths.read_scalar("subject_business.name", document) == "Example Company"


def test_a_missing_person_reads_as_none(student):
    assert paths.read_scalar("sponsor.name_en", doc(student)) is None
    assert paths.read_scalar("subject_person.name_en", doc(student)) is None


def test_family_leaves_out_the_applicant_and_keeps_the_hand_set_order(student):
    Person.objects.create(student=student, role="sibling", name_en="Sister", gender="female", sort_order=1)
    Person.objects.create(student=student, role="father", name_en="Father", sort_order=2)
    Person.objects.create(student=student, role="sibling", name_en="Sibling", sort_order=3)

    family = paths.read_list("family", doc(student))

    assert [(p["name_en"], p["relationship"]) for p in family] == [
        ("SISTER", "SISTER"),
        ("FATHER", "FATHER"),
        ("SIBLING", "SIBLING"),
    ]


def test_history_lists_are_split_by_kind(student):
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test High School",
        start_date=datetime.date(2015, 6, 1), end_date=datetime.date(2019, 3, 1),
    )
    HistoryEntry.objects.create(
        student=student, kind="japanese_study", place_name="Test Language Centre",
        start_date=datetime.date(2022, 9, 1), ongoing=True,
    )

    education = paths.read_list("education", doc(student))
    japanese = paths.read_list("japanese_study", doc(student))

    assert [e["place_name"] for e in education] == ["Test High School"]
    assert education[0]["end_text"] == "2019 / Y 03/M"
    assert japanese[0]["end_text"] == "UNTIL NOW"
    assert paths.read_list("employment", doc(student)) == []


def test_each_path_says_what_it_depends_on():
    assert paths.depends("applicant.name_en") == {"person.name_en"}
    assert paths.depends("applicant.sex_label") == {"person.gender"}
    assert paths.depends("sponsor.name_en") == {
        "person.name_en", "person.is_sponsor", "person.added", "person.deleted",
    }
    assert paths.depends("student.passport_number") == {"student.passport_number"}
    assert {"person.added", "person.deleted", "person.sort_order", "person.birth_date"} <= paths.depends("family")
    assert {"history.added", "history.kind", "history.ongoing"} <= paths.depends("education")


def test_an_unknown_path_is_refused():
    assert not paths.is_scalar("applicant.password")
    assert not paths.is_list("applicant.name_en")
    with pytest.raises(KeyError):
        paths.depends("applicant.password")
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_paths.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `paths` from `documents`.

- [ ] **Step 3: Write the implementation**

Create `documents/paths.py`:

```python
"""Named record paths: the only way a field list reaches the case record.

A field list never walks model attributes freely. It names a path from this
registry, and each path says which record columns it reads. That list of
columns is what marks a document out of date when the record changes.

Change tokens look like "person.name_en" (a column changed), "person.added"
and "person.deleted". The first part is the kind used in the case record's
URLs: person, history, business, student.
"""

from dataclasses import dataclass
from typing import Callable

from cases.models import HistoryEntry, Person

# Fixed wording printed on forms. Plan 3 moves these to the glossary.
SEX_LABELS = {"male": "男 (Male)", "female": "女 (Female)"}
MARITAL_LABELS = {"single": "未婚 (Unmarried)", "married": "既婚 (Married)"}
_RELATIONSHIPS = {"self": "SELF", "father": "FATHER", "mother": "MOTHER", "other": "OTHER"}
_SIBLINGS = {"male": "BROTHER", "female": "SISTER"}


def _relationship(person):
    if person.role == Person.Role.SIBLING:
        return _SIBLINGS.get(person.gender, "SIBLING")
    return _RELATIONSHIPS[person.role]


def _end_text(entry):
    """The 'date left' cell of a history row, as the school forms print it."""
    if entry.ongoing:
        return "UNTIL NOW"
    if entry.end_date is None:
        return ""
    return f"{entry.end_date.year} / Y {entry.end_date.month:02d}/M"


def _column(name):
    return lambda obj: getattr(obj, name)


# field -> (type, columns it reads, how to read it)
_PERSON = {
    "name_en": ("text", ("name_en",), _column("name_en")),
    "national_id": ("text", ("national_id",), _column("national_id")),
    "birth_date": ("date", ("birth_date",), _column("birth_date")),
    "address": ("text", ("address",), _column("address")),
    "occupation": ("text", ("occupation",), _column("occupation")),
    "father_name": ("text", ("father_name",), _column("father_name")),
    "phone": ("text", ("phone",), _column("phone")),
    "sex_label": ("text", ("gender",), lambda p: SEX_LABELS.get(p.gender, "")),
    "marital_label": (
        "text",
        ("marital_status",),
        lambda p: MARITAL_LABELS.get(p.marital_status, ""),
    ),
}
_FAMILY = dict(_PERSON, relationship=("text", ("role", "gender"), _relationship))
_STUDENT = {
    "passport_number": ("text", ("passport_number",), _column("passport_number")),
    "passport_issue_date": ("date", ("passport_issue_date",), _column("passport_issue_date")),
    "passport_expiry_date": ("date", ("passport_expiry_date",), _column("passport_expiry_date")),
    "passport_authority": ("text", ("passport_authority",), _column("passport_authority")),
    "place_of_birth": ("text", ("place_of_birth",), _column("place_of_birth")),
}
_BUSINESS = {
    "name": ("text", ("name",), _column("name")),
    "address": ("text", ("address",), _column("address")),
    "licence_number": ("text", ("licence_number",), _column("licence_number")),
}
_HISTORY = {
    "place_name": ("text", ("place_name",), _column("place_name")),
    "address": ("text", ("address",), _column("address")),
    "start_date": ("date", ("start_date",), _column("start_date")),
    "end_date": ("date", ("end_date",), _column("end_date")),
    "end_text": ("text", ("end_date", "ongoing"), _end_text),
    "note": ("text", ("note",), _column("note")),
}

# root -> (kind used in change tokens, fields, extra tokens that change who the root is)
_ROOTS = {
    "applicant": ("person", _PERSON, ()),
    # A person added with the sponsor box ticked becomes the sponsor.
    "sponsor": ("person", _PERSON, ("person.is_sponsor", "person.added", "person.deleted")),
    "subject_person": ("person", _PERSON, ("person.deleted",)),
    "student": ("student", _STUDENT, ()),
    "subject_business": ("business", _BUSINESS, ("business.deleted",)),
}
_HISTORY_LISTS = {
    "education": HistoryEntry.Kind.EDUCATION,
    "japanese_study": HistoryEntry.Kind.JAPANESE_STUDY,
    "employment": HistoryEntry.Kind.EMPLOYMENT,
    "japan_entries": HistoryEntry.Kind.JAPAN_ENTRY,
}


@dataclass(frozen=True)
class Scalar:
    type: str
    root: str
    read: Callable
    depends: frozenset


@dataclass(frozen=True)
class RecordList:
    item_fields: dict  # field name -> type
    readers: dict  # field name -> how to read it from one row
    depends: frozenset
    rows: Callable  # student -> the rows, in printing order


def _tokens(kind, fields):
    return {f"{kind}.{column}" for _, columns, _ in fields.values() for column in columns}


def _build_scalars():
    scalars = {}
    for root, (kind, fields, extra) in _ROOTS.items():
        for name, (type_, columns, read) in fields.items():
            depends = frozenset({f"{kind}.{c}" for c in columns} | set(extra))
            scalars[f"{root}.{name}"] = Scalar(type_, root, read, depends)
    return scalars


def _family_rows(student):
    return [p for p in student.people.all() if p.role != Person.Role.SELF]


def _history_rows(kind):
    return lambda student: [e for e in student.history.all() if e.kind == kind]


def _build_lists():
    lists = {
        "family": RecordList(
            item_fields={name: spec[0] for name, spec in _FAMILY.items()},
            readers={name: spec[2] for name, spec in _FAMILY.items()},
            depends=frozenset(
                _tokens("person", _FAMILY)
                | {"person.added", "person.deleted", "person.role", "person.sort_order"}
            ),
            rows=_family_rows,
        )
    }
    for name, kind in _HISTORY_LISTS.items():
        lists[name] = RecordList(
            item_fields={field: spec[0] for field, spec in _HISTORY.items()},
            readers={field: spec[2] for field, spec in _HISTORY.items()},
            depends=frozenset(
                _tokens("history", _HISTORY)
                | {"history.added", "history.deleted", "history.kind"}
            ),
            rows=_history_rows(kind),
        )
    return lists


SCALARS = _build_scalars()
LISTS = _build_lists()


def is_scalar(path):
    return isinstance(path, str) and path in SCALARS


def is_list(path):
    return isinstance(path, str) and path in LISTS


def depends(path):
    """The change tokens that make a document reading this path out of date."""
    entry = SCALARS.get(path) or LISTS.get(path)
    if entry is None:
        raise KeyError(path)
    return entry.depends


def _root(document, root):
    student = document.student
    if root == "applicant":
        return student.applicant
    if root == "sponsor":
        return student.sponsor
    if root == "student":
        return student
    return getattr(document, root)


def read_scalar(path, document):
    """The record's value for a scalar path, or None when there is none."""
    scalar = SCALARS[path]
    obj = _root(document, scalar.root)
    if obj is None:
        return None
    return scalar.read(obj)


def read_list(path, document):
    """The rows of a list path, each a dict of field name -> value."""
    record_list = LISTS[path]
    return [
        {name: read(row) for name, read in record_list.readers.items()}
        for row in record_list.rows(document.student)
    ]
```

Notes for the reader:

- `sponsor.*` depends on `person.is_sponsor`, `person.added` and `person.deleted` as well as on the column, because each can change *who* the sponsor is: a person can be added with the sponsor box already ticked.
- The family list depends on `person.added`, `person.deleted`, `person.role` and `person.sort_order`: the order printed is the order staff see on the case record, including an order set by hand.
- `end_text` is the one place where a printing format lives in this file. A history row's "date left" cell holds either a date or the words "UNTIL NOW", which no formatter can decide from the date alone.

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_paths.py -q
```

Expected: `7 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/paths.py tests/test_paths.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: named record paths with their dependencies" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 3: Field list validator

The database does not enforce the shape of a field list or of saved values; this module does (spec section 6). This task covers the field list itself. Task 4 covers values.

An administrator types field lists as JSON in the admin, so anything can arrive. `validate_field_list` returns a list of messages and never raises, whatever it is given: a path that is a list instead of text, or core fields that are not a list, are reported like any other mistake.

The test helper `tests/office.py` is created here in full. Its `FIELDS` list is used by most tests of this milestone; its Word and Excel builders are first used in Task 6.

**Files:**
- Create: `documents/fieldlist.py`, `tests/office.py`
- Test: `tests/test_fieldlist.py`

- [ ] **Step 1: Write the test helper**

Create `tests/office.py`:

```python
"""Build small Word and Excel files for tests. Nothing here is a real
template: every name and number is made up."""

import zipfile

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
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
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_fieldlist.py`:

```python
import copy
import pytest

from documents.fieldlist import validate_field_list

from .office import FIELDS


def changed(position, **changes):
    """FIELDS with one field changed."""
    fields = copy.deepcopy(FIELDS)
    fields[position].update(changes)
    return fields


def test_a_good_field_list_has_no_errors():
    assert validate_field_list(FIELDS, core_fields=["applicant_name"]) == []


@pytest.mark.parametrize(
    "fields, expected",
    [
        ("not a list", "must be a list"),
        (changed(0, name="Applicant Name"), "lower-case"),
        (FIELDS + [FIELDS[0]], "appears twice"),
        (changed(0, name="translator_name"), "reserved"),
        (changed(0, label=""), "needs a label"),
        (changed(0, type="money"), "type must be one of"),
        (changed(0, required="yes"), "required must be true or false"),
        (changed(0, colour="red"), "unknown keys colour"),
        (changed(0, source={"kind": "record", "path": "applicant.password"}), "unknown record path"),
        (changed(0, source={"kind": "record", "path": "applicant.birth_date"}), "type must be date"),
        (changed(0, source={"kind": "typed", "compare": "family"}), "unknown record path to compare"),
        # A path that is not text is an error, not a crash.
        (changed(0, source={"kind": "record", "path": ["applicant", "name_en"]}), "unknown record path"),
        (changed(0, source={"kind": "typed", "compare": {"path": "applicant.name_en"}}),
         "unknown record path to compare"),
        (changed(3, source={"kind": "record", "path": ["family"]}), "must be a record list"),
        (changed(0, source={"kind": "guess"}), "source must have kind"),
        (changed(2, convert="name"), "convert must be"),
        (changed(3, min=3, max=2), "min and max"),
        (changed(3, source={"kind": "record", "path": "applicant.name_en"}), "must be a record list"),
        (changed(3, fields=[]), "at least one field"),
        (changed(3, fields=[{"name": "shoe_size", "label": "Shoe", "type": "text", "required": False}]),
         "has no such field"),
        (changed(4, fields=[{"name": "label", "label": "Year", "type": "text", "required": True,
                             "source": {"kind": "typed"}}]), "takes its source from the group"),
    ],
)
def test_a_bad_field_list_is_reported(fields, expected):
    errors = validate_field_list(fields)

    assert any(expected in error for error in errors), errors


def test_a_missing_core_field_is_reported():
    assert validate_field_list(FIELDS, core_fields=["taxpayer_name"]) == [
        "Core field 'taxpayer_name' is missing."
    ]


@pytest.mark.parametrize("core_fields", ["applicant_name", {"applicant_name": True}, 5, None])
def test_core_fields_that_are_not_a_list_are_reported(core_fields):
    assert validate_field_list(FIELDS, core_fields=core_fields) == [
        "The core fields must be a list of field names."
    ]


def test_a_core_field_that_is_not_a_name_is_reported():
    assert validate_field_list(FIELDS, core_fields=[["applicant_name"]]) == [
        "Core field '['applicant_name']' is missing."
    ]
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_fieldlist.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.fieldlist`.

- [ ] **Step 4: Write the implementation**

Create `documents/fieldlist.py`:

```python
"""Field lists: what a variant's values are, and whether saved values fit.

A field list is a JSON list. A plain field looks like

    {"name": "issue_date", "label": "Date of issue", "type": "date",
     "required": true, "source": {"kind": "typed"}}

and its source is either {"kind": "record", "path": "applicant.name_en"}
(read from the case record when the file is generated) or {"kind": "typed"}
(typed from the scan), optionally with "compare": "<record path>".

A repeating group looks like

    {"name": "years", "label": "Tax years", "repeat": true, "min": 3, "max": 3,
     "fields": [{"name": "income", "label": "Income", "type": "integer",
                 "required": true}]}

A group with "source": {"kind": "record", "path": "family"} is read from the
record; without a source its rows are typed.
"""

import datetime
import re
from decimal import Decimal, InvalidOperation

from . import paths

TYPES = ("text", "date", "integer", "decimal")
CONVERSIONS = ("name", "national_id")
# Filled in by the portal itself, so a field list may not reuse the names.
SYSTEM_FIELDS = {"translator_name": "text", "translator_name_kana": "text"}

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_FIELD_KEYS = {"name", "label", "type", "required", "source", "convert"}
_GROUP_KEYS = {"name", "label", "repeat", "min", "max", "source", "fields"}


def is_group(field):
    return bool(field.get("repeat"))


def is_typed(field):
    """True when staff type this field or group, false when the record fills it."""
    return field.get("source", {"kind": "typed"}).get("kind") == "typed"


def _common_errors(field, where, allowed_keys):
    errors = []
    extra = sorted(set(field) - allowed_keys)
    if extra:
        errors.append(f"{where}: unknown keys {', '.join(extra)}.")
    if not isinstance(field.get("label"), str) or not field["label"].strip():
        errors.append(f"{where}: needs a label.")
    return errors


def _field_errors(field, where, group_source=None, in_group=False):
    errors = _common_errors(field, where, _FIELD_KEYS)
    type_ = field.get("type")
    if type_ not in TYPES:
        errors.append(f"{where}: type must be one of {', '.join(TYPES)}.")
    if not isinstance(field.get("required"), bool):
        errors.append(f"{where}: required must be true or false.")
    convert = field.get("convert")
    if convert is not None and (convert not in CONVERSIONS or type_ != "text"):
        errors.append(f"{where}: convert must be one of {', '.join(CONVERSIONS)}, on a text field.")

    if in_group:
        if "source" in field:
            errors.append(f"{where}: a field inside a group takes its source from the group.")
        if group_source is not None:
            item_fields = paths.LISTS[group_source].item_fields
            if field["name"] not in item_fields:
                errors.append(f"{where}: the record list '{group_source}' has no such field.")
            elif item_fields[field["name"]] != type_:
                errors.append(f"{where}: type must be {item_fields[field['name']]}.")
            if convert is not None:
                errors.append(f"{where}: convert applies to typed fields only.")
        return errors

    source = field.get("source")
    if not isinstance(source, dict) or source.get("kind") not in ("record", "typed"):
        errors.append(f"{where}: source must have kind 'record' or 'typed'.")
        return errors
    if source["kind"] == "record":
        path = source.get("path")
        if set(source) != {"kind", "path"} or not paths.is_scalar(path):
            errors.append(f"{where}: unknown record path.")
        elif paths.SCALARS[path].type != type_:
            errors.append(f"{where}: type must be {paths.SCALARS[path].type}.")
        if convert is not None:
            errors.append(f"{where}: convert applies to typed fields only.")
    else:
        if set(source) - {"kind", "compare"}:
            errors.append(f"{where}: a typed source takes only 'compare'.")
        compare = source.get("compare")
        if compare is not None:
            if not paths.is_scalar(compare):
                errors.append(f"{where}: unknown record path to compare with.")
            elif paths.SCALARS[compare].type != type_:
                errors.append(f"{where}: type must be {paths.SCALARS[compare].type}.")
    return errors


def _group_errors(group, where):
    errors = _common_errors(group, where, _GROUP_KEYS)
    low, high = group.get("min"), group.get("max")
    if not (type(low) is int and type(high) is int and 0 <= low <= high and high >= 1):
        errors.append(f"{where}: min and max must be whole numbers with 0 <= min <= max.")
    group_source = None
    if "source" in group:
        source = group["source"]
        if (
            not isinstance(source, dict)
            or set(source) != {"kind", "path"}
            or source["kind"] != "record"
            or not paths.is_list(source["path"])
        ):
            errors.append(f"{where}: a group's source must be a record list.")
            return errors
        group_source = source["path"]
    fields = group.get("fields")
    if not isinstance(fields, list) or not fields:
        errors.append(f"{where}: needs at least one field.")
        return errors
    seen = set()
    for inner in fields:
        name = inner.get("name") if isinstance(inner, dict) else None
        if not isinstance(name, str) or not _NAME.match(name) or inner.get("repeat"):
            errors.append(f"{where}: every field in a group needs a plain name.")
            continue
        if name in seen:
            errors.append(f"{where}: field '{name}' appears twice.")
        seen.add(name)
        errors += _field_errors(inner, f"{where}, field '{name}'", group_source, in_group=True)
    return errors


def validate_field_list(field_list, core_fields=()):
    """Return a list of problems with a field list. Empty means it is valid."""
    if not isinstance(field_list, list):
        return ["The field list must be a list."]
    errors, seen = [], set()
    for position, field in enumerate(field_list, start=1):
        name = field.get("name") if isinstance(field, dict) else None
        if not isinstance(name, str) or not _NAME.match(name):
            errors.append(
                f"Field {position}: name must be lower-case letters, digits and underscores."
            )
            continue
        where = f"Field '{name}'"
        if name in seen:
            errors.append(f"{where}: appears twice.")
        seen.add(name)
        if name in SYSTEM_FIELDS:
            errors.append(f"{where}: this name is reserved.")
        errors += _group_errors(field, where) if is_group(field) else _field_errors(field, where)
    if not isinstance(core_fields, (list, tuple)):
        errors.append("The core fields must be a list of field names.")
        core_fields = ()
    for core in core_fields:
        if not isinstance(core, str) or core not in seen:
            errors.append(f"Core field '{core}' is missing.")
    return errors
```

The imports of `datetime`, `Decimal` and `InvalidOperation` are used by the second half of this file, added in Task 4.

- [ ] **Step 5: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_fieldlist.py -q
```

Expected: `28 passed`, exit code 0.

- [ ] **Step 6: Commit**

```powershell
git add documents/fieldlist.py tests/office.py tests/test_fieldlist.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: validate a variant's field list" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 4: Typed values: parsing, storing and required fields

Typed values arrive from the entry form as text. `parse_values` turns them into what is stored and rejects anything that does not fit the field list. An empty required field is deliberately not an error here: staff must be able to save a half-typed document. It is reported by `missing_required`, which the checks (Task 20) and the filling engine (Task 9) both use.

**Files:**
- Modify: `documents/fieldlist.py`
- Test: `tests/test_values.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_values.py`:

```python
import datetime
from decimal import Decimal

import pytest

from documents.fieldlist import missing_required, parse_values, to_native

from .office import FIELDS

RAW = {
    "issue_date": "2011-08-20",
    "years": [
        {"label": " 2008-2009 ", "income": "12,000", "rate": "5.50"},
        {"label": "2009-2010", "income": "", "rate": ""},
    ],
}


def test_typed_values_are_parsed_into_what_is_stored():
    clean, errors = parse_values(FIELDS, RAW)

    assert errors == {}
    assert clean == {
        "issue_date": "2011-08-20",
        "years": [
            {"label": "2008-2009", "income": 12000, "rate": "5.50"},
            {"label": "2009-2010", "income": None, "rate": None},
        ],
    }


def test_parsing_stored_values_again_changes_nothing():
    clean, _ = parse_values(FIELDS, RAW)

    assert parse_values(FIELDS, clean) == (clean, {})


@pytest.mark.parametrize(
    "raw, key",
    [
        ({"issue_date": "20/8/2011", "years": RAW["years"]}, "issue_date"),
        ({"years": [RAW["years"][0], {"label": "x", "income": "12.5"}]}, "years.2.income"),
        ({"years": [RAW["years"][0], {"label": "x", "rate": "about five"}]}, "years.2.rate"),
        ({"years": [RAW["years"][0]]}, "years"),
        ({"years": "2010"}, "years"),
        ({"years": RAW["years"], "shoe_size": "9"}, "shoe_size"),
        ({"years": RAW["years"], "applicant_name": "TYPED OVER THE RECORD"}, "applicant_name"),
        ({"years": [RAW["years"][0], {"label": "x", "colour": "red"}]}, "years.2.colour"),
    ],
)
def test_values_that_do_not_fit_the_field_list_are_rejected(raw, key):
    _, errors = parse_values(FIELDS, raw)

    assert key in errors


def test_stored_values_become_python_values():
    assert to_native("date", "2011-08-20") == datetime.date(2011, 8, 20)
    assert to_native("decimal", "5.50") == Decimal("5.50")
    assert to_native("integer", 12000) == 12000
    assert to_native("date", None) is None


def test_missing_required_values_are_listed_by_key():
    scalars = {"applicant_name": "", "birth_date": None}
    groups = {"family": [], "years": [{"label": "2008-2009", "income": None}]}

    assert missing_required(FIELDS, scalars, groups) == ["applicant_name", "years", "years.1.income"]
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_values.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `missing_required`.

- [ ] **Step 3: Write the implementation**

Add to the end of `documents/fieldlist.py`:

```python
def parse_value(type_, value):
    """Turn one typed value into what is stored as JSON.

    Text is stored as text, a date as "YYYY-MM-DD", a whole number as a
    number and a decimal as text, so no precision is lost. Nothing typed is
    stored as "" for text and null for the rest. Raises ValueError."""
    if isinstance(value, str):
        value = value.strip()
    if value is None or value == "":
        return "" if type_ == "text" else None
    if type_ == "text":
        if not isinstance(value, str):
            raise ValueError("Enter text.")
        return value
    if type_ == "date":
        if isinstance(value, datetime.date):
            return value.isoformat()
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except (TypeError, ValueError):
            raise ValueError("Enter a date as YYYY-MM-DD.") from None
    if isinstance(value, (bool, float)):
        raise ValueError("Enter a number.")
    text = str(value).replace(",", "")
    if type_ == "integer":
        if not re.fullmatch(r"-?\d+", text):
            raise ValueError("Enter a whole number.")
        return int(text)
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a number.") from None
    if not number.is_finite():
        raise ValueError("Enter a number.")
    return format(number, "f")


def to_native(type_, stored):
    """The Python value for a stored value: a date or Decimal where it applies."""
    if stored is None or stored == "":
        return stored
    if type_ == "date":
        return datetime.date.fromisoformat(stored)
    if type_ == "decimal":
        return Decimal(stored)
    return stored


def parse_values(field_list, raw):
    """Check typed values against a field list.

    Returns (clean, errors). `clean` is what to store; `errors` maps a field
    key such as "issue_date" or "years.2.income" to a message. An empty
    required field is not an error here: it is a blocking check, so a
    half-entered document can still be saved."""
    if not isinstance(raw, dict):
        return {}, {"": "Values must be an object."}
    clean, errors, typed_names = {}, {}, set()
    for field in field_list:
        name = field["name"]
        if not is_typed(field):
            continue
        typed_names.add(name)
        if not is_group(field):
            try:
                clean[name] = parse_value(field["type"], raw.get(name))
            except ValueError as error:
                errors[name] = str(error)
            continue
        rows = raw.get(name, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            errors[name] = "Must be a list of rows."
            continue
        if not field["min"] <= len(rows) <= field["max"]:
            errors[name] = f"Needs between {field['min']} and {field['max']} rows."
        inner_names = {inner["name"] for inner in field["fields"]}
        clean[name] = []
        for number, row in enumerate(rows, start=1):
            clean_row = {}
            for extra in sorted(set(row) - inner_names):
                errors[f"{name}.{number}.{extra}"] = "This is not a field of this group."
            for inner in field["fields"]:
                try:
                    clean_row[inner["name"]] = parse_value(inner["type"], row.get(inner["name"]))
                except ValueError as error:
                    errors[f"{name}.{number}.{inner['name']}"] = str(error)
            clean[name].append(clean_row)
    for key in raw:
        if key not in typed_names:
            errors[key] = "This is not a typed field of this document."
    return clean, errors


def missing_required(field_list, scalars, groups):
    """Keys of required fields that have no value, for example
    ["issue_date", "years.2.income"]. `scalars` and `groups` are the values
    about to be printed."""
    missing = []
    for field in field_list:
        name = field["name"]
        if not is_group(field):
            if field["required"] and scalars.get(name) in (None, ""):
                missing.append(name)
            continue
        rows = groups.get(name, [])
        if len(rows) < field["min"]:
            missing.append(name)
        for number, row in enumerate(rows, start=1):
            for inner in field["fields"]:
                if inner["required"] and row.get(inner["name"]) in (None, ""):
                    missing.append(f"{name}.{number}.{inner['name']}")
    return missing
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_values.py tests/test_fieldlist.py -q
```

Expected: `40 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/fieldlist.py tests/test_values.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: parse typed values against a field list" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 5: Formatters

A template decides how a value is written: `{{issue_date|jp_date}}`. The set is small and fixed. Dates are always written as text in the form the template asks for; no Excel date serial number is ever produced, which settles the "date cells" question from the template test.

**Files:**
- Create: `documents/formatters.py`
- Test: `tests/test_formatters.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_formatters.py`:

```python
import datetime
from decimal import Decimal

import pytest

from documents.formatters import FORMATTERS, FormatError, render

DAY = datetime.date(2027, 3, 5)


@pytest.mark.parametrize(
    "formatter, expected",
    [
        ("year", "2027"),
        ("month2", "03"),
        ("day2", "05"),
        ("ymd_slash", "2027/3/5"),
        ("dmy_slash", "5/3/2027"),
        ("jp_date", "2027年3月5日"),
    ],
)
def test_date_formatters(formatter, expected):
    assert render(DAY, formatter) == expected


def test_upper():
    assert render("Example Company", "upper") == "EXAMPLE COMPANY"


@pytest.mark.parametrize("formatter", sorted(FORMATTERS))
def test_an_empty_value_is_written_as_nothing(formatter):
    assert render(None, formatter) == ""
    assert render("", formatter) == ""


def test_without_a_formatter_values_are_written_plainly():
    assert render("Test") == "Test"
    assert render(12000) == "12000"
    assert render(Decimal("5.50")) == "5.50"
    assert render(Decimal("1E+3")) == "1000"
    assert render(DAY) == "2027-03-05"


def test_a_date_formatter_refuses_text():
    with pytest.raises(FormatError):
        render("2027-03-05", "year")


def test_each_formatter_says_which_type_it_is_for():
    assert {f.for_type for f in FORMATTERS.values()} == {"date", "text"}
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_formatters.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.formatters`.

- [ ] **Step 3: Write the implementation**

Create `documents/formatters.py`:

```python
"""How a value is written into a template: {{name|formatter}}.

Dates are always written as text in the form the template asks for. An
empty value is written as nothing, whatever the formatter."""

import datetime
from decimal import Decimal


class FormatError(Exception):
    pass


def _date(render):
    def formatter(value):
        if not isinstance(value, datetime.date):
            raise FormatError("needs a date")
        return render(value)

    formatter.for_type = "date"
    return formatter


def _upper(value):
    return str(value).upper()


_upper.for_type = "text"

FORMATTERS = {
    "year": _date(lambda d: str(d.year)),
    "month2": _date(lambda d: f"{d.month:02d}"),
    "day2": _date(lambda d: f"{d.day:02d}"),
    "ymd_slash": _date(lambda d: f"{d.year}/{d.month}/{d.day}"),
    "dmy_slash": _date(lambda d: f"{d.day}/{d.month}/{d.year}"),
    "jp_date": _date(lambda d: f"{d.year}年{d.month}月{d.day}日"),
    "upper": _upper,
}


def render(value, formatter=None):
    """The text to write for a value. `formatter` is a name from FORMATTERS."""
    if value is None or value == "":
        return ""
    if formatter is not None:
        return FORMATTERS[formatter](value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_formatters.py -q
```

Expected: `17 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/formatters.py tests/test_formatters.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: placeholder formatters" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 6: Placeholders

This module defines the placeholder syntax and the patterns that find text nodes in each kind of part. Everything in `documents/filling/` works on the XML as text, as `spike/fill.py` did. Parts are never parsed and re-serialised with `xml.etree`: that rewrites namespace prefixes and can produce a file Word refuses to open.

A placeholder is recognised only inside a text node: `<w:t>` in Word, `<t>` in Excel shared strings, `<a:t>` in drawings. Attributes are never touched.

**Files:**
- Create: `documents/filling/__init__.py`, `documents/filling/placeholders.py`
- Test: `tests/test_placeholders.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_placeholders.py`:

```python
from documents.filling.placeholders import (
    WORD_PARAGRAPH,
    WORD_TEXT,
    broken,
    find,
    substitute,
)

from .office import para


def test_finds_each_kind_of_placeholder():
    found = find("{{name}} {{birth_date|year}} {{family.name_en}} {{ years.2.income }}")

    assert [(p.group, p.index, p.name, p.formatter) for p in found] == [
        (None, None, "name", None),
        (None, None, "birth_date", "year"),
        ("family", None, "name_en", None),
        ("years", 2, "income", None),
    ]
    assert [p.key for p in found] == ["name", "birth_date", "family.name_en", "years.2.income"]
    assert found[3].raw == "{{ years.2.income }}"


def test_text_that_only_looks_like_a_placeholder_is_ignored():
    assert find("{name} {{Name}} {{a.b.c}} {{}} {{a b}}") == []


def test_substitute_replaces_or_leaves_alone():
    result = substitute("{{a}}-{{b}}", lambda p: "1" if p.name == "a" else None)

    assert result == "1-{{b}}"


def test_a_placeholder_split_across_runs_is_reported():
    xml = para("{{na", "me}}") + para("{{whole}}")

    problems = broken(xml, WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "{{name}} is split" in problems[0]


def test_a_placeholder_with_a_missing_brace_is_reported():
    problems = broken(para("{{name}"), WORD_PARAGRAPH, WORD_TEXT)

    assert len(problems) == 1
    assert "not written correctly" in problems[0]


def test_whole_placeholders_are_not_reported():
    assert broken(para("{{a}}", " and ", "{{b|year}}"), WORD_PARAGRAPH, WORD_TEXT) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_placeholders.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling`.

- [ ] **Step 3: Write the implementation**

Create an empty `documents/filling/__init__.py`.

Create `documents/filling/placeholders.py`:

```python
"""Placeholders: {{name}}, {{name|formatter}}, {{group.field}} inside a
repeating table row, and {{group.2.field}} for row 2 of a fixed-size group.

Placeholders are looked for only inside text nodes, never in tags or
attributes: <w:t> in Word, <t> in Excel shared strings, <a:t> in drawings."""

import re
from collections import Counter
from dataclasses import dataclass

PATTERN = re.compile(
    r"\{\{\s*([a-z][a-z0-9_]*)(?:\.([a-z0-9_]+))?(?:\.([a-z0-9_]+))?\s*"
    r"(?:\|\s*([a-z0-9_]+)\s*)?\}\}"
)

WORD_TEXT = re.compile(r"(<w:t(?: [^>]*)?>)([^<]*)(</w:t>)")
WORD_PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.S)
WORD_ROW = re.compile(r"<w:tr[ >].*?</w:tr>", re.S)
SHEET_TEXT = re.compile(r"(<t(?: [^>]*)?>)([^<]*)(</t>)")
SHARED_STRING = re.compile(r"<si>.*?</si>|<si/>", re.S)
PHONETIC = re.compile(r"<rPh\b.*?</rPh>|<phoneticPr\b[^>]*/>", re.S)
DRAWING_TEXT = re.compile(r"(<a:t(?: [^>]*)?>)([^<]*)(</a:t>)")
DRAWING_PARAGRAPH = re.compile(r"<a:p>.*?</a:p>", re.S)


@dataclass(frozen=True)
class Placeholder:
    raw: str  # as written, for example "{{years.2.income}}"
    group: str | None
    index: int | None  # row number from 1, for {{group.2.field}}
    name: str
    formatter: str | None

    @property
    def key(self):
        """The field it names, without spacing or formatter: "years.2.income"."""
        parts = [self.group, self.index, self.name]
        return ".".join(str(part) for part in parts if part is not None)


def _parse(match):
    first, second, third, formatter = match.groups()
    if third is not None:
        if not second.isdigit():
            return None
        return Placeholder(match.group(0), first, int(second), third, formatter)
    if second is not None:
        return Placeholder(match.group(0), first, None, second, formatter)
    return Placeholder(match.group(0), None, None, first, formatter)


def find(text):
    """Every well-formed placeholder in a piece of text, in order."""
    found = (_parse(match) for match in PATTERN.finditer(text))
    return [placeholder for placeholder in found if placeholder is not None]


def substitute(text, replace):
    """Replace each placeholder in `text` with replace(placeholder). When
    replace returns None the placeholder is left as it is."""

    def swap(match):
        placeholder = _parse(match)
        if placeholder is None:
            return match.group(0)
        new = replace(placeholder)
        return match.group(0) if new is None else new

    return PATTERN.sub(swap, text)


def broken(xml, paragraph, text):
    """Placeholders that cannot be filled because they are not typed as one
    piece: split across text runs, or with a brace missing. Returns
    messages. `paragraph` and `text` are the patterns for this kind of part."""
    problems = []
    for block in paragraph.finditer(xml):
        pieces = [node.group(2) for node in text.finditer(block.group(0))]
        joined = "".join(pieces)
        whole = Counter(p.raw for p in find(joined))
        inside = Counter(p.raw for piece in pieces for p in find(piece))
        for raw in whole - inside:
            problems.append(f"{raw} is split across text runs; type it again in one go.")
        if "{{" in PATTERN.sub("", joined) or "}}" in PATTERN.sub("", joined):
            problems.append("A placeholder is not written correctly near: " + joined[:40])
    return problems
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_placeholders.py -q
```

Expected: `6 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling tests/test_placeholders.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: placeholder syntax and detection of broken placeholders" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 7: Fill Word text and repeating rows

`Values` answers one question for the fillers: what text does this placeholder get? It also drops the characters XML 1.0 does not allow, such as a control character pasted along with text from a scan; one of those inside a Word file makes Word refuse to open it. `fill_word_part` then does two passes over a Word part. First, table rows that hold `{{group.field}}` placeholders are copied once per row of that group. The rows of one group that stand directly after one another form a block and are copied together: the personal record's family block is three table rows per person. With no rows to print, the block is removed. Second, every remaining placeholder is replaced.

**Files:**
- Create: `documents/filling/values.py`, `documents/filling/word.py`
- Test: `tests/test_fill_word.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_fill_word.py`:

```python
import datetime

from documents.filling.values import Values
from documents.filling.word import fill_word_part

from .office import FIELDS, para, row, table

PEOPLE = [
    {"name_en": "TEST PERSON TWO", "birth_date": datetime.date(1969, 2, 11)},
    {"name_en": "TEST PERSON THREE", "birth_date": None},
]


def values(scalars=None, groups=None):
    return Values(FIELDS, scalars or {}, groups or {})


def test_replaces_placeholders_inside_text_only():
    xml = '<w:p w:rsidR="{{applicant_name}}">' + para("Name: {{applicant_name}}")[5:]

    result = fill_word_part(xml, values({"applicant_name": "TEST PERSON ONE"}))

    assert "<w:t>Name: TEST PERSON ONE</w:t>" in result
    assert 'w:rsidR="{{applicant_name}}"' in result


def test_escapes_what_it_writes():
    result = fill_word_part(para("{{applicant_name}}"), values({"applicant_name": "A & <B>"}))

    assert "<w:t>A &amp; &lt;B&gt;</w:t>" in result


def test_characters_xml_does_not_allow_are_dropped():
    # A control character pasted with the text would make Word refuse the file.
    pasted = "TEST\x0b PERSON\x00 ONE\ufffe\tA\nB"

    result = fill_word_part(para("{{applicant_name}}"), values({"applicant_name": pasted}))

    assert "<w:t>TEST PERSON ONE\tA\nB</w:t>" in result


def test_dates_are_written_piece_by_piece():
    xml = para("{{birth_date|year}}", "(Y) ", "{{birth_date|month2}}", "(M) ", "{{birth_date|day2}}")

    result = fill_word_part(xml, values({"birth_date": datetime.date(2003, 5, 17)}))

    assert "<w:t>2003</w:t>" in result and "<w:t>05</w:t>" in result and "<w:t>17</w:t>" in result


def test_a_block_of_rows_is_copied_once_per_person():
    block = row("Name", "{{family.name_en}}") + row("Born", "{{family.birth_date|year}}")
    xml = table(row("Family"), block, row("End"))

    result = fill_word_part(xml, values(groups={"family": PEOPLE}))

    assert result.count("<w:tr>") == 6
    assert result.index("TEST PERSON TWO") < result.index("1969") < result.index("TEST PERSON THREE")
    assert "{{" not in result
    assert result.index("Family") < result.index("TEST PERSON TWO")
    assert result.index("TEST PERSON THREE") < result.index("End")


def test_a_block_is_removed_when_there_is_nobody():
    xml = table(row("Family"), row("{{family.name_en}}"), row("End"))

    result = fill_word_part(xml, values(groups={"family": []}))

    assert result == table(row("Family"), row("End"))


def test_two_tables_repeat_separately():
    xml = table(row("{{family.name_en}}")) + para("between") + table(row("{{family.name_en}}"))

    result = fill_word_part(xml, values(groups={"family": PEOPLE}))

    assert result.count("TEST PERSON TWO") == 2
    assert result.count("<w:tbl>") == 2


def test_a_numbered_row_is_filled_without_copying():
    xml = table(row("{{years.1.label}}", "{{years.2.label}}", "{{years.2.income}}"))
    groups = {"years": [{"label": "2008-2009", "income": 1}, {"label": "2009-2010", "income": 2}]}

    result = fill_word_part(xml, values(groups=groups))

    assert result == table(row("2008-2009", "2009-2010", "2"))


def test_an_unknown_placeholder_is_left_as_it_is():
    assert fill_word_part(para("{{shoe_size}}"), values()) == para("{{shoe_size}}")
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_fill_word.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.values`.

- [ ] **Step 3: Write the implementation**

Create `documents/filling/values.py`:

```python
"""The values a template is filled with, and how each placeholder reads them."""

import re

from documents.fieldlist import SYSTEM_FIELDS, is_group
from documents.formatters import render

# Characters XML 1.0 does not allow, such as a control character pasted
# from a scan's text layer. One of them would make Word refuse the file.
_FORBIDDEN = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


class Values:
    """`scalars` maps a field name to its value; `groups` maps a group name
    to a list of rows, each a dict. Values are Python values: text, a date,
    an int, a Decimal or None."""

    def __init__(self, field_list, scalars, groups):
        self.scalars = scalars
        self.groups = groups
        self.scalar_types = dict(SYSTEM_FIELDS)
        self.group_types = {}
        self.group_max = {}
        for field in field_list:
            if is_group(field):
                self.group_types[field["name"]] = {f["name"]: f["type"] for f in field["fields"]}
                self.group_max[field["name"]] = field["max"]
            else:
                self.scalar_types[field["name"]] = field["type"]

    def type_of(self, placeholder):
        """The field type a placeholder names, or None when there is no such field."""
        if placeholder.group is None:
            return self.scalar_types.get(placeholder.name)
        return self.group_types.get(placeholder.group, {}).get(placeholder.name)

    def get(self, placeholder, row=None):
        """The value for a placeholder. `row` is the current row when the
        placeholder is {{group.field}} inside a repeating table row."""
        if placeholder.group is None:
            return self.scalars.get(placeholder.name)
        if placeholder.index is None:
            return None if row is None else row.get(placeholder.name)
        rows = self.groups.get(placeholder.group, [])
        if placeholder.index > len(rows):
            return None
        return rows[placeholder.index - 1].get(placeholder.name)

    def text(self, placeholder, row=None):
        """The text to write for a placeholder, or None to leave it alone."""
        if self.type_of(placeholder) is None:
            return None
        return _FORBIDDEN.sub("", render(self.get(placeholder, row), placeholder.formatter))
```

Create `documents/filling/word.py`:

```python
"""Fill the text of a Word part (word/document.xml, headers, footers)."""

from xml.sax.saxutils import escape

from .placeholders import WORD_ROW, WORD_TEXT, find, substitute


def row_group(row_xml):
    """The repeating groups named by {{group.field}} placeholders in a table row."""
    groups = set()
    for node in WORD_TEXT.finditer(row_xml):
        groups |= {p.group for p in find(node.group(2)) if p.group and p.index is None}
    return groups


def _replace(xml, values, group=None, row=None):
    """Replace placeholders inside text nodes. {{group.field}} is filled
    only for `group`, from `row`."""

    def value_for(placeholder):
        if placeholder.group and placeholder.index is None:
            if placeholder.group != group:
                return None
            text = values.text(placeholder, row)
        else:
            text = values.text(placeholder)
        return None if text is None else escape(text)

    return WORD_TEXT.sub(
        lambda node: node.group(1) + substitute(node.group(2), value_for) + node.group(3), xml
    )


def _expand_rows(xml, values):
    """Copy each block of repeating rows once per row of its group.

    A block is the table rows, one straight after another, that hold
    placeholders of the same group. With no rows to print it is removed."""
    out, position = [], 0
    block, block_group = [], None

    def flush():
        nonlocal block, block_group
        if block:
            text = "".join(block)
            for row in values.groups.get(block_group, []):
                out.append(_replace(text, values, block_group, row))
        block, block_group = [], None

    for match in WORD_ROW.finditer(xml):
        groups = row_group(match.group(0))
        group = next(iter(groups)) if len(groups) == 1 else None
        between = xml[position : match.start()]
        if between or group != block_group:
            flush()
        out.append(between)
        if group is None:
            out.append(match.group(0))
        else:
            block.append(match.group(0))
            block_group = group
        position = match.end()
    flush()
    out.append(xml[position:])
    return "".join(out)


def fill_word_part(xml, values):
    return _replace(_expand_rows(xml, values), values)
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_fill_word.py -q
```

Expected: `9 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/values.py documents/filling/word.py tests/test_fill_word.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: fill Word text and repeating table rows" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 8: Fill Excel strings, number cells and drawings

Excel keeps cell text in `xl/sharedStrings.xml`; a cell in the sheet holds only the position of its string. Three rules:

- **Text.** Placeholders inside a shared string are replaced there.
- **Numbers.** A shared string that is exactly one placeholder of an `integer` or `decimal` field, with no formatter, becomes a real number: the string is emptied, and every cell pointing at it loses `t="s"` and gets the number as its value. The cell is found through the string's position, never by searching the sheet for digits, which is what the template test warned about. With no value, the cell stays an empty text cell.
- **Phonetic guides.** A changed string loses its `<rPh>` and `<phoneticPr>` elements, which described the old text. Untouched strings keep theirs.

Text inside drawn shapes (`xl/drawings/drawingN.xml`, the seal circle) is replaced in the same way as Word text.

Repeating rows are not supported in Excel in this plan. A group is printed with numbered placeholders: `{{years.1.income}}`, `{{years.2.income}}`.

**Files:**
- Create: `documents/filling/excel.py`
- Test: `tests/test_fill_excel.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_fill_excel.py`:

```python
import datetime
from decimal import Decimal

from documents.filling.excel import fill_drawing, fill_shared_strings, fill_sheet
from documents.filling.values import Values

from .office import FIELDS, drawing_xml, shared_strings_xml, sheet_xml

GROUPS = {
    "years": [
        {"label": "2008-2009", "income": 12000, "rate": Decimal("5.50")},
        {"label": "2009-2010", "income": None, "rate": None},
    ]
}
WITH_GUIDE = '<si><t>名前 {{applicant_name}}</t><rPh sb="0" eb="2"><t>ナマエ</t></rPh><phoneticPr fontId="1"/></si>'
UNTOUCHED = '<si><t>年収</t><rPh sb="0" eb="2"><t>ネンシュウ</t></rPh><phoneticPr fontId="1"/></si>'


def values(scalars=None):
    return Values(FIELDS, scalars or {}, GROUPS)


def test_text_is_replaced_in_shared_strings():
    xml = shared_strings_xml(["Date: {{issue_date|dmy_slash}}", "{{years.1.label}} and {{years.2.label}}"])

    result, numbers = fill_shared_strings(xml, values({"issue_date": datetime.date(2011, 8, 20)}))

    assert "<t>Date: 20/8/2011</t>" in result
    assert "<t>2008-2009 and 2009-2010</t>" in result
    assert numbers == {}


def test_a_number_placeholder_alone_in_a_string_becomes_a_number_cell():
    strings = shared_strings_xml(["Income", "{{years.1.income}}", "{{years.1.rate}}"])
    sheet = sheet_xml({"A1": 0, "B1": 1, "C1": 2, "D1": "1"})

    strings, numbers = fill_shared_strings(strings, values())
    sheet = fill_sheet(sheet, numbers)

    assert numbers == {1: "12000", 2: "5.50"}
    assert '<c r="B1" s="2"><v>12000</v></c>' in sheet
    assert '<c r="C1" s="2"><v>5.50</v></c>' in sheet
    assert '<c r="A1" s="2" t="s"><v>0</v></c>' in sheet
    assert '<c r="D1" s="2"><v>1</v></c>' in sheet
    assert "{{" not in strings


def test_a_number_with_no_value_stays_an_empty_text_cell():
    strings = shared_strings_xml(["{{years.2.income}}"])

    strings, numbers = fill_shared_strings(strings, values())

    assert numbers == {}
    assert "<si><t></t></si>" in strings


def test_a_number_inside_a_sentence_is_written_as_text():
    strings, numbers = fill_shared_strings(shared_strings_xml(["Total {{years.1.income}}"]), values())

    assert numbers == {}
    assert "<t>Total 12000</t>" in strings


def test_a_changed_string_loses_its_phonetic_guide_and_others_keep_theirs():
    xml = shared_strings_xml([WITH_GUIDE, UNTOUCHED])

    result, _ = fill_shared_strings(xml, values({"applicant_name": "TEST PERSON ONE"}))

    assert "<si><t>名前 TEST PERSON ONE</t></si>" in result
    assert UNTOUCHED in result


def test_text_in_a_drawing_is_replaced():
    result = fill_drawing(drawing_xml("Seal of {{applicant_name}}"), values({"applicant_name": "A & B"}))

    assert "<a:t>Seal of A &amp; B</a:t>" in result
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_fill_excel.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.excel`.

- [ ] **Step 3: Write the implementation**

Create `documents/filling/excel.py`:

```python
"""Fill the parts of an Excel file: shared strings, sheets and drawings."""

import re
from xml.sax.saxutils import escape

from .placeholders import DRAWING_TEXT, PHONETIC, SHARED_STRING, SHEET_TEXT, find, substitute

_CELL = re.compile(r"<c ([^>/]*)>(.*?)</c>", re.S)
_STRING_REF = re.compile(r"<v>(\d+)</v>")
_STRING_TYPE = re.compile(r'\s*\bt="s"')
_NUMBER_TYPES = ("integer", "decimal")


def _escaped(values):
    def value_for(placeholder):
        text = values.text(placeholder)
        return None if text is None else escape(text)

    return value_for


def fill_shared_strings(xml, values):
    """Return (xml, numbers). Placeholders in each string are replaced.

    A string that is exactly one placeholder of a number field is emptied
    instead, and its position and number are returned in `numbers`, so the
    sheet can hold a real number there. A changed string loses its phonetic
    guide, which described the old text."""
    numbers, position = {}, -1

    def fill(match):
        nonlocal position
        position += 1
        item = PHONETIC.sub("", match.group(0))
        placeholders = find("".join(node.group(2) for node in SHEET_TEXT.finditer(item)))
        if not placeholders:
            return match.group(0)
        only = placeholders[0]
        text = "".join(node.group(2) for node in SHEET_TEXT.finditer(item)).strip()
        if (
            len(placeholders) == 1
            and text == only.raw
            and only.formatter is None
            and values.type_of(only) in _NUMBER_TYPES
            and values.get(only) not in (None, "")
        ):
            numbers[position] = values.text(only)
            return "<si><t></t></si>"
        return SHEET_TEXT.sub(
            lambda node: node.group(1) + substitute(node.group(2), _escaped(values)) + node.group(3),
            item,
        )

    return SHARED_STRING.sub(fill, xml), numbers


def fill_sheet(xml, numbers):
    """Turn each cell that points at a string in `numbers` into a number cell."""

    def fill(match):
        attributes, body = match.groups()
        reference = _STRING_REF.search(body)
        if not _STRING_TYPE.search(attributes) or reference is None:
            return match.group(0)
        number = numbers.get(int(reference.group(1)))
        if number is None:
            return match.group(0)
        return f"<c {_STRING_TYPE.sub('', attributes)}><v>{number}</v></c>"

    return _CELL.sub(fill, xml)


def fill_drawing(xml, values):
    return DRAWING_TEXT.sub(
        lambda node: node.group(1) + substitute(node.group(2), _escaped(values)) + node.group(3), xml
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_fill_excel.py -q
```

Expected: `6 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/excel.py tests/test_fill_excel.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: fill Excel shared strings, number cells and drawing text" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 9: The engine: packages, scanning and the fill report

`fill()` is the one entry point the rest of the portal uses. It reads the package, scans it for problems and, only when there are none, fills the parts and writes the result. Every part it does not fill is written back with the exact bytes it was read with. Three kinds of problem are reported, in words staff can act on: a placeholder that names no field, a placeholder that is split across runs or malformed, and a required value that is missing.

The template can be given as a path or as an open binary file, because stored templates will not always be on a local disk (Plan 4).

**Files:**
- Create: `documents/filling/package.py`, `documents/filling/scan.py`, `documents/filling/engine.py`
- Test: `tests/test_engine.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_engine.py`:

```python
import datetime
import zipfile

import pytest

from documents.filling.engine import fill
from documents.filling.package import NotOffice

from .office import BINARY, FIELDS, make_docx, make_xlsx, para, read_part, row, table, text_of

SCALARS = {"applicant_name": "TEST PERSON ONE", "birth_date": datetime.date(2003, 5, 17)}
GROUPS = {
    "family": [{"name_en": "TEST PERSON TWO", "birth_date": None}],
    "years": [{"label": "2008-2009", "income": 12000}, {"label": "2009-2010", "income": 13000}],
}


def test_fills_a_word_file_and_leaves_other_parts_alone(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("{{applicant_name}}") + table(row("{{family.name_en}}")))
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, SCALARS, GROUPS)

    assert report.ok
    document = text_of(dst, "word/document.xml")
    assert "TEST PERSON ONE" in document and "TEST PERSON TWO" in document
    assert read_part(dst, "word/media/image1.bin") == BINARY
    with zipfile.ZipFile(src) as before, zipfile.ZipFile(dst) as after:
        assert before.namelist() == after.namelist()


def test_fills_an_excel_file_with_text_numbers_and_the_drawing(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx",
        ["{{years.1.label}}", "{{years.1.income}}"],
        {"A1": 0, "B1": 1},
        drawing="Seal of {{applicant_name}}",
    )
    dst = tmp_path / "out.xlsx"

    report = fill(src, "in.xlsx", dst, FIELDS, SCALARS, GROUPS)

    assert report.ok
    assert "<t>2008-2009</t>" in text_of(dst, "xl/sharedStrings.xml")
    assert '<c r="B1" s="2"><v>12000</v></c>' in text_of(dst, "xl/worksheets/sheet1.xml")
    assert "Seal of TEST PERSON ONE" in text_of(dst, "xl/drawings/drawing1.xml")
    assert read_part(dst, "xl/printerSettings/printerSettings1.bin") == BINARY
    assert read_part(dst, "xl/workbook.xml") == read_part(src, "xl/workbook.xml")


def test_reads_the_template_from_an_open_file(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("{{applicant_name}}"))

    with open(src, "rb") as handle:
        report = fill(handle, "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)

    assert report.ok


@pytest.mark.parametrize(
    "body, scalars, expected",
    [
        (para("{{shoe_size}}"), SCALARS, "unknown field: {{shoe_size}}"),
        (para("{{applicant", "_name}}"), SCALARS, "split across text runs"),
        (para("{{applicant_name}}"), {"applicant_name": ""}, "required value is missing: applicant_name"),
    ],
)
def test_a_problem_is_reported_and_nothing_is_written(tmp_path, body, scalars, expected):
    src = make_docx(tmp_path / "in.docx", body)
    dst = tmp_path / "out.docx"

    report = fill(src, "in.docx", dst, FIELDS, scalars, GROUPS)

    assert not report.ok
    assert any(expected in message for message in report.messages()), report.messages()
    assert not dst.exists()


def test_other_kinds_of_file_are_refused(tmp_path):
    (tmp_path / "in.txt").write_text("hello")

    with pytest.raises(NotOffice):
        fill(tmp_path / "in.txt", "in.txt", tmp_path / "out.txt", FIELDS, SCALARS, GROUPS)
    with pytest.raises(NotOffice):
        fill(tmp_path / "in.txt", "in.docx", tmp_path / "out.docx", FIELDS, SCALARS, GROUPS)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_engine.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.engine`.

- [ ] **Step 3: Write the implementation**

Create `documents/filling/package.py`:

```python
"""Read and write an Office file as a zip package of parts.

A .docx or .xlsx file is a zip archive. Only the parts the filler changes
are rewritten; every other part is copied byte for byte, so drawn shapes,
images, fonts and printer settings survive."""

import zipfile


class NotOffice(Exception):
    pass


def kind_of(filename):
    """'word' or 'excel', decided by the file name."""
    name = str(filename).lower()
    if name.endswith(".docx"):
        return "word"
    if name.endswith(".xlsx"):
        return "excel"
    raise NotOffice("Templates must be .docx or .xlsx files.")


def read_package(source):
    """Return (entries, parts): the zip entries in order, and name -> bytes.
    `source` is a path or a binary file object."""
    try:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            return entries, {entry.filename: archive.read(entry.filename) for entry in entries}
    except zipfile.BadZipFile:
        raise NotOffice("This is not a Word or Excel file.") from None


def write_package(destination, entries, parts):
    """Write the parts back in their original order."""
    with zipfile.ZipFile(destination, "w") as archive:
        for entry in entries:
            archive.writestr(entry, parts[entry.filename])
```

Create `documents/filling/scan.py`:

```python
"""Find every placeholder in an Office package, and the ones that are broken."""

import re
from dataclasses import dataclass, field

from .placeholders import (
    DRAWING_PARAGRAPH,
    DRAWING_TEXT,
    PHONETIC,
    SHARED_STRING,
    SHEET_TEXT,
    WORD_PARAGRAPH,
    WORD_ROW,
    WORD_TEXT,
    Placeholder,
    broken,
    find,
)

_WORD_PART = re.compile(r"^word/(document|header\d*|footer\d*)\.xml$")
_DRAWING_PART = re.compile(r"^xl/drawings/drawing\d+\.xml$")
_SHEET_PART = re.compile(r"^xl/worksheets/sheet\d+\.xml$")
SHARED_STRINGS_PART = "xl/sharedStrings.xml"


def word_parts(parts):
    return [name for name in parts if _WORD_PART.match(name)]


def drawing_parts(parts):
    return [name for name in parts if _DRAWING_PART.match(name)]


def sheet_parts(parts):
    return [name for name in parts if _SHEET_PART.match(name)]


@dataclass(frozen=True)
class Found:
    placeholder: Placeholder
    part: str
    row: int | None  # which Word table row it is in, counted through the part


@dataclass
class Scan:
    found: list = field(default_factory=list)
    broken: list = field(default_factory=list)
    nested_tables: bool = False


def _scan_word(name, xml, result):
    rows = [(m.start(), m.end()) for m in WORD_ROW.finditer(xml)]
    if any("<w:tbl>" in xml[start:end] for start, end in rows):
        result.nested_tables = True
    for node in WORD_TEXT.finditer(xml):
        row = next((n for n, (start, end) in enumerate(rows) if start <= node.start() < end), None)
        result.found += [Found(p, name, row) for p in find(node.group(2))]
    result.broken += broken(xml, WORD_PARAGRAPH, WORD_TEXT)


def scan(kind, parts):
    """`parts` maps part names to bytes, as read_package returns them."""
    result = Scan()
    if kind == "word":
        for name in word_parts(parts):
            _scan_word(name, parts[name].decode("utf-8"), result)
        return result
    if SHARED_STRINGS_PART in parts:
        xml = PHONETIC.sub("", parts[SHARED_STRINGS_PART].decode("utf-8"))
        for node in SHEET_TEXT.finditer(xml):
            result.found += [Found(p, SHARED_STRINGS_PART, None) for p in find(node.group(2))]
        result.broken += broken(xml, SHARED_STRING, SHEET_TEXT)
    for name in drawing_parts(parts):
        xml = parts[name].decode("utf-8")
        for node in DRAWING_TEXT.finditer(xml):
            result.found += [Found(p, name, None) for p in find(node.group(2))]
        result.broken += broken(xml, DRAWING_PARAGRAPH, DRAWING_TEXT)
    return result
```

Create `documents/filling/engine.py`:

```python
"""Fill a Word or Excel template with a document's values."""

from dataclasses import dataclass, field

from documents.fieldlist import missing_required

from .excel import fill_drawing, fill_shared_strings, fill_sheet
from .package import kind_of, read_package, write_package
from .scan import SHARED_STRINGS_PART, drawing_parts, scan, sheet_parts, word_parts
from .values import Values
from .word import fill_word_part


@dataclass
class FillReport:
    unknown: list = field(default_factory=list)  # placeholders naming no field
    broken: list = field(default_factory=list)  # split across runs or malformed
    missing: list = field(default_factory=list)  # required fields with no value

    @property
    def ok(self):
        return not (self.unknown or self.broken or self.missing)

    def messages(self):
        lines = [f"The template has a placeholder for an unknown field: {raw}" for raw in self.unknown]
        lines += self.broken
        lines += [f"A required value is missing: {key}" for key in self.missing]
        return lines


def fill(source, filename, destination, field_list, scalars, groups):
    """Fill the template `source` (a path or binary file object, named
    `filename`) and write the result to `destination`.

    Returns a FillReport. When the report is not ok, nothing is written."""
    kind = kind_of(filename)
    entries, parts = read_package(source)
    values = Values(field_list, scalars, groups)
    scanned = scan(kind, parts)
    report = FillReport(
        unknown=sorted({f.placeholder.raw for f in scanned.found if values.type_of(f.placeholder) is None}),
        broken=scanned.broken,
        missing=missing_required(field_list, scalars, groups),
    )
    if not report.ok:
        return report

    def rewrite(name, fill_part):
        parts[name] = fill_part(parts[name].decode("utf-8")).encode("utf-8")

    if kind == "word":
        for name in word_parts(parts):
            rewrite(name, lambda xml: fill_word_part(xml, values))
    else:
        numbers = {}
        if SHARED_STRINGS_PART in parts:
            xml, numbers = fill_shared_strings(parts[SHARED_STRINGS_PART].decode("utf-8"), values)
            parts[SHARED_STRINGS_PART] = xml.encode("utf-8")
        if numbers:
            for name in sheet_parts(parts):
                rewrite(name, lambda xml: fill_sheet(xml, numbers))
        for name in drawing_parts(parts):
            rewrite(name, lambda xml: fill_drawing(xml, values))
    write_package(destination, entries, parts)
    return report
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_engine.py -q
```

Expected: `7 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/package.py documents/filling/scan.py documents/filling/engine.py tests/test_engine.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: template filling engine with a report of problems" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 10: Template validator

A template is checked against its variant's field list before it is accepted, so a mistake is found at upload and not when a student's file is due. The validator reports: placeholders that name no field, placeholders split across runs, a date without a formatter, a formatter used on the wrong type, `{{group.field}}` outside a table row or in Excel, a numbered row beyond the group's `max`, a table row that mixes two groups, and repeating rows in a file with nested tables. Fields the template never prints are listed separately; that is allowed.

**Files:**
- Create: `documents/filling/validate.py`
- Test: `tests/test_template_validate.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_template_validate.py`:

```python
import pytest

from documents.filling.validate import validate_template

from .office import FIELDS, make_docx, make_xlsx, para, row, table

GOOD = (
    para("{{applicant_name}} {{birth_date|year}} {{issue_date|jp_date}} {{translator_name}}")
    + table(row("{{family.name_en}}", "{{family.birth_date|ymd_slash}}"))
    + para("{{years.1.label}} {{years.2.income}}")
)


def test_a_good_word_template_passes_and_lists_its_placeholders(tmp_path):
    src = make_docx(tmp_path / "t.docx", GOOD)

    report = validate_template(src, "t.docx", FIELDS)

    assert report.ok, report.errors
    assert report.placeholders == [
        "applicant_name", "birth_date", "family.birth_date", "family.name_en",
        "issue_date", "translator_name", "years.1.label", "years.2.income",
    ]
    assert report.unused == []


def test_fields_the_template_never_prints_are_listed(tmp_path):
    src = make_docx(tmp_path / "t.docx", para("{{applicant_name}}"))

    report = validate_template(src, "t.docx", FIELDS)

    assert report.ok
    assert report.unused == ["birth_date", "issue_date", "family", "years"]


@pytest.mark.parametrize(
    "body, expected",
    [
        (para("{{shoe_size}}"), "not in the field list"),
        (para("{{family.shoe_size}}"), "not in the field list"),
        (para("{{applicant", "_name}}"), "split across text runs"),
        (para("{{birth_date}}"), "needs a formatter"),
        (para("{{birth_date|shout}}"), "unknown formatter"),
        (para("{{applicant_name|year}}"), "is for date fields"),
        (para("{{birth_date|upper}}"), "is for text fields"),
        (para("{{family.name_en}}"), "must be inside a table row"),
        (para("{{years.3.label}}"), "has no row 3"),
        (table(row("{{family.name_en}}", "{{years.label}}")), "mixes placeholders of two"),
        (table(row(table(row("x")))) + table(row("{{family.name_en}}")), "nested tables"),
    ],
)
def test_a_bad_word_template_is_reported(tmp_path, body, expected):
    src = make_docx(tmp_path / "t.docx", body)

    report = validate_template(src, "t.docx", FIELDS)

    assert any(expected in error for error in report.errors), report.errors


def test_excel_templates_are_checked_in_strings_and_drawings(tmp_path):
    src = make_xlsx(tmp_path / "t.xlsx", ["{{years.1.income}}", "{{family.name_en}}"], {"A1": 0},
                    drawing="{{shoe_size}}")

    report = validate_template(src, "t.xlsx", FIELDS)

    assert any("not supported in Excel" in error for error in report.errors)
    assert any("{{shoe_size}} names a field" in error for error in report.errors)
    assert "years.1.income" in report.placeholders


def test_an_open_file_can_be_checked(tmp_path):
    src = make_docx(tmp_path / "t.docx", GOOD)

    with open(src, "rb") as handle:
        assert validate_template(handle, "t.docx", FIELDS).ok


def test_files_that_are_not_office_files_are_reported(tmp_path):
    text = tmp_path / "t.docx"
    text.write_text("hello")
    word = make_docx(tmp_path / "real.docx", GOOD)

    assert validate_template(text, "t.docx", FIELDS).errors == ["This is not a Word or Excel file."]
    assert validate_template(word, "t.pdf", FIELDS).errors == ["Templates must be .docx or .xlsx files."]
    assert "not a excel file" in validate_template(word, "t.xlsx", FIELDS).errors[0]
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_template_validate.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.validate`.

- [ ] **Step 3: Write the implementation**

Create `documents/filling/validate.py`:

```python
"""Check a template against a variant's field list before it is accepted."""

from dataclasses import dataclass, field

from documents.formatters import FORMATTERS

from .package import NotOffice, kind_of, read_package
from .scan import SHARED_STRINGS_PART, scan
from .values import Values

_REQUIRED_PART = {"word": "word/document.xml", "excel": SHARED_STRINGS_PART}


@dataclass
class TemplateReport:
    placeholders: list = field(default_factory=list)  # every field key found
    errors: list = field(default_factory=list)
    unused: list = field(default_factory=list)  # fields the template never prints

    @property
    def ok(self):
        return not self.errors


def _placeholder_errors(kind, found, values):
    placeholder = found.placeholder
    raw = placeholder.raw
    type_ = values.type_of(placeholder)
    if type_ is None:
        return [f"{raw} names a field that is not in the field list."]
    errors = []
    if placeholder.group is not None and placeholder.index is None:
        if kind == "excel":
            errors.append(f"{raw}: repeating rows are not supported in Excel; number the row.")
        elif found.row is None:
            errors.append(f"{raw} must be inside a table row.")
    if placeholder.index is not None and not 1 <= placeholder.index <= values.group_max[placeholder.group]:
        errors.append(f"{raw}: the group has no row {placeholder.index}.")
    formatter = placeholder.formatter
    if formatter is None:
        if type_ == "date":
            errors.append(f"{raw} is a date and needs a formatter, for example |ymd_slash.")
    elif formatter not in FORMATTERS:
        errors.append(f"{raw} uses an unknown formatter.")
    elif FORMATTERS[formatter].for_type != type_:
        errors.append(f"{raw}: |{formatter} is for {FORMATTERS[formatter].for_type} fields.")
    return errors


def validate_template(source, filename, field_list):
    """Return a TemplateReport for the template `source` (a path or binary
    file object, named `filename`)."""
    report = TemplateReport()
    try:
        kind = kind_of(filename)
        _, parts = read_package(source)
    except NotOffice as error:
        report.errors.append(str(error))
        return report
    if _REQUIRED_PART[kind] not in parts:
        report.errors.append(f"The file does not match its name: it is not a {kind} file.")
        return report

    values = Values(field_list, {}, {})
    scanned = scan(kind, parts)
    report.errors += scanned.broken
    row_groups = {}
    for found in scanned.found:
        placeholder = found.placeholder
        report.errors += _placeholder_errors(kind, found, values)
        if placeholder.group is not None and placeholder.index is None and found.row is not None:
            row_groups.setdefault((found.part, found.row), set()).add(placeholder.group)
    if any(len(groups) > 1 for groups in row_groups.values()):
        report.errors.append("A table row mixes placeholders of two repeating groups.")
    if row_groups and scanned.nested_tables:
        report.errors.append("Repeating rows are not supported in a file with nested tables.")

    report.errors = list(dict.fromkeys(report.errors))
    report.placeholders = sorted({found.placeholder.key for found in scanned.found})
    used = {f.placeholder.group or f.placeholder.name for f in scanned.found}
    report.unused = [f["name"] for f in field_list if f["name"] not in used]
    return report
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_template_validate.py -q
```

Expected: `16 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/validate.py tests/test_template_validate.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: validate a template against a field list" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 11: Catalogue models and admin

`DocumentType`, `Variant` and `Template` (spec section 6, "The catalogue"). A variant validates its field list, including the document type's core fields. A template validates its file against the variant's field list and numbers its versions per variant; old versions are kept and never edited. All three are maintained in Django's admin, which only administrators can open (`User.is_staff` follows `is_administrator`).

**Files:**
- Create: `documents/models.py`, `documents/admin.py`, `documents/migrations/0001_initial.py` (generated)
- Test: `tests/test_catalogue_models.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_catalogue_models.py`:

```python
import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse

from accounts.models import User
from cases.models import School
from documents.models import DocumentType, Template, Variant

from .office import FIELDS, make_docx, para

pytestmark = pytest.mark.django_db


@pytest.fixture
def school_form():
    return DocumentType.objects.create(
        code="test-form", name="Test form", kind="school_form",
        core_fields=["applicant_name"],
    )


@pytest.fixture
def variant(school_form):
    school = School.objects.get(name="Edo Cultural Center")
    return Variant.objects.create(document_type=school_form, name="Test school", school=school, field_list=FIELDS)


def upload(tmp_path, body, name="template.docx"):
    path = make_docx(tmp_path / name, body)
    return SimpleUploadedFile(name, path.read_bytes())


def test_document_type_codes_are_unique(school_form):
    with pytest.raises(IntegrityError):
        DocumentType.objects.create(code="test-form", name="Again", kind="school_form")


def test_a_variant_checks_its_field_list_and_core_fields(school_form, variant):
    variant.full_clean()

    variant.field_list = [f for f in FIELDS if f["name"] != "applicant_name"]
    with pytest.raises(ValidationError, match="Core field 'applicant_name' is missing"):
        variant.full_clean()

    variant.field_list = [{"name": "Bad Name"}]
    with pytest.raises(ValidationError, match="lower-case"):
        variant.full_clean()


def test_a_school_form_needs_a_school_and_a_translation_takes_none(school_form, variant):
    variant.school = None
    with pytest.raises(ValidationError, match="needs a school"):
        variant.full_clean()

    translation = DocumentType.objects.create(code="tax", name="Tax", kind="translation")
    wrong = Variant(document_type=translation, name="standard", school=School.objects.first(), field_list=FIELDS)
    with pytest.raises(ValidationError, match="needs a school"):
        wrong.full_clean()


def test_template_versions_count_up_per_variant(variant, tmp_path):
    first = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    second = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))

    assert (first.version, second.version) == (1, 2)
    assert variant.templates.first() == second
    assert first.file.name.startswith(f"templates/{variant.pk}/")
    assert first.file.name.endswith(".docx")


def test_a_template_is_checked_against_the_field_list_before_it_is_saved(variant, tmp_path):
    good = Template(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    bad = Template(variant=variant, file=upload(tmp_path, para("{{shoe_size}}")))

    good.clean()
    good.save()
    with pytest.raises(ValidationError, match="not in the field list"):
        bad.clean()
    assert good.file.read()[:2] == b"PK"


def test_the_admin_accepts_a_good_template_and_refuses_a_bad_one(client, variant, tmp_path):
    admin = User.objects.create(email="admin@school.test", is_administrator=True)
    client.force_login(admin)
    add = reverse("admin:documents_template_add")

    refused = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, para("{{shoe_size}}"))})
    accepted = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, para("{{applicant_name}}"))})

    assert refused.status_code == 200
    assert b"not in the field list" in refused.content
    assert accepted.status_code == 302
    template = Template.objects.get()
    assert (template.version, template.uploaded_by) == (1, admin)


def test_the_admin_refuses_a_bad_field_list(client, school_form):
    admin = User.objects.create(email="admin@school.test", is_administrator=True)
    client.force_login(admin)

    response = client.post(
        reverse("admin:documents_variant_add"),
        {"document_type": school_form.pk, "name": "x", "school": School.objects.first().pk,
         "field_list": '[{"name": "Bad Name"}]'},
    )

    assert response.status_code == 200
    assert b"lower-case" in response.content
    assert not Variant.objects.filter(name="x").exists()


def test_staff_cannot_open_the_catalogue_admin(client):
    client.force_login(User.objects.create(email="staff@school.test"))

    assert client.get(reverse("admin:documents_variant_changelist")).status_code == 302
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue_models.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.models`.

- [ ] **Step 3: Write the models and the admin**

Create `documents/models.py`:

```python
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Max

from .fieldlist import validate_field_list
from .filling.validate import validate_template


class DocumentType(models.Model):
    """What a school asks for: a school form, a translation or an original."""

    class Kind(models.TextChoices):
        SCHOOL_FORM = "school_form", "School form"
        TRANSLATION = "translation", "Translation"
        ORIGINAL_ONLY = "original_only", "Original only"

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    core_fields = models.JSONField(
        default=list, blank=True, help_text="Field names every variant must include."
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Variant(models.Model):
    """One format of a document type: a school's form, a bank's layout."""

    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="variants")
    name = models.CharField(max_length=100)
    school = models.ForeignKey(
        "cases.School", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        help_text="Set for a school form, empty for everything else.",
    )
    field_list = models.JSONField(default=list)

    class Meta:
        ordering = ["document_type__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["document_type", "name"], name="one_variant_per_name")
        ]

    def clean(self):
        if self.document_type_id is None:
            return
        errors = validate_field_list(self.field_list, self.document_type.core_fields)
        if errors:
            raise ValidationError({"field_list": errors})
        is_school_form = self.document_type.kind == DocumentType.Kind.SCHOOL_FORM
        if is_school_form != (self.school_id is not None):
            raise ValidationError({"school": "A school form needs a school; other documents take none."})

    def __str__(self):
        return f"{self.document_type.name} ({self.name})"


def template_path(instance, filename):
    return f"templates/{instance.variant_id}/{filename}"


class Template(models.Model):
    """A Word or Excel file with placeholders. Old versions are kept."""

    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="templates")
    version = models.PositiveIntegerField(editable=False)
    file = models.FileField(upload_to=template_path, max_length=300)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["variant", "version"], name="one_template_per_version")
        ]

    def clean(self):
        if not self.file or self.variant_id is None:
            return
        report = validate_template(self.file.file, self.file.name, self.variant.field_list)
        self.file.file.seek(0)
        if not report.ok:
            raise ValidationError({"file": report.errors})

    def save(self, *args, **kwargs):
        if self.version is None:
            newest = self.variant.templates.aggregate(newest=Max("version"))["newest"]
            self.version = (newest or 0) + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.variant} v{self.version}"
```

Create `documents/admin.py`:

```python
from django.contrib import admin

from .models import DocumentType, Template, Variant

# Only setup data is in the admin, and only administrators can open it.
# Documents themselves are worked on in the portal's own screens, where
# every view and change is written to the audit log.


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "kind")


@admin.register(Variant)
class VariantAdmin(admin.ModelAdmin):
    list_display = ("document_type", "name", "school")
    list_filter = ("document_type",)


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ("variant", "version", "uploaded_at", "uploaded_by")
    list_filter = ("variant",)
    fields = ("variant", "file")

    def has_change_permission(self, request, obj=None):
        # A template is never edited: upload a new version instead.
        return False

    def save_model(self, request, obj, form, change):
        obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)
```

- [ ] **Step 4: Create the migration and run the tests**

```powershell
.venv\Scripts\python manage.py makemigrations documents
```

Expected: `documents\migrations\0001_initial.py` with three models and two constraints.

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue_models.py -q
```

Expected: `8 passed`, exit code 0.

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Expected: `No changes detected`, exit code 0. CI runs this same check.

- [ ] **Step 5: Commit**

```powershell
git add documents/models.py documents/admin.py documents/migrations tests/test_catalogue_models.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: document types, variants and versioned templates" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 12: inspect_template

The school's real templates are finished documents: they hold a past student's values and as many table rows as that student needed. Before a recipe can be written or checked, someone has to see what is inside, with positions.

`inspect_template` prints structure only: every part of the package with its size and, for XML parts, how many pieces of text it holds; every Word table with its row count; every text run with its number, its place and its length; every empty table cell; every Excel sheet name, shared string (with the cells that use it), number cell and formula cell; every piece of drawing text. Where a text holds placeholders it lists them. It prints no text from the file, so an agent may run it and its output may be shown.

The count of text pieces per part is what keeps anything from being invisible: a part the engine never reads, such as comments or document properties, still shows up with its count. Content that makes a file unusable as a template (Task 13 refuses it) is listed on lines that start with `refused:`.

`--show-text` adds the text itself, including the whole text of the parts the engine never fills. That is a past student's data. It is for the user, in their own terminal, and its output goes nowhere else: not into a file, not into a pull request, not into a chat. An agent never runs it.

The command writes UTF-8 whatever code page the Windows console uses; without that, printing Japanese text to a console set to a Western code page stops with `UnicodeEncodeError`.

**Files:**
- Create: `documents/filling/inspect.py`, `documents/management/__init__.py`, `documents/management/commands/__init__.py`, `documents/management/commands/inspect_template.py`
- Test: `tests/test_inspect.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_inspect.py`:

```python
import io

import pytest
from django.core.management import call_command

from documents.filling.inspect import blockers, describe, sha256_of, text_node_count
from documents.filling.package import NotOffice

from .office import make_docx, make_xlsx, para, row, table

EMPTY_CELL = "<w:tc><w:p w:rsidR=\"001\"/></w:tc>"
BODY = (
    para("Name:", "OLD NAME")
    + table(
        row("School", "From"),
        row("OLD SCHOOL A", "3001"),
        row("OLD SCHOOL B", "3002"),
        "<w:tr>" + EMPTY_CELL + EMPTY_CELL + "</w:tr>",
    )
)
GUIDE = '<si><t>年収</t><rPh sb="0" eb="2"><t>ネンシュウ</t></rPh></si>'
# Each of these makes prepare_template refuse the file: (part, content, word in the message).
BLOCKED_WORD = [
    ("word/document.xml",
     '<w:document><w:body><w:p><w:ins w:id="1"><w:r><w:t>new</w:t></w:r></w:ins></w:p></w:body></w:document>',
     "tracked changes"),
    ("word/document.xml",
     "<w:document><w:body><w:p><w:del><w:r><w:delText>old</w:delText></w:r></w:del></w:p></w:body></w:document>",
     "tracked changes"),
    ("word/header1.xml", "<w:hdr><w:p><w:r><w:delText>old</w:delText></w:r></w:p></w:hdr>", "tracked changes"),
    ("word/comments.xml", "<w:comments/>", "comments"),
    ("word/footnotes.xml", "<w:footnotes><w:footnote><w:p><w:r><w:t>a note</w:t></w:r></w:p></w:footnote></w:footnotes>",
     "footnote or endnote"),
    ("word/endnotes.xml", "<w:endnotes><w:endnote><w:p><w:r><w:t>a note</w:t></w:r></w:p></w:endnote></w:endnotes>",
     "footnote or endnote"),
]
BLOCKED_EXCEL = [
    ("xl/comments1.xml", "<comments><commentList/></comments>", "cell comments"),
    ("xl/worksheets/sheet2.xml",
     '<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>typed in place</t></is></c></row></sheetData></worksheet>',
     "inline strings"),
]


def test_inspect_lists_structure_without_any_text(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY + para("Name: {{applicant_name}} {{birth_date|year}}"))

    lines = describe(src)

    assert lines[0] == f"sha256 {sha256_of(src)}"
    assert "word/document.xml table 0: 4 rows" in lines
    assert "word/document.xml text 1 (body): 8 characters" in lines
    assert "word/document.xml text 4 (table 0 row 1): 12 characters" in lines
    assert "word/document.xml table 0 row 3 cell 1: empty" in lines
    assert (
        "word/document.xml text 8 (body): 44 characters, "
        "placeholders {{applicant_name}} {{birth_date|year}}"
    ) in lines
    assert "OLD" not in "\n".join(lines) and "3001" not in "\n".join(lines)


def test_show_text_adds_the_text(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY)

    lines = describe(src, show_text=True)

    assert "word/document.xml text 1 (body): 8 characters, text 'OLD NAME'" in lines


def test_inspect_lists_strings_cells_sheet_names_and_drawing_text(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx", ["OLD NAME", GUIDE], {"A1": 0, "B1": "12000", "C1": 0, "D1": "=B1*2"},
        drawing="OLD SEAL",
    )

    lines = describe(src)

    assert "sheet 1 name: 6 characters" in lines
    assert "string 0 (A1, C1): 8 characters" in lines
    assert "string 1 (unused): 2 characters" in lines
    assert "xl/worksheets/sheet1.xml cell B1: number" in lines
    assert "xl/worksheets/sheet1.xml cell D1: formula" in lines
    assert "xl/drawings/drawing1.xml text 0: 8 characters" in lines
    assert "OLD" not in "\n".join(lines) and "12000" not in "\n".join(lines)

    shown = describe(src, show_text=True)
    assert "sheet 1 name: 6 characters, text 'Sheet1'" in shown
    assert "string 1 (unused): 2 characters, text '年収'" in shown
    assert "xl/worksheets/sheet1.xml cell B1: number, value 12000" in shown


def test_every_part_is_listed_with_its_text_nodes(tmp_path):
    core = "<cp:coreProperties><dc:creator>OLD AUTHOR</dc:creator><dc:title></dc:title></cp:coreProperties>"
    src = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/core.xml": core, "customXml/item1.xml": "<a> </a>"})

    lines = describe(src)

    assert f"part docProps/core.xml: {len(core)} bytes, 1 text nodes" in lines
    assert "part customXml/item1.xml: 8 bytes, 0 text nodes" in lines
    assert "part word/media/image1.bin: 256 bytes" in lines
    assert any(line.startswith("part word/document.xml: ") and line.endswith(", 8 text nodes") for line in lines)
    assert "OLD AUTHOR" not in "\n".join(lines)

    shown = describe(src, show_text=True)
    assert "part docProps/core.xml text: 'OLD AUTHOR'" in shown
    assert not any(line.startswith("part word/document.xml text:") for line in shown)


def test_text_nodes_are_counted_wherever_they_are():
    assert text_node_count("<a><b>one</b><c> </c><d>two<e/>three</d></a>") == 3


@pytest.mark.parametrize("name, content, expected", BLOCKED_WORD)
def test_word_content_the_engine_never_reads_is_reported(tmp_path, name, content, expected):
    src = make_docx(tmp_path / "in.docx", BODY, extra={name: content})

    refused = [line for line in describe(src) if line.startswith("refused: ")]

    assert len(refused) == 1
    assert refused[0].startswith(f"refused: {name}") and expected in refused[0]
    assert any(line.startswith(f"part {name}: ") for line in describe(src))


@pytest.mark.parametrize("name, content, expected", BLOCKED_EXCEL)
def test_excel_content_the_engine_never_reads_is_reported(tmp_path, name, content, expected):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    refused = [line for line in describe(src) if line.startswith("refused: ")]

    assert len(refused) == 1
    assert refused[0].startswith(f"refused: {name}") and expected in refused[0]


def test_ordinary_files_have_nothing_refused(tmp_path):
    separators = "<w:footnotes><w:footnote w:type=\"separator\"><w:p/></w:footnote></w:footnotes>"
    borders = para("x").replace("<w:p>", "<w:p><w:pPr><w:insideH w:val=\"single\"/></w:pPr>")
    docx = make_docx(tmp_path / "in.docx", BODY + borders, extra={"word/footnotes.xml": separators})
    xlsx = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0})

    assert not [line for line in describe(docx) + describe(xlsx) if line.startswith("refused")]
    assert blockers({"word/media/image1.bin": b"\xff<w:ins>"}) == []


def test_the_command_prints_structure_and_text_only_on_request(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY)

    call_command("inspect_template", str(src))
    assert capsys.readouterr().out.splitlines() == describe(src)

    call_command("inspect_template", str(src), "--show-text")
    assert capsys.readouterr().out.splitlines() == describe(src, show_text=True)


def test_the_command_writes_utf8_whatever_the_console_uses(tmp_path):
    src = make_docx(tmp_path / "in.docx", para("氏名"))
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252")

    call_command("inspect_template", str(src), "--show-text", stdout=console)
    console.flush()

    assert "text '氏名'" in raw.getvalue().decode("utf-8")


def test_other_files_are_refused(tmp_path):
    (tmp_path / "in.pdf").write_bytes(b"%PDF-1.7")

    with pytest.raises(NotOffice):
        describe(tmp_path / "in.pdf")
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_inspect.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.inspect`.

- [ ] **Step 3: Write the implementation**

Create two empty files: `documents/management/__init__.py` and `documents/management/commands/__init__.py`.

Create `documents/filling/inspect.py`:

```python
"""List what is inside a template, with the positions a recipe refers to.

By default only structure is listed: part names, positions, lengths and
placeholders. The text itself, which in an unprepared template is a past
student's data, is listed only when `show_text` is asked for."""

import hashlib
import re

from .package import kind_of, read_package
from .placeholders import (
    DRAWING_TEXT,
    PHONETIC,
    SHARED_STRING,
    SHEET_TEXT,
    WORD_ROW,
    WORD_TEXT,
    find,
)
from .scan import SHARED_STRINGS_PART, drawing_parts, sheet_parts, word_parts

WORD_TABLE = re.compile(r"<w:tbl>.*?</w:tbl>", re.S)
WORD_CELL = re.compile(r"<w:tc>.*?</w:tc>", re.S)
SHEET_CELL = re.compile(r'<c r="([A-Z]+\d+)"([^>/]*)>(.*?)</c>', re.S)
FORMULA = re.compile(r"<f[ >/]")
_VALUE = re.compile(r"<v>([^<]*)</v>")
_SHEET_NAME = re.compile(r'<sheet [^>]*?\bname="([^"]*)"')
# Any text between two tags that is not only spacing.
_CHARACTER_DATA = re.compile(r">([^<]*[^<\s][^<]*)<")
_TRACKED = re.compile(r"<w:(?:ins|del|delText)[ >/]")
_INLINE_STRING = re.compile(r"<is[ >]")
_XML_NAMES = (".xml", ".rels", ".vml")


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def is_xml(name):
    return name.lower().endswith(_XML_NAMES)


def text_node_count(xml):
    """How many pieces of text an XML part holds, wherever they are."""
    return len(_CHARACTER_DATA.findall(xml))


def blockers(parts):
    """Reasons prepare_template refuses a package: kinds of content the
    filling engine never reads, where a past student's data could stay
    unseen. Each message names the part."""
    problems = []
    for name in sorted(parts):
        if not is_xml(name):
            continue
        xml = parts[name].decode("utf-8", "replace")
        if name.startswith("word/") and _TRACKED.search(xml):
            problems.append(f"{name} has tracked changes. Accept or reject them all in Word.")
        if name == "word/comments.xml":
            problems.append(f"{name}: the document has comments. Delete them in Word.")
        if name in ("word/footnotes.xml", "word/endnotes.xml") and any(
            node.group(2).strip() for node in WORD_TEXT.finditer(xml)
        ):
            problems.append(f"{name} has footnote or endnote text. Templates cannot have notes.")
        if re.fullmatch(r"xl/comments\d*\.xml", name):
            problems.append(f"{name}: the workbook has cell comments. Delete them in Excel.")
        if name.startswith("xl/worksheets/") and _INLINE_STRING.search(xml):
            problems.append(f"{name} has inline strings, which the filling engine does not read.")
    return problems


def word_rows(xml):
    """[(table, row, start, end)] for every table row of a Word part."""
    rows = []
    for table_number, table in enumerate(WORD_TABLE.finditer(xml)):
        for row_number, row in enumerate(WORD_ROW.finditer(table.group(0))):
            rows.append((table_number, row_number, table.start() + row.start(), table.start() + row.end()))
    return rows


def string_text(item):
    """The text of one shared string, without its phonetic guide."""
    return "".join(node.group(2) for node in SHEET_TEXT.finditer(PHONETIC.sub("", item)))


def _about(text, show_text):
    """What may be said about a piece of text: its length and the
    placeholders in it, and the text itself only when asked for."""
    note = f"{len(text)} characters"
    placeholders = [placeholder.raw for placeholder in find(text)]
    if placeholders:
        note += ", placeholders " + " ".join(placeholders)
    if show_text:
        note += f", text {text!r}"
    return note


def _describe_word(name, xml, lines, show_text):
    rows = word_rows(xml)
    tables = {}
    for table, _, _, _ in rows:
        tables[table] = tables.get(table, 0) + 1
    for table, count in tables.items():
        lines.append(f"{name} table {table}: {count} rows")
    for number, node in enumerate(WORD_TEXT.finditer(xml)):
        place = next(
            (f"table {t} row {r}" for t, r, start, end in rows if start <= node.start() < end), "body"
        )
        lines.append(f"{name} text {number} ({place}): {_about(node.group(2), show_text)}")
    for table, row, start, end in rows:
        for cell_number, cell in enumerate(WORD_CELL.finditer(xml[start:end])):
            if not WORD_TEXT.search(cell.group(0)):
                lines.append(f"{name} table {table} row {row} cell {cell_number}: empty")


def _describe_excel(parts, lines, show_text):
    if "xl/workbook.xml" in parts:
        names = _SHEET_NAME.findall(parts["xl/workbook.xml"].decode("utf-8"))
        for number, sheet_name in enumerate(names, start=1):
            lines.append(f"sheet {number} name: {_about(sheet_name, show_text)}")
    used = {}
    for name in sheet_parts(parts):
        for cell in SHEET_CELL.finditer(parts[name].decode("utf-8")):
            ref, attributes, body = cell.groups()
            value = _VALUE.search(body)
            if FORMULA.search(body):
                lines.append(f"{name} cell {ref}: formula")
            elif value is None:
                continue
            elif 't="s"' in attributes:
                used.setdefault(int(value.group(1)), []).append(ref)
            else:
                shown = f", value {value.group(1)}" if show_text else ""
                lines.append(f"{name} cell {ref}: number{shown}")
    if SHARED_STRINGS_PART in parts:
        items = SHARED_STRING.findall(parts[SHARED_STRINGS_PART].decode("utf-8"))
        for number, item in enumerate(items):
            cells = ", ".join(used.get(number, [])) or "unused"
            lines.append(f"string {number} ({cells}): {_about(string_text(item), show_text)}")
    for name in drawing_parts(parts):
        for number, node in enumerate(DRAWING_TEXT.finditer(parts[name].decode("utf-8"))):
            lines.append(f"{name} text {number}: {_about(node.group(2), show_text)}")


def describe(path, show_text=False):
    """Return the lines that inspect_template prints."""
    kind = kind_of(path)
    entries, parts = read_package(path)
    lines = [f"sha256 {sha256_of(path)}"]
    if kind == "word":
        detailed = set(word_parts(parts))
    else:
        detailed = {SHARED_STRINGS_PART, *sheet_parts(parts), *drawing_parts(parts)}
    for entry in entries:
        name, content = entry.filename, parts[entry.filename]
        if not is_xml(name):
            lines.append(f"part {name}: {len(content)} bytes")
            continue
        texts = _CHARACTER_DATA.findall(content.decode("utf-8", "replace"))
        lines.append(f"part {name}: {len(content)} bytes, {len(texts)} text nodes")
        if show_text and texts and name not in detailed:
            # Parts the engine never fills are shown whole, so the owner
            # can see what a recipe cannot reach.
            lines.append(f"part {name} text: " + " | ".join(repr(text.strip()) for text in texts))
    lines += [f"refused: {problem}" for problem in blockers(parts)]
    if kind == "word":
        for name in word_parts(parts):
            _describe_word(name, parts[name].decode("utf-8"), lines, show_text)
    else:
        _describe_excel(parts, lines, show_text)
    return lines
```

Create `documents/management/commands/inspect_template.py`:

```python
from django.core.management.base import BaseCommand

from documents.filling.inspect import describe


class Command(BaseCommand):
    help = (
        "List a template's parts, tables, text runs, shared strings and cells with the "
        "positions a recipe uses. Shows structure only: lengths and placeholders, no text. "
        "--show-text adds the text, which in an unprepared template is a past student's "
        "data: for the owner's own terminal only, never to be pasted anywhere."
    )

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument(
            "--show-text",
            action="store_true",
            help="Also print the text. Personal data: your own terminal only.",
        )

    def handle(self, *args, path, show_text, **options):
        # A Windows console may use a code page that cannot write Japanese.
        # Write UTF-8 whatever the console is set to.
        stream = getattr(self.stdout, "_out", None)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
        for line in describe(path, show_text=show_text):
            self.stdout.write(line)
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_inspect.py -q
```

Expected: `17 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/inspect.py documents/management tests/test_inspect.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: inspect_template lists a template's structure without its text" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 13: prepare_template and recipes

A recipe turns a real template into a placeholder template. It is a JSON file of positions and placeholders, so it contains no personal data and is committed under `documents/recipes/`. The source file and the prepared template stay under `private\`.

A recipe records the SHA-256 of the file it was written for and refuses any other file, because its positions would point at the wrong text. Every position refers to the source file exactly as `inspect_template` prints it, whatever order the operations are listed in.

Two things happen whatever the recipe says:

- **Cleaning.** The author, last editor and title in `docProps/core.xml`, and the company and manager in `docProps/app.xml`, are blanked. The folder path Excel saved in `xl/workbook.xml` (`x15ac:absPath`) is removed. These are edits to the XML as text, like everything else in the engine.
- **Refusing.** A file is refused, with a message that names the part, when it has tracked changes (`w:ins`, `w:del`, `w:delText`), `word/comments.xml`, footnote or endnote text, `xl/comments*.xml` or inline strings (`<is>`). The filling engine never reads those, so a past student's data could stay in them unseen. The fix is made in Word or Excel by the user, and the recipe's hash is then updated by the user's decision, never by an agent on its own.

| Operation | What it does |
|---|---|
| `set_text` | Sets Word text run number `index` to `text`. An empty `text` blanks a run, which is how a value that was split across several runs is cleared |
| `insert_cell_text` | Puts `text` into a Word table cell that has no text run yet |
| `delete_rows` | Deletes Word table rows by table and row number |
| `set_string` | Replaces Excel shared string number `index`, dropping its phonetic guide |
| `set_cell` | Makes an Excel cell that holds a plain number point at a new shared string holding `text`. A cell that holds a formula is refused |
| `set_drawing_text` | Sets drawing text number `index` |

The real recipes are written in Tasks 25 and 33.

Added in Milestone B: the operation `start_page`. The paragraph that holds Word text number `index` starts a new page, and the empty paragraphs right before it are removed.

**Files:**
- Create: `documents/filling/recipe.py`, `documents/management/commands/prepare_template.py`
- Test: `tests/test_recipe.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_recipe.py`:

```python
import json

import pytest
from django.core.management import CommandError, call_command

from documents.filling.inspect import sha256_of
from documents.filling.recipe import RecipeError, prepare

from .office import make_docx, make_xlsx, para, read_part, text_of
from .test_inspect import BLOCKED_EXCEL, BLOCKED_WORD, BODY


def word_recipe(src, operations):
    return {"source_sha256": sha256_of(src), "operations": operations}


def test_a_word_recipe_sets_text_fills_empty_cells_and_deletes_rows(tmp_path):
    src, dst = make_docx(tmp_path / "in.docx", BODY), tmp_path / "out.docx"
    part = "word/document.xml"
    recipe = word_recipe(src, [
        {"op": "delete_rows", "part": part, "table": 0, "rows": [2]},
        {"op": "set_text", "part": part, "index": 1, "text": "{{applicant_name}}"},
        {"op": "set_text", "part": part, "index": 4, "text": "{{education.place_name}}"},
        {"op": "set_text", "part": part, "index": 5, "text": ""},
        {"op": "insert_cell_text", "part": part, "table": 0, "row": 3, "cell": 0,
         "text": "{{employment.place_name}}"},
    ])

    prepare(src, recipe, dst)

    document = text_of(dst, part)
    assert '<w:t xml:space="preserve">{{applicant_name}}</w:t>' in document
    assert "{{education.place_name}}" in document
    assert "OLD" not in document and "3001" not in document
    assert document.count("<w:tr>") == 3
    assert '<w:p w:rsidR="001"><w:r><w:t xml:space="preserve">{{employment.place_name}}</w:t></w:r></w:p>' in document
    assert read_part(dst, "word/media/image1.bin") == read_part(src, "word/media/image1.bin")


def test_an_excel_recipe_sets_strings_number_cells_and_drawing_text(tmp_path):
    guide = '<si><t>旧</t><rPh sb="0" eb="1"><t>キュウ</t></rPh></si>'
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME", guide], {"A1": 0, "B1": "12000"}, drawing="OLD SEAL")
    dst = tmp_path / "out.xlsx"
    recipe = word_recipe(src, [
        {"op": "set_string", "index": 1, "text": "{{taxpayer_name}}"},
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "B1", "text": "{{years.1.income}}"},
        {"op": "set_drawing_text", "part": "xl/drawings/drawing1.xml", "index": 0, "text": "{{seal_text}}"},
    ])

    prepare(src, recipe, dst)

    strings = text_of(dst, "xl/sharedStrings.xml")
    assert 'count="3" uniqueCount="3"' in strings
    assert "<si><t>OLD NAME</t></si>" in strings
    assert '<si><t xml:space="preserve">{{taxpayer_name}}</t></si>' in strings and "キュウ" not in strings
    assert strings.endswith('<si><t xml:space="preserve">{{years.1.income}}</t></si></sst>')
    assert '<c r="B1" s="2" t="s"><v>2</v></c>' in text_of(dst, "xl/worksheets/sheet1.xml")
    assert "<a:t>{{seal_text}}</a:t>" in text_of(dst, "xl/drawings/drawing1.xml")


@pytest.mark.parametrize(
    "operations, expected",
    [
        ([{"op": "set_text", "part": "word/document.xml", "index": 99, "text": "x"}], "no text 99"),
        ([{"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [9]}], "no table 0 row 9"),
        ([{"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [1]},
          {"op": "set_text", "part": "word/document.xml", "index": 4, "text": "x"}], "same place"),
        ([{"op": "insert_cell_text", "part": "word/document.xml", "table": 0, "row": 1, "cell": 0,
           "text": "x"}], "one empty paragraph"),
        ([{"op": "paint", "part": "word/document.xml"}], "Unknown operation"),
    ],
)
def test_a_recipe_that_does_not_fit_is_refused(tmp_path, operations, expected):
    src = make_docx(tmp_path / "in.docx", BODY)

    with pytest.raises(RecipeError, match=expected):
        prepare(src, word_recipe(src, operations), tmp_path / "out.docx")
    assert not (tmp_path / "out.docx").exists()


def test_a_formula_cell_is_never_overwritten(tmp_path):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0, "B1": "12000", "C1": "=B1*2"})
    recipe = word_recipe(src, [
        {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "C1", "text": "{{years.1.income}}"},
    ])

    with pytest.raises(RecipeError, match="C1 holds a formula"):
        prepare(src, recipe, tmp_path / "out.xlsx")
    assert not (tmp_path / "out.xlsx").exists()


CORE = (
    '<cp:coreProperties><dc:title>OLD TITLE</dc:title><dc:creator>OLD AUTHOR</dc:creator>'
    '<cp:lastModifiedBy>OLD EDITOR</cp:lastModifiedBy>'
    '<dcterms:created xsi:type="dcterms:W3CDTF">2001-01-01T00:00:00Z</dcterms:created></cp:coreProperties>'
)
APP = "<Properties><Application>Office</Application><Manager>OLD MANAGER</Manager><Company>OLD COMPANY</Company></Properties>"
WORKBOOK = (
    '<workbook><fileVersion appName="xl"/>'
    '<mc:AlternateContent xmlns:mc="m"><mc:Choice Requires="x15">'
    '<x15ac:absPath url="C:\\Users\\OLD USER\\Desktop\\" xmlns:x15ac="x"/></mc:Choice></mc:AlternateContent>'
    '<sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>'
)


def test_properties_that_name_people_are_blanked_in_word(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY, extra={"docProps/core.xml": CORE, "docProps/app.xml": APP})

    prepare(src, word_recipe(src, []), tmp_path / "out.docx")

    core, app = text_of(tmp_path / "out.docx", "docProps/core.xml"), text_of(tmp_path / "out.docx", "docProps/app.xml")
    assert "<dc:title></dc:title><dc:creator></dc:creator><cp:lastModifiedBy></cp:lastModifiedBy>" in core
    assert '<dcterms:created xsi:type="dcterms:W3CDTF">2001-01-01T00:00:00Z</dcterms:created>' in core
    assert app == "<Properties><Application>Office</Application><Manager></Manager><Company></Company></Properties>"
    assert "OLD" not in core + app


def test_properties_and_the_saved_path_are_removed_in_excel(tmp_path):
    src = make_xlsx(
        tmp_path / "in.xlsx", ["Label"], {"A1": 0},
        extra={"docProps/core.xml": CORE, "xl/workbook.xml": WORKBOOK},
    )

    prepare(src, word_recipe(src, []), tmp_path / "out.xlsx")

    workbook = text_of(tmp_path / "out.xlsx", "xl/workbook.xml")
    assert workbook == '<workbook><fileVersion appName="xl"/><sheets><sheet name="Sheet1" sheetId="1"/></sheets></workbook>'
    assert "OLD" not in text_of(tmp_path / "out.xlsx", "docProps/core.xml")
    assert read_part(tmp_path / "out.xlsx", "xl/sharedStrings.xml") == read_part(src, "xl/sharedStrings.xml")


@pytest.mark.parametrize("name, content, expected", BLOCKED_WORD)
def test_a_word_file_with_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    src = make_docx(tmp_path / "in.docx", BODY, extra={name: content})

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, []), tmp_path / "out.docx")

    assert name in str(refusal.value) and expected in str(refusal.value)
    assert not (tmp_path / "out.docx").exists()


@pytest.mark.parametrize("name, content, expected", BLOCKED_EXCEL)
def test_an_excel_file_with_content_the_engine_never_reads_is_refused(tmp_path, name, content, expected):
    src = make_xlsx(tmp_path / "in.xlsx", ["OLD NAME"], {"A1": 0}, extra={name: content})

    with pytest.raises(RecipeError) as refusal:
        prepare(src, word_recipe(src, []), tmp_path / "out.xlsx")

    assert name in str(refusal.value) and expected in str(refusal.value)
    assert not (tmp_path / "out.xlsx").exists()


def test_a_recipe_refuses_a_different_file(tmp_path):
    src = make_docx(tmp_path / "in.docx", BODY)
    other = make_docx(tmp_path / "other.docx", para("something else"))

    with pytest.raises(RecipeError, match="different file"):
        prepare(other, word_recipe(src, []), tmp_path / "out.docx")


def test_the_command_writes_the_template_and_lists_its_placeholders(tmp_path, capsys):
    src = make_docx(tmp_path / "in.docx", BODY)
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps(word_recipe(src, [
        {"op": "set_text", "part": "word/document.xml", "index": 1, "text": "{{applicant_name}}"},
    ])), encoding="utf-8")

    call_command("prepare_template", str(src), str(recipe), str(tmp_path / "out.docx"))

    assert "  applicant_name" in capsys.readouterr().out
    assert "{{applicant_name}}" in text_of(tmp_path / "out.docx", "word/document.xml")

    recipe.write_text(json.dumps({"source_sha256": "0", "operations": []}), encoding="utf-8")
    with pytest.raises(CommandError, match="different file"):
        call_command("prepare_template", str(src), str(recipe), str(tmp_path / "out2.docx"))
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_recipe.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.filling.recipe`.

- [ ] **Step 3: Write the implementation**

Create `documents/filling/recipe.py`:

```python
"""Turn a real template into one with placeholders, by a recipe.

A recipe is a JSON file of positions and placeholders, so it holds no
personal data and is committed. Every position refers to the source file
as inspect_template prints it, whatever order the operations are in:

    {"source_sha256": "...",
     "operations": [
       {"op": "set_text", "part": "word/document.xml", "index": 14, "text": "{{applicant_name}}"},
       {"op": "insert_cell_text", "part": "word/document.xml", "table": 2, "row": 1, "cell": 0,
        "text": "{{employment.place_name}}"},
       {"op": "delete_rows", "part": "word/document.xml", "table": 3, "rows": [3, 4, 5]},
       {"op": "set_string", "index": 18, "text": "{{years.1.label}}"},
       {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "D22",
        "text": "{{years.1.income}}"},
       {"op": "set_drawing_text", "part": "xl/drawings/drawing1.xml", "index": 0,
        "text": "{{seal_text}}"}
     ]}

Two things happen whatever the recipe says. The author, last editor, title,
company and manager are blanked in the document properties, and the folder
path Excel saved in the workbook is removed. And a file with content the
filling engine never reads (tracked changes, comments, notes, inline
strings) is refused, because a past student's data could stay in it unseen.
"""

import re
from xml.sax.saxutils import escape

from .inspect import FORMULA, WORD_CELL, blockers, sha256_of, word_rows
from .package import read_package, write_package
from .placeholders import DRAWING_TEXT, SHARED_STRING, WORD_TEXT
from .scan import SHARED_STRINGS_PART

_EMPTY_PARAGRAPH = re.compile(r"<w:p( [^>]*)?/>")
_COUNT = re.compile(r' count="(\d+)"')
_UNIQUE = re.compile(r' uniqueCount="(\d+)"')
# Document properties that name a person or an organisation.
_PROPERTIES = {
    "docProps/core.xml": ("dc:creator", "cp:lastModifiedBy", "dc:title"),
    "docProps/app.xml": ("Company", "Manager"),
}
# The folder the workbook was last saved in, which often holds a name.
_SAVED_PATH_BLOCK = re.compile(
    r"<mc:AlternateContent\b[^>]*>\s*<mc:Choice\b[^>]*>\s*<x15ac:absPath\b[^>]*/>\s*"
    r"</mc:Choice>\s*</mc:AlternateContent>"
)
_SAVED_PATH = re.compile(r"<x15ac:absPath\b[^>]*/>")


class RecipeError(Exception):
    pass


def _scrub(parts):
    """Blank the properties that name people and remove the saved path."""
    for name, tags in _PROPERTIES.items():
        if name not in parts:
            continue
        xml = parts[name].decode("utf-8")
        for tag in tags:
            xml = re.sub(rf"(<{tag}(?: [^>]*)?>)[^<]*(</{tag}>)", r"\1\2", xml)
        parts[name] = xml.encode("utf-8")
    if "xl/workbook.xml" in parts:
        xml = parts["xl/workbook.xml"].decode("utf-8")
        xml = _SAVED_PATH.sub("", _SAVED_PATH_BLOCK.sub("", xml))
        parts["xl/workbook.xml"] = xml.encode("utf-8")


def _apply(xml, edits):
    """Apply (start, end, replacement) edits, all measured on the original text."""
    edits = sorted(edits, key=lambda edit: edit[0])
    for (_, end, _), (start, _, _) in zip(edits, edits[1:]):
        if start < end:
            raise RecipeError("Two operations change the same place.")
    for start, end, replacement in reversed(edits):
        xml = xml[:start] + replacement + xml[end:]
    return xml


def _nth(pattern, xml, index, what):
    matches = list(pattern.finditer(xml))
    if not 0 <= index < len(matches):
        raise RecipeError(f"There is no {what} {index}.")
    return matches[index]


def _text_edit(pattern, tag, xml, operation):
    node = _nth(pattern, xml, operation["index"], "text")
    new = f'<{tag} xml:space="preserve">' if tag == "w:t" else node.group(1)
    return (node.start(), node.end(), new + escape(operation["text"]) + node.group(3))


def _word_edits(xml, operations):
    rows = {(table, row): (start, end) for table, row, start, end in word_rows(xml)}
    edits = []
    for operation in operations:
        if operation["op"] == "set_text":
            edits.append(_text_edit(WORD_TEXT, "w:t", xml, operation))
            continue
        if operation["op"] == "delete_rows":
            for row in operation["rows"]:
                if (operation["table"], row) not in rows:
                    raise RecipeError(f"There is no table {operation['table']} row {row}.")
                start, end = rows[(operation["table"], row)]
                edits.append((start, end, ""))
            continue
        # insert_cell_text: put a run into a cell that has no text yet
        start, end = rows.get((operation["table"], operation["row"]), (None, None))
        if start is None:
            raise RecipeError(f"There is no table {operation['table']} row {operation['row']}.")
        cell = _nth(WORD_CELL, xml[start:end], operation["cell"], "cell")
        paragraph = _EMPTY_PARAGRAPH.search(cell.group(0))
        if WORD_TEXT.search(cell.group(0)) or paragraph is None:
            raise RecipeError("insert_cell_text needs a cell with one empty paragraph.")
        run = f'<w:r><w:t xml:space="preserve">{escape(operation["text"])}</w:t></w:r>'
        at = start + cell.start()
        edits.append(
            (at + paragraph.start(), at + paragraph.end(), f"<w:p{paragraph.group(1) or ''}>{run}</w:p>")
        )
    return edits


def _prepare_excel(parts, operations):
    strings = parts[SHARED_STRINGS_PART].decode("utf-8")
    count = len(SHARED_STRING.findall(strings))
    edits, added, sheets = [], [], {}
    for operation in operations:
        item = f'<si><t xml:space="preserve">{escape(operation["text"])}</t></si>'
        if operation["op"] == "set_string":
            old = _nth(SHARED_STRING, strings, operation["index"], "string")
            edits.append((old.start(), old.end(), item))
        elif operation["op"] == "set_cell":
            sheet = sheets.setdefault(operation["sheet"], parts[operation["sheet"]].decode("utf-8"))
            cell = re.compile(rf'<c r="{operation["cell"]}"([^>/]*)>(.*?)</c>', re.S)
            found = cell.search(sheet)
            if not found:
                raise RecipeError(f"Cell {operation['cell']} has no value to replace.")
            if FORMULA.search(found.group(2)):
                raise RecipeError(f"Cell {operation['cell']} holds a formula and is left alone.")
            attributes = re.sub(r'\s*\bt="[^"]*"', "", found.group(1))
            position = count + len(added)
            added.append(item)
            sheets[operation["sheet"]] = cell.sub(
                f'<c r="{operation["cell"]}"{attributes} t="s"><v>{position}</v></c>', sheet, count=1
            )
    strings = _apply(strings, edits)
    if added:
        strings = strings.replace("</sst>", "".join(added) + "</sst>")
        strings = _COUNT.sub(lambda m: f' count="{int(m.group(1)) + len(added)}"', strings, count=1)
        strings = _UNIQUE.sub(
            lambda m: f' uniqueCount="{int(m.group(1)) + len(added)}"', strings, count=1
        )
    parts[SHARED_STRINGS_PART] = strings.encode("utf-8")
    for name, sheet in sheets.items():
        parts[name] = sheet.encode("utf-8")


_WORD_OPS = ("set_text", "insert_cell_text", "delete_rows")
_EXCEL_OPS = ("set_string", "set_cell")


def prepare(source, recipe, destination):
    """Apply `recipe` (a dict) to the file at `source` and write `destination`."""
    if sha256_of(source) != recipe.get("source_sha256"):
        raise RecipeError("This recipe was written for a different file.")
    entries, parts = read_package(source)
    problems = blockers(parts)
    if problems:
        raise RecipeError("This file cannot be used as a template. " + " ".join(problems))
    _scrub(parts)
    operations = recipe["operations"]
    known = _WORD_OPS + _EXCEL_OPS + ("set_drawing_text",)
    for operation in operations:
        if operation.get("op") not in known:
            raise RecipeError(f"Unknown operation: {operation.get('op')}")

    by_part = {}
    for operation in operations:
        if operation["op"] in _WORD_OPS or operation["op"] == "set_drawing_text":
            if operation["part"] not in parts:
                raise RecipeError(f"The file has no part {operation['part']}.")
            by_part.setdefault(operation["part"], []).append(operation)
    for name, part_operations in by_part.items():
        xml = parts[name].decode("utf-8")
        if part_operations[0]["op"] == "set_drawing_text":
            edits = [_text_edit(DRAWING_TEXT, "a:t", xml, op) for op in part_operations]
        else:
            edits = _word_edits(xml, part_operations)
        parts[name] = _apply(xml, edits).encode("utf-8")
    if any(operation["op"] in _EXCEL_OPS for operation in operations):
        _prepare_excel(parts, [op for op in operations if op["op"] in _EXCEL_OPS])
    write_package(destination, entries, parts)
```

Create `documents/management/commands/prepare_template.py`:

```python
import json

from django.core.management.base import BaseCommand, CommandError

from documents.filling.package import kind_of, read_package
from documents.filling.recipe import RecipeError, prepare
from documents.filling.scan import scan


class Command(BaseCommand):
    help = "Apply a recipe to a real template and write a template with placeholders."

    def add_arguments(self, parser):
        parser.add_argument("source")
        parser.add_argument("recipe")
        parser.add_argument("output")

    def handle(self, *args, source, recipe, output, **options):
        with open(recipe, encoding="utf-8-sig") as handle:
            recipe = json.load(handle)
        try:
            prepare(source, recipe, output)
        except RecipeError as error:
            raise CommandError(str(error)) from None
        _, parts = read_package(output)
        scanned = scan(kind_of(output), parts)
        for problem in scanned.broken:
            self.stderr.write(problem)
        keys = sorted({found.placeholder.key for found in scanned.found})
        self.stdout.write(f"Wrote the template with {len(keys)} different placeholders:")
        for key in keys:
            self.stdout.write(f"  {key}")
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_recipe.py -q
```

Expected: `20 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/filling/recipe.py documents/management/commands/prepare_template.py tests/test_recipe.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: prepare_template cleans a real template and applies a recipe" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 14: Milestone A check and pull request

- [ ] **Step 1: Run every automated check**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `266 passed`, exit code 0.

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

Expected: nothing, or only `?? .claude/`.

- [ ] **Step 3: Look at the admin by hand**

Sign in as in Plan 1 Task 14 Step 3 (Google credentials, or a local-only password for an invited administrator). Open `/admin/`. There are three new sections: Document types, Variants and Templates, all empty. Add a document type with made-up values, then try to add a variant whose field list is `[{"name": "Bad Name"}]`: the form must refuse it with a message about lower-case names. Delete the made-up document type afterwards.

- [ ] **Step 4: Report, then push and open the pull request when the user says so**

Tell the user, with the command output as evidence: the test count and exit code, the result of the two `manage.py` checks, and that the work is on `feat/document-engine`, not pushed. Then wait.

Only after the user says to push:

```powershell
git fetch origin
git push -u origin feat/document-engine
gh pr create --base dev --head feat/document-engine --title "Document engine: field lists, template filling and preparation" --body "Milestone A of Plan 2 (docs/superpowers/plans/2026-12-18-plan-2-document-engine.md). Adds the documents app: named record paths, field list and value validation, placeholder formatters, the Word and Excel filling engine, template validation, the catalogue models with their admin, and the inspect_template and prepare_template commands. No screen for staff changes yet.`n`n🤖 Generated with [Claude Code](https://claude.com/claude-code)"
```

Do not merge it. Check the CI result with `gh pr checks` and report it. If `origin/dev` has moved since the branch was cut, tell the user rather than rebasing a pushed branch on your own.

**Milestone B starts only after this pull request has been merged into `dev`.** If it has not been merged, stop and ask the user.

---

## Milestone B: the personal record end to end

Branch `feat/personal-record`, one pull request into `dev`. The personal record (履歴書) is a school form: every value comes from the case record, so there is no upload and nothing to type. At the end of this milestone staff can start it for an application, a translator can approve it, staff can generate and download the Word file and the PDF, and a change on the case record sends it back for approval.

Start the branch only after Milestone A's pull request has been merged into `dev`:

```powershell
git config user.email
git fetch origin
git switch -c feat/personal-record origin/dev
```

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: the same count as at the end of Milestone A, exit code 0. If `documents/` is missing, Milestone A has not been merged: stop and ask the user.

---

### Task 15: Catalogue seed: the personal record

A data migration creates the document type "Personal record (履歴書)" and its variant for Edo Cultural Center. The field list lives in `documents/catalogue.py`, worked out from the structure of the real template: five facts about the applicant printed above the tables, then five tables.

| Part of the form | Real template | Field list |
|---|---|---|
| Name, date of birth, sex, marital status, address | Body paragraphs. The date is three runs (year, month, day). Sex and marital status are fixed wording | `applicant_name`, `applicant_birth_date`, `applicant_sex`, `applicant_marital`, `applicant_address` |
| 6 Educational background | Table 0: a header row and one row per school | Group `education`, at least 1 row |
| 7 Japanese language study | Table 1: a header row and one row | Group `japanese_study`, at least 1 row |
| 8 Occupational history | Table 2: a header row and one blank row | Group `employment`, at least 1 row |
| 9 Family | Table 3: three table rows per person, no header | Group `family`, at least 1 row |
| 10 Past entry into Japan | Table 4: a header row and two blank rows | Group `japan_entries`, at least 2 rows |

Nationality and the spouse's name are fixed text on the template in this plan: the case record has no column for either.

**Files:**
- Create: `documents/catalogue.py`, `documents/migrations/0002_seed_personal_record.py`
- Test: `tests/test_catalogue.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_catalogue.py`:

```python
import pytest

from documents.catalogue import PERSONAL_RECORD
from documents.fieldlist import validate_field_list
from documents.models import Variant

pytestmark = pytest.mark.django_db


def test_the_personal_record_field_list_is_valid():
    assert validate_field_list(PERSONAL_RECORD["field_list"], PERSONAL_RECORD["core_fields"]) == []


def test_the_seed_creates_the_personal_record_for_edo():
    variant = Variant.objects.get(document_type__code="personal-record")

    assert variant.name == "Edo Cultural Center"
    assert variant.school.name == "Edo Cultural Center"
    assert variant.document_type.kind == "school_form"
    assert variant.document_type.core_fields == ["applicant_name", "applicant_birth_date"]
    variant.full_clean()
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.catalogue`.

- [ ] **Step 3: Write the field list and the migration**

Create `documents/catalogue.py`:

```python
"""The document types this plan ships with, and their field lists.

The seed migrations create these rows. After that the rows in the database
are the truth: an administrator can edit a field list in the admin."""


def _record(name, label, type_, path, required=False):
    return {
        "name": name,
        "label": label,
        "type": type_,
        "required": required,
        "source": {"kind": "record", "path": path},
    }


def _inner(name, label, type_="text", required=False):
    return {"name": name, "label": label, "type": type_, "required": required}


def _history(name, label, low):
    return {
        "name": name,
        "label": label,
        "repeat": True,
        "min": low,
        "max": 30,
        "source": {"kind": "record", "path": name},
        "fields": [
            _inner("place_name", "Name", required=name == "education"),
            _inner("address", "Address"),
            _inner("start_date", "From", "date"),
            _inner("end_date", "To", "date"),
            _inner("end_text", "To, as printed"),
            _inner("note", "Note"),
        ],
    }


PERSONAL_RECORD = {
    "code": "personal-record",
    "name": "Personal record (履歴書)",
    "kind": "school_form",
    "core_fields": ["applicant_name", "applicant_birth_date"],
    "variant": "Edo Cultural Center",
    "school": "Edo Cultural Center",
    "field_list": [
        _record("applicant_name", "Name", "text", "applicant.name_en", required=True),
        _record(
            "applicant_birth_date", "Date of birth", "date", "applicant.birth_date", required=True
        ),
        _record("applicant_sex", "Sex", "text", "applicant.sex_label", required=True),
        _record(
            "applicant_marital", "Marital status", "text", "applicant.marital_label", required=True
        ),
        _record("applicant_address", "Address", "text", "applicant.address", required=True),
        _history("education", "Educational background", 1),
        _history("japanese_study", "Japanese language study", 1),
        _history("employment", "Occupational history", 1),
        {
            "name": "family",
            "label": "Family",
            "repeat": True,
            "min": 1,
            "max": 30,
            "source": {"kind": "record", "path": "family"},
            "fields": [
                _inner("name_en", "Name", required=True),
                _inner("relationship", "Relationship", required=True),
                _inner("birth_date", "Date of birth", "date"),
                _inner("address", "Address"),
                _inner("occupation", "Occupation"),
                _inner("marital_label", "Marital status"),
            ],
        },
        _history("japan_entries", "Past entry into Japan", 2),
    ],
}
```

Create `documents/migrations/0002_seed_personal_record.py`:

```python
from django.db import migrations

from documents.catalogue import PERSONAL_RECORD


def add(apps, schema_editor):
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant = apps.get_model("documents", "Variant")
    School = apps.get_model("cases", "School")
    document_type, _ = DocumentType.objects.get_or_create(
        code=PERSONAL_RECORD["code"],
        defaults={
            "name": PERSONAL_RECORD["name"],
            "kind": PERSONAL_RECORD["kind"],
            "core_fields": PERSONAL_RECORD["core_fields"],
        },
    )
    school, _ = School.objects.get_or_create(name=PERSONAL_RECORD["school"])
    Variant.objects.get_or_create(
        document_type=document_type,
        name=PERSONAL_RECORD["variant"],
        defaults={"school": school, "field_list": PERSONAL_RECORD["field_list"]},
    )


def remove(apps, schema_editor):
    # A variant that already has a template stays, and so does its type.
    Variant = apps.get_model("documents", "Variant")
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant.objects.filter(
        document_type__code=PERSONAL_RECORD["code"], templates__isnull=True
    ).delete()
    DocumentType.objects.filter(code=PERSONAL_RECORD["code"], variants__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0001_initial"),
        ("cases", "0002_seed_school"),
    ]
    operations = [migrations.RunPython(add, remove)]
```

The migration imports the field list from `documents/catalogue.py`. That is deliberate: a fresh database gets the current field list. An existing database keeps its row, which an administrator edits in the admin.

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue.py -q
```

Expected: `2 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/catalogue.py documents/migrations/0002_seed_personal_record.py tests/test_catalogue.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: seed the personal record for Edo Cultural Center" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 16: Document and generated file models, audit link, printed name

`Document` is one student's instance of a document type; `GeneratedFile` is one output (spec section 6, "The work"). Two rules are held by database constraints: one translation per student and type, and one school form per application and type. Both are conditional unique constraints, which SQLite and PostgreSQL both support.

The audit log gets a nullable link to the document. `User` gets `printed_name`, the translator's name as printed on translations, and `printed_name_kana`, because the tax certificate prints the name a second time in katakana.

`tests/factories.py` is created here: a complete made-up case, used by every later test.

**Files:**
- Create: `tests/factories.py`, `documents/migrations/0003_document.py` (generated), `accounts/migrations/0002_printed_name.py` (generated), `audit/migrations/0003_auditlog_document.py` (generated)
- Modify: `documents/models.py`, `audit/models.py`, `accounts/models.py`, `accounts/admin.py`
- Test: `tests/test_document_models.py`

- [ ] **Step 1: Write the test helper**

Create `tests/factories.py`:

```python
"""Made-up cases, documents and templates for tests."""

import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import User
from cases.models import Application, HistoryEntry, Person, School, Student
from documents.models import Document, Template, Variant

from .office import make_docx, para, row, table

PERSONAL_RECORD_BODY = (
    para("Name: {{applicant_name}}")
    + para("{{applicant_birth_date|year}}", "(Y)", "{{applicant_birth_date|month2}}", "(M)",
           "{{applicant_birth_date|day2}}", "(D)")
    + para("{{applicant_sex}} / {{applicant_marital}} / {{applicant_address}}")
    + table(
        row("School", "From", "To"),
        row("{{education.place_name}}",
            "{{education.start_date|year}} / Y {{education.start_date|month2}}/M",
            "{{education.end_text}}"),
    )
    + table(
        row("Name", "{{family.name_en}}", "{{family.relationship}}"),
        row("Born", "{{family.birth_date|year}}/Y {{family.birth_date|month2}}/M {{family.birth_date|day2}}/D"),
        row("Occupation", "{{family.occupation}}", "{{family.marital_label}}"),
    )
)


def staff():
    return User.objects.create(email="staff@school.test")


def translator():
    return User.objects.create(
        email="translator@school.test", role="translator",
        printed_name="TEST TRANSLATOR", printed_name_kana="テスト",
    )


def make_case():
    """A complete made-up case: the student, a sponsoring father, a mother,
    two schools attended and an application to Edo Cultural Center."""
    student = Student.objects.create(
        intake="2027-04", passport_number="MT000001",
        passport_expiry_date=timezone.localdate() + datetime.timedelta(days=3650),
    )
    Person.objects.create(
        student=student, role="self", name_en="Test Person One", gender="male",
        birth_date=datetime.date(2003, 5, 17), marital_status="single",
        address="1 Test Street, Test Township",
    )
    Person.objects.create(
        student=student, role="father", name_en="Test Person Two", gender="male", sort_order=1,
        is_sponsor=True, birth_date=datetime.date(1969, 2, 11), marital_status="married",
        occupation="Office worker", national_id="12/TESTAB(N)123456",
    )
    Person.objects.create(
        student=student, role="mother", name_en="Test Person Three", gender="female", sort_order=2,
        birth_date=datetime.date(1974, 8, 23), marital_status="married", occupation="Teacher",
    )
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test High School",
        start_date=datetime.date(2015, 6, 1), end_date=datetime.date(2019, 3, 1),
    )
    HistoryEntry.objects.create(
        student=student, kind="education", place_name="Test University",
        start_date=datetime.date(2019, 6, 1), end_date=datetime.date(2022, 3, 1),
    )
    Application.objects.create(student=student, school=School.objects.get(name="Edo Cultural Center"))
    return student


def personal_record_variant():
    return Variant.objects.get(document_type__code="personal-record")


def personal_record(student):
    """The student's personal record for their first application."""
    variant = personal_record_variant()
    return Document.objects.create(
        student=student, document_type=variant.document_type, variant=variant,
        application=student.applications.first(),
    )


def add_template(variant, tmp_path, body, name="template.docx"):
    path = make_docx(tmp_path / name, body)
    return Template.objects.create(variant=variant, file=SimpleUploadedFile(name, path.read_bytes()))
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_document_models.py`:

```python
import pytest
from django.db import IntegrityError, transaction

from audit.models import AuditLog
from audit.services import record
from cases.models import Application, School
from documents.models import Document, DocumentType, GeneratedFile, Variant

from .factories import add_template, make_case, personal_record, personal_record_variant, translator
from .office import FIELDS, para

pytestmark = pytest.mark.django_db


def test_a_school_form_starts_as_entered_and_is_one_per_application():
    student = make_case()
    document = personal_record(student)

    assert document.status == "entered"
    with pytest.raises(IntegrityError), transaction.atomic():
        personal_record(student)

    other = Application.objects.create(student=student, school=School.objects.create(name="Second School"))
    variant = personal_record_variant()
    Document.objects.create(
        student=student, document_type=variant.document_type, variant=variant, application=other
    )
    assert student.documents.count() == 2


def test_a_translation_is_one_per_student_and_type():
    student = make_case()
    tax = DocumentType.objects.create(code="test-translation", name="Test translation", kind="translation")
    variant = Variant.objects.create(document_type=tax, name="standard", field_list=FIELDS)
    Document.objects.create(student=student, document_type=tax, variant=variant, status="uploaded")

    with pytest.raises(IntegrityError), transaction.atomic():
        Document.objects.create(student=student, document_type=tax, variant=variant)


def test_generated_is_worked_out_not_stored(tmp_path):
    student = make_case()
    document = personal_record(student)
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    assert document.state == "entered"

    document.status = "approved"
    document.approved_by = translator()
    document.save()
    assert document.state == "approved"

    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    assert document.state == "generated"
    assert document.current_file() == generated

    generated.out_of_date = True
    generated.save()
    assert document.state == "approved"
    assert document.current_file() is None


def test_a_subject_person_can_be_deleted_without_losing_the_document():
    student = make_case()
    document = personal_record(student)
    mother = student.people.get(role="mother")
    document.subject_person = mother
    document.save()

    mother.delete()

    document.refresh_from_db()
    assert document.subject_person is None


def test_the_audit_log_can_point_at_a_document():
    student = make_case()
    document = personal_record(student)
    user = translator()

    entry = record(user, AuditLog.Action.APPROVE, target="document", student=student, document=document)

    assert entry.document == document
    document.delete()
    entry.refresh_from_db()
    assert entry.document is None


def test_a_translator_has_a_printed_name():
    assert translator().printed_name == "TEST TRANSLATOR"
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_document_models.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `Document` from `documents.models`.

- [ ] **Step 4: Write the models**

In `documents/models.py`, replace:

```python
from django.db.models import Max
```

with:

```python
from django.db.models import Max, Q
```

Add to the end of `documents/models.py`:

```python
def scan_path(instance, filename):
    return f"scans/{instance.student_id}/{filename}"


class Document(models.Model):
    """One student's instance of a document type.

    A translation belongs to the student and is reused for every school. A
    school form belongs to one application. "Missing" and "generated" are
    worked out, never stored."""

    class Status(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        ENTERED = "entered", "Entered"
        APPROVED = "approved", "Approved"

    student = models.ForeignKey("cases.Student", on_delete=models.CASCADE, related_name="documents")
    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="documents")
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="documents")
    application = models.ForeignKey(
        "cases.Application", null=True, blank=True, on_delete=models.CASCADE, related_name="documents"
    )
    subject_person = models.ForeignKey(
        "cases.Person", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    subject_business = models.ForeignKey(
        "cases.Business", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    scan = models.FileField(upload_to=scan_path, blank=True, max_length=300)
    values = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ENTERED)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["document_type__name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "document_type"],
                condition=Q(application__isnull=True),
                name="one_translation_per_student",
            ),
            models.UniqueConstraint(
                fields=["application", "document_type"],
                condition=Q(application__isnull=False),
                name="one_school_form_per_application",
            ),
        ]

    def current_file(self):
        """The newest generated file that still matches the values, or None."""
        return next((f for f in self.generated_files.all() if not f.out_of_date), None)

    @property
    def state(self):
        """What staff see: the stored status, or "generated" once an
        approved document has a file that is not out of date."""
        if self.status == self.Status.APPROVED and self.current_file() is not None:
            return "generated"
        return self.status

    def __str__(self):
        return f"{self.document_type.name} #{self.pk}"


def generated_path(instance, filename):
    return f"generated/{instance.document.student_id}/{instance.document_id}/{filename}"


class GeneratedFile(models.Model):
    """One output: the filled Office file and, when it could be made, its PDF."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="generated_files")
    template = models.ForeignKey(Template, on_delete=models.PROTECT, related_name="+")
    office_file = models.FileField(upload_to=generated_path, max_length=300)
    pdf_file = models.FileField(upload_to=generated_path, blank=True, max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    out_of_date = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.document} file {self.pk}"
```

In `audit/models.py`, add the link above `target`. Replace:

```python
    target = models.CharField(max_length=50, blank=True)
```

with:

```python
    document = models.ForeignKey(
        "documents.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    target = models.CharField(max_length=50, blank=True)
```

`audit/services.py` needs no change: `record(..., document=document)` already passes extra links through. The existing `APPROVE` action is used for approvals.

In `accounts/models.py`, add two fields after `is_administrator`. Replace:

```python
        help_text="Can manage users, schools, checklists and templates in the admin.",
    )
```

with:

```python
        help_text="Can manage users, schools, checklists and templates in the admin.",
    )
    printed_name = models.CharField(
        max_length=200,
        blank=True,
        help_text="A translator's name as printed on translations. Needed before they can approve.",
    )
    printed_name_kana = models.CharField(
        "Printed name (katakana)",
        max_length=200,
        blank=True,
        help_text="The same name in katakana, for translations that print both.",
    )
```

In `accounts/admin.py` the line `fields = ("email", "role", "is_administrator", "is_active")` appears twice, once in `UserAdminForm.Meta` and once in `UserAdmin`. Replace both with:

```python
fields = ("email", "role", "printed_name", "printed_name_kana", "is_administrator", "is_active")
```

- [ ] **Step 5: Create the migrations and run the tests**

```powershell
.venv\Scripts\python manage.py makemigrations accounts --name printed_name
```

```powershell
.venv\Scripts\python manage.py makemigrations documents --name document
```

```powershell
.venv\Scripts\python manage.py makemigrations audit --name auditlog_document
```

Run them in this order, one app at a time, so each file gets the name the later tasks refer to: `accounts\migrations\0002_printed_name.py`, `documents\migrations\0003_document.py` and `audit\migrations\0003_auditlog_document.py`.

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest tests/test_document_models.py -q
```

Expected: `6 passed`, exit code 0.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `274 passed`, exit code 0. Nothing from Plan 1 or Milestone A is broken.

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Expected: `No changes detected`.

- [ ] **Step 6: Commit**

```powershell
git add documents/models.py documents/migrations audit accounts tests/factories.py tests/test_document_models.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: documents, generated files, audit link and the translator's printed name" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 17: Building a document's values

`context.build(document)` returns everything a document prints, as Python values: record fields read through their paths, typed fields from `Document.values`, and two values the portal supplies itself, the approving translator's printed name in both forms. The review screen, the checks and the generator all use it, so they can never disagree about what a document says.

**Files:**
- Create: `documents/context.py`
- Test: `tests/test_context.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_context.py`:

```python
import datetime
from decimal import Decimal

import pytest

from documents import context
from documents.models import Document, DocumentType, Variant

from .factories import make_case, personal_record, translator
from .office import FIELDS

pytestmark = pytest.mark.django_db


def test_record_fields_are_read_from_the_case():
    document = personal_record(make_case())

    scalars, groups = context.build(document)

    assert scalars["applicant_name"] == "TEST PERSON ONE"
    assert scalars["applicant_birth_date"] == datetime.date(2003, 5, 17)
    assert scalars["applicant_sex"] == "男 (Male)"
    assert [p["name_en"] for p in groups["family"]] == ["TEST PERSON TWO", "TEST PERSON THREE"]
    assert set(groups["family"][0]) == {
        "name_en", "relationship", "birth_date", "address", "occupation", "marital_label",
    }
    assert [e["place_name"] for e in groups["education"]] == ["Test High School", "Test University"]


def test_a_short_group_is_padded_with_empty_rows():
    document = personal_record(make_case())

    _, groups = context.build(document)

    assert len(groups["employment"]) == 1
    assert len(groups["japan_entries"]) == 2
    assert set(groups["employment"][0].values()) == {None}


def test_typed_values_come_from_the_document_as_python_values():
    student = make_case()
    kind = DocumentType.objects.create(code="test-translation", name="Test", kind="translation")
    variant = Variant.objects.create(document_type=kind, name="standard", field_list=FIELDS)
    document = Document.objects.create(
        student=student, document_type=kind, variant=variant,
        values={"issue_date": "2011-08-20",
                "years": [{"label": "2008-2009", "income": 12000, "rate": "5.50"}]},
    )

    scalars, groups = context.build(document)

    assert scalars["issue_date"] == datetime.date(2011, 8, 20)
    assert scalars["applicant_name"] == "TEST PERSON ONE"
    assert groups["years"][0] == {"label": "2008-2009", "income": 12000, "rate": Decimal("5.50")}
    assert groups["years"][1] == {"label": None, "income": None, "rate": None}


def test_the_translator_name_is_filled_once_approved():
    document = personal_record(make_case())
    assert context.build(document)[0]["translator_name"] == ""

    document.approved_by = translator()

    scalars, _ = context.build(document)
    assert (scalars["translator_name"], scalars["translator_name_kana"]) == ("TEST TRANSLATOR", "テスト")
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_context.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `context` from `documents`.

- [ ] **Step 3: Write the implementation**

Create `documents/context.py`:

```python
"""The values a document prints: read from the record, or typed and stored."""

from . import paths
from .fieldlist import is_group, is_typed, to_native


def build(document):
    """Return (scalars, groups) for a document, as Python values.

    A group with fewer rows than its `min` is padded with empty rows, so a
    form keeps its blank lines and a required value in them is noticed."""
    stored = document.values or {}
    scalars, groups = {}, {}
    for field in document.variant.field_list:
        name = field["name"]
        if not is_group(field):
            if is_typed(field):
                scalars[name] = to_native(field["type"], stored.get(name))
            else:
                scalars[name] = paths.read_scalar(field["source"]["path"], document)
            continue
        inner = field["fields"]
        if is_typed(field):
            rows = [
                {f["name"]: to_native(f["type"], row.get(f["name"])) for f in inner}
                for row in stored.get(name, [])
            ]
        else:
            rows = [
                {f["name"]: row[f["name"]] for f in inner}
                for row in paths.read_list(field["source"]["path"], document)
            ]
        while len(rows) < field["min"]:
            rows.append({f["name"]: None for f in inner})
        groups[name] = rows
    translator = document.approved_by
    scalars["translator_name"] = translator.printed_name if translator else ""
    scalars["translator_name_kana"] = translator.printed_name_kana if translator else ""
    return scalars, groups
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_context.py -q
```

Expected: `4 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/context.py tests/test_context.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: build the values a document prints" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 18: Workflow: approve, send back, reopen

The rules of spec section 8 that concern approval. Only a translator approves, and only an entered document. A translator without a printed name cannot approve, because that name goes on the file. A translator sends an approved document back to entered. `reopen` is the shared step behind "sent back", "values edited" (Task 30) and "the record changed" (Task 19): the approval is withdrawn and the generated files are flagged out of date.

**Files:**
- Create: `documents/workflow.py`
- Test: `tests/test_workflow.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_workflow.py`:

```python
import pytest

from documents import workflow
from documents.models import GeneratedFile

from .factories import add_template, make_case, personal_record, staff, translator
from .office import para

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return personal_record(make_case())


def test_a_translator_approves_an_entered_document(document):
    user = translator()

    workflow.approve(document, user)

    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("approved", user)
    assert document.approved_at is not None


def test_staff_cannot_approve(document):
    with pytest.raises(workflow.WorkflowError, match="Only a translator"):
        workflow.approve(document, staff())
    assert document.status == "entered"


def test_a_translator_without_a_printed_name_cannot_approve(document):
    user = translator()
    user.printed_name = "  "
    user.save()

    with pytest.raises(workflow.WorkflowError, match="printed name"):
        workflow.approve(document, user)


def test_only_an_entered_document_can_be_approved(document):
    user = translator()
    workflow.approve(document, user)

    with pytest.raises(workflow.WorkflowError, match="Only an entered document"):
        workflow.approve(document, user)


def test_sending_back_returns_to_entered_and_flags_the_files(document, tmp_path):
    user = translator()
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, user)
    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")

    workflow.send_back(document, user)

    document.refresh_from_db()
    generated.refresh_from_db()
    assert (document.status, document.approved_by, document.approved_at) == ("entered", None, None)
    assert generated.out_of_date is True


def test_staff_cannot_send_back_and_only_approved_documents_go_back(document):
    with pytest.raises(workflow.WorkflowError, match="Only an approved document"):
        workflow.send_back(document, translator())
    with pytest.raises(workflow.WorkflowError, match="Only a translator"):
        workflow.send_back(document, staff())
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_workflow.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `workflow` from `documents`.

- [ ] **Step 3: Write the implementation**

Create `documents/workflow.py`:

```python
"""The rules for moving a document between uploaded, entered and approved."""

from django.utils import timezone

from .models import Document


class WorkflowError(Exception):
    pass


def reopen(document):
    """Values or record facts changed: the approval no longer stands and
    any generated file no longer matches."""
    document.generated_files.filter(out_of_date=False).update(out_of_date=True)
    if document.status == Document.Status.APPROVED:
        document.status = Document.Status.ENTERED
        document.approved_by = None
        document.approved_at = None
        document.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])


def approve(document, user):
    if not user.is_translator:
        raise WorkflowError("Only a translator can approve a document.")
    if not user.printed_name.strip():
        raise WorkflowError(
            "Your printed name is not set. An administrator adds it in the admin before you approve."
        )
    if document.status != Document.Status.ENTERED:
        raise WorkflowError("Only an entered document can be approved.")
    document.status = Document.Status.APPROVED
    document.approved_by = user
    document.approved_at = timezone.now()
    document.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])


def send_back(document, user):
    if not user.is_translator:
        raise WorkflowError("Only a translator can send a document back.")
    if document.status != Document.Status.APPROVED:
        raise WorkflowError("Only an approved document can be sent back.")
    reopen(document)
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_workflow.py -q
```

Expected: `6 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/workflow.py tests/test_workflow.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: approval rules for documents" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 19: Marking documents out of date when the record changes

Spec section 8: "Changing a shared fact on the record does the same to every document that prints that fact." `record_changed(user, student, tokens)` reopens every document of the student whose field list reads, or compares with, a path that depends on one of the tokens. The case record's views call it at each of their save points, inside the same transaction as the save.

When that withdraws an approval, an audit row is written against the document: "approval withdrawn" and the tokens that caused it, which are names of columns and never values. Without it the translator would find their approval gone and no trace of why.

Which token each save point sends:

| Save point in `cases/views.py` | Tokens |
|---|---|
| `StudentUpdateView.form_valid` | `student.<column>` for each changed column |
| `FamilyOrderResetView.post` | `person.sort_order` |
| `ChildCreateView.form_valid` | `<kind>.added` |
| `ChildUpdateView.form_valid` | `<kind>.<column>` for each changed column, plus `person.sort_order` when a birth date or role changed, because the default order may have moved people |
| `ChildDeleteView.form_valid` | `<kind>.deleted` |

`<kind>` is the word already in the URL: `person`, `history`, `bank`, `business`, `application`. A token no path depends on, such as `bank.added`, touches nothing.

**Files:**
- Create: `documents/staleness.py`
- Modify: `cases/views.py`
- Test: `tests/test_staleness.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_staleness.py`:

```python
import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from documents import workflow
from documents.models import GeneratedFile
from documents.staleness import reads, record_changed

from .factories import add_template, make_case, personal_record, staff, translator
from .office import FIELDS, para

pytestmark = pytest.mark.django_db


@pytest.fixture
def approved(tmp_path):
    """An approved personal record with one generated file."""
    document = personal_record(make_case())
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, translator())
    GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    return document


def state(document):
    document.refresh_from_db()
    return document.status, document.generated_files.get().out_of_date


def test_a_field_list_reads_the_columns_behind_its_paths():
    tokens = reads(FIELDS)

    assert {"person.name_en", "person.birth_date", "person.added", "person.sort_order"} <= tokens
    assert "student.passport_number" not in tokens


def test_a_change_the_document_prints_reopens_it(approved):
    touched = record_changed(staff(), approved.student, {"person.birth_date", "bank.added"})

    assert touched == [approved]
    assert state(approved) == ("entered", True)


def test_a_withdrawn_approval_is_logged_against_the_document(approved):
    user = staff()

    record_changed(user, approved.student, {"person.birth_date", "person.name_en", "bank.added"})

    entry = AuditLog.objects.get(document=approved, action="update")
    assert (entry.user, entry.target, entry.student) == (user, "document", approved.student)
    assert entry.detail == "approval withdrawn: person.birth_date, person.name_en"


def test_a_document_that_was_not_approved_gets_no_such_row():
    document = personal_record(make_case())

    touched = record_changed(staff(), document.student, {"person.birth_date"})

    assert touched == [document]
    assert not AuditLog.objects.filter(document=document).exists()


def test_a_change_the_document_does_not_print_leaves_it_alone(approved):
    touched = record_changed(staff(), approved.student, {"student.passport_number", "bank.added"})

    assert touched == []
    assert state(approved) == ("approved", False)


@pytest.fixture
def signed_in(client):
    client.force_login(staff())
    return client


def test_editing_a_person_on_the_case_record_reopens_the_document(signed_in, approved):
    student = approved.student
    father = student.people.get(role="father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
         "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Tailor",
         "national_id": "12/TESTAB(N)123456", "sort_order": 1},
    )

    assert state(approved) == ("entered", True)


def test_saving_a_person_without_changes_leaves_the_document_alone(signed_in, approved):
    student = approved.student
    father = student.people.get(role="father")

    signed_in.post(
        reverse("cases:child_edit", args=[student.pk, "person", father.pk]),
        {"role": "father", "name_en": "TEST PERSON TWO", "is_sponsor": "on", "gender": "male",
         "birth_date": "1969-02-11", "marital_status": "married", "occupation": "Office worker",
         "national_id": "12/TESTAB(N)123456", "sort_order": 1},
    )

    assert state(approved) == ("approved", False)


def test_adding_and_deleting_people_and_history_reopen_the_document(signed_in, approved):
    student = approved.student
    signed_in.post(
        reverse("cases:child_add", args=[student.pk, "history"]),
        {"kind": "employment", "place_name": "Test Company"},
    )
    assert state(approved) == ("entered", True)

    workflow.approve(approved, User.objects.get(role="translator"))
    mother = student.people.get(role="mother")
    signed_in.post(reverse("cases:child_delete", args=[student.pk, "person", mother.pk]))
    approved.refresh_from_db()
    assert approved.status == "entered"


def test_changes_that_are_not_printed_leave_the_document_alone(signed_in, approved):
    student = approved.student
    expiry = timezone.localdate() + datetime.timedelta(days=3000)

    signed_in.post(
        reverse("cases:student_edit", args=[student.pk]),
        {"intake": "2027-10", "status": "active", "passport_number": "MT000002",
         "passport_expiry_date": expiry.isoformat()},
    )
    signed_in.post(
        reverse("cases:child_add", args=[student.pk, "bank"]),
        {"person": student.people.get(role="father").pk, "bank": "Test Bank", "account_number": "0001"},
    )

    assert state(approved) == ("approved", False)


def test_resetting_the_family_order_reopens_the_document(signed_in, approved):
    signed_in.post(reverse("cases:family_order_reset", args=[approved.student.pk]))

    assert state(approved) == ("entered", True)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_staleness.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.staleness`.

- [ ] **Step 3: Write `record_changed`**

Create `documents/staleness.py`:

```python
"""Mark documents out of date when the case record changes under them."""

from audit.models import AuditLog
from audit.services import record

from . import paths
from .models import Document
from .workflow import reopen


def reads(field_list):
    """Every change token that affects what this field list prints or compares."""
    tokens = set()
    for field in field_list:
        source = field.get("source", {})
        path = source.get("path") or source.get("compare")
        if path is not None:
            tokens |= paths.depends(path)
    return frozenset(tokens)


def record_changed(user, student, tokens):
    """Call after `user` changes the case record. `tokens` name what
    changed, for example {"person.birth_date"} or {"history.added"}. Every
    document of the student that prints or compares one of them goes back
    to entered and its generated files are flagged. A withdrawn approval is
    written to the audit log against the document, with the names of what
    changed and never a value. Returns the documents touched."""
    tokens = set(tokens)
    touched = []
    for document in student.documents.select_related("variant"):
        hit = reads(document.variant.field_list) & tokens
        if not hit:
            continue
        was_approved = document.status == Document.Status.APPROVED
        reopen(document)
        if was_approved:
            record(
                user,
                AuditLog.Action.UPDATE,
                target="document",
                detail=("approval withdrawn: " + ", ".join(sorted(hit)))[:200],
                student=student,
                document=document,
            )
        touched.append(document)
    return touched
```

- [ ] **Step 4: Call it from the case record's save points**

In `cases/views.py`, add one import. Replace:

```python
from audit.services import record
```

with:

```python
from audit.services import record
from documents.staleness import record_changed
```

In `StudentUpdateView.form_valid`, inside the `with transaction.atomic():` block, replace:

```python
                detail=", ".join(form.changed_data)[:200],
                student=self.object,
            )
```

with:

```python
                detail=", ".join(form.changed_data)[:200],
                student=self.object,
            )
            record_changed(
                self.request.user, self.object, {f"student.{name}" for name in form.changed_data}
            )
```

In `FamilyOrderResetView.post`, replace:

```python
                detail="family order reset",
                student=student,
            )
```

with:

```python
                detail="family order reset",
                student=student,
            )
            record_changed(request.user, student, {"person.sort_order"})
```

In `ChildMixin`, add a method after `log`. Replace:

```python
            self.request.user, action, target=self.kind, detail=detail[:200], student=self.student
        )
```

with:

```python
            self.request.user, action, target=self.kind, detail=detail[:200], student=self.student
        )

    def changed(self, *what):
        """Tell the documents which part of the record changed, for example
        changed("added") or changed("birth_date", "role")."""
        record_changed(self.request.user, self.student, {f"{self.kind}.{name}" for name in what})
```

In `ChildCreateView.form_valid`, replace:

```python
            self.log(AuditLog.Action.CREATE)
        return redirect(self.get_success_url())
```

with:

```python
            self.log(AuditLog.Action.CREATE)
            self.changed("added")
        return redirect(self.get_success_url())
```

In `ChildUpdateView.form_valid`, replace:

```python
            self.log(AuditLog.Action.UPDATE, ", ".join(form.changed_data))
```

with:

```python
            self.log(AuditLog.Action.UPDATE, ", ".join(form.changed_data))
            if self.model is Person and changed & {"birth_date", "role"}:
                # The default family order may have moved people.
                changed.add("sort_order")
            self.changed(*changed)
```

In `ChildDeleteView.form_valid`, replace:

```python
            self.object.delete()
            self.log(AuditLog.Action.DELETE)
```

with:

```python
            self.object.delete()
            self.log(AuditLog.Action.DELETE)
            self.changed("deleted")
```

- [ ] **Step 5: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_staleness.py tests/test_views.py -q
```

Expected: `52 passed`, exit code 0. `tests/test_views.py` is Plan 1's: the case record still behaves as before.

- [ ] **Step 6: Commit**

```powershell
git add documents/staleness.py cases/views.py tests/test_staleness.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: a change on the case record sends affected documents back for approval" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 20: Checks

A registry of checks (spec section 9). Each check is one function, registered with `@check`, with its own tests. A result carries a level (`blocking` or `warning`), a code, a message and, where it applies, the field. Results are never stored: they are worked out from the record as it is at that moment, every time a document is shown, saved or generated.

This task adds four: a required value is missing (blocking), the case does not have exactly one sponsor (blocking, carried forward from Plan 1), the passport expires within a year (warning), the education dates leave a gap (warning). Task 31 adds the two that concern typed values.

**Files:**
- Create: `documents/checks.py`
- Test: `tests/test_checks.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_checks.py`:

```python
import datetime

import pytest
from django.utils import timezone

from cases.models import HistoryEntry
from documents import checks

from .factories import make_case, personal_record

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return personal_record(make_case())


def codes(document, level=None):
    return [r.code for r in checks.run(document) if level in (None, r.level)]


def test_a_complete_case_has_no_results(document):
    assert checks.run(document) == []


def test_an_empty_required_field_blocks(document):
    applicant = document.student.applicant
    applicant.address = ""
    applicant.save()

    results = checks.run(document)

    assert [(r.level, r.code, r.field) for r in results] == [
        ("blocking", "required_empty", "applicant_address")
    ]
    assert "applicant_address" in results[0].message


def test_a_case_with_no_family_is_missing_the_first_family_row(document):
    document.student.people.exclude(role="self").delete()

    fields = [r.field for r in checks.run(document) if r.code == "required_empty"]

    assert fields == ["family.1.name_en", "family.1.relationship"]


@pytest.mark.parametrize("sponsors, expected", [(0, True), (1, False), (2, True)])
def test_the_case_must_have_exactly_one_sponsor(document, sponsors, expected):
    people = list(document.student.people.exclude(role="self"))
    for position, person in enumerate(people):
        person.is_sponsor = position < sponsors
        person.save()

    assert ("one_sponsor" in codes(document, "blocking")) is expected


@pytest.mark.parametrize("days, expected", [(30, True), (365, True), (366, False), (-10, True)])
def test_a_passport_that_expires_within_a_year_warns(document, days, expected):
    student = document.student
    student.passport_expiry_date = timezone.localdate() + datetime.timedelta(days=days)
    student.save()

    assert ("passport_expiry" in codes(document, "warning")) is expected


def test_no_passport_date_is_not_a_warning(document):
    document.student.passport_expiry_date = None
    document.student.save()

    assert "passport_expiry" not in codes(document)


def test_a_gap_in_education_warns(document):
    HistoryEntry.objects.create(
        student=document.student, kind="education", place_name="Test Graduate School",
        start_date=datetime.date(2027, 6, 1),
    )

    results = [r for r in checks.run(document) if r.code == "education_gap"]

    assert [r.level for r in results] == ["warning"]
    assert "63 months between education entries 2 and 3" in results[0].message


def test_a_school_holiday_or_a_job_is_not_a_gap(document):
    HistoryEntry.objects.create(
        student=document.student, kind="employment", place_name="Test Company",
        start_date=datetime.date(2028, 1, 1),
    )

    assert "education_gap" not in codes(document)


def test_blocking_picks_out_the_results_that_stop_generation(document):
    document.student.people.update(is_sponsor=False)
    document.student.passport_expiry_date = timezone.localdate()
    document.student.save()

    results = checks.run(document)

    assert {r.level for r in results} == {"blocking", "warning"}
    assert [r.code for r in checks.blocking(results)] == ["one_sponsor"]
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_checks.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `checks` from `documents`.

- [ ] **Step 3: Write the implementation**

Create `documents/checks.py`:

```python
"""Checks on a document. Each check is one function with its own tests.

A blocking result stops generation until it is fixed. A warning is shown
and staff can proceed. Checks run every time a document is shown, saved
or generated, always against the record as it is now."""

from dataclasses import dataclass

from django.utils import timezone

from . import context, paths
from .fieldlist import missing_required
from .models import DocumentType

BLOCKING = "blocking"
WARNING = "warning"
GAP_MONTHS = 6
PASSPORT_DAYS = 365


@dataclass(frozen=True)
class Result:
    level: str
    code: str
    message: str
    field: str = ""


CHECKS = []


def check(function):
    """Register a check: a function (document, scalars, groups) -> results."""
    CHECKS.append(function)
    return function


def run(document):
    scalars, groups = context.build(document)
    results = []
    for function in CHECKS:
        results += function(document, scalars, groups)
    return results


def blocking(results):
    return [result for result in results if result.level == BLOCKING]


def _is_school_form(document):
    return document.document_type.kind == DocumentType.Kind.SCHOOL_FORM


@check
def required_empty(document, scalars, groups):
    return [
        Result(BLOCKING, "required_empty", f"A required value is missing: {key}", key)
        for key in missing_required(document.variant.field_list, scalars, groups)
    ]


@check
def one_sponsor(document, scalars, groups):
    sponsors = sum(1 for person in document.student.people.all() if person.is_sponsor)
    if sponsors == 1:
        return []
    return [
        Result(BLOCKING, "one_sponsor", f"The case must have exactly one sponsor; it has {sponsors}.")
    ]


@check
def passport_expiry(document, scalars, groups):
    expiry = document.student.passport_expiry_date
    if not _is_school_form(document) or expiry is None:
        return []
    if (expiry - timezone.localdate()).days > PASSPORT_DAYS:
        return []
    return [Result(WARNING, "passport_expiry", "The passport expires within a year.")]


@check
def education_gap(document, scalars, groups):
    if not _is_school_form(document):
        return []
    entries = [e for e in paths.read_list("education", document) if e["start_date"]]
    results = []
    for number, (before, after) in enumerate(zip(entries, entries[1:]), start=1):
        if before["end_date"] is None:
            continue
        months = (after["start_date"].year - before["end_date"].year) * 12 + (
            after["start_date"].month - before["end_date"].month
        )
        if months > GAP_MONTHS:
            results.append(
                Result(
                    WARNING,
                    "education_gap",
                    f"There are {months} months between education entries {number} and {number + 1}.",
                )
            )
    return results
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_checks.py -q
```

Expected: `14 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/checks.py tests/test_checks.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: check registry with the first four checks" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 21: PDF conversion

The same approach as `spike/convert.py`: LibreOffice, headless. `spike/` is left alone and nothing is imported from it. Two differences: the program's name comes from the `SOFFICE_BINARY` setting, and each conversion gets its own LibreOffice profile folder, because two web requests may convert at the same moment and a shared profile makes the second one fail.

LibreOffice is in the Docker image and usually not on a developer's Windows machine. `available()` lets the generator skip the PDF there. The tests fake the program.

The small files `tests/office.py` builds are enough for the filling engine, but LibreOffice cannot open them. No automated test calls the real program; Task 34 does.

**Files:**
- Create: `documents/pdf.py`
- Test: `tests/test_pdf.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_pdf.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_pdf.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `pdf` from `documents`.

- [ ] **Step 3: Write the implementation**

Create `documents/pdf.py`:

```python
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
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_pdf.py -q
```

Expected: `4 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/pdf.py tests/test_pdf.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: PDF conversion with LibreOffice" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 22: Generation

`generate(document, user)` is synchronous. It refuses unless the document is approved and has no blocking check failure, fills the newest template of the variant, stores the Office file, and then converts it to PDF. Without LibreOffice the Office file is still produced and `pdf_note` says the PDF was skipped. Stored file names are built from the document type's code and the document's number, never from a person's name.

The template is read through Django's storage API and the output is written in a temporary folder before it is stored, so nothing here assumes a local media folder.

**Files:**
- Create: `documents/generation.py`
- Test: `tests/test_generation.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_generation.py`:

```python
import zipfile
from pathlib import Path

import pytest

from documents import pdf, workflow
from documents.generation import GenerationError, generate

from .factories import PERSONAL_RECORD_BODY, add_template, make_case, personal_record, staff, translator
from .office import para

pytestmark = pytest.mark.django_db


@pytest.fixture
def approved(tmp_path):
    document = personal_record(make_case())
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, translator())
    return document


@pytest.fixture
def no_libreoffice(monkeypatch):
    monkeypatch.setattr(pdf, "available", lambda: False)


@pytest.fixture
def fake_libreoffice(monkeypatch):
    def convert(src, outdir):
        made = Path(outdir) / (Path(src).stem + ".pdf")
        made.write_bytes(b"%PDF-1.7 fake")
        return made

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", convert)


def document_text(generated):
    with generated.office_file.open("rb") as handle, zipfile.ZipFile(handle) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def test_generates_the_office_file_from_the_record(approved, no_libreoffice):
    user = staff()

    generated = generate(approved, user)

    text = document_text(generated)
    assert "Name: TEST PERSON ONE" in text
    assert "<w:t>2003</w:t>" in text and "<w:t>05</w:t>" in text
    assert "TEST PERSON TWO" in text and "FATHER" in text and "1969/Y 02/M 11/D" in text
    assert "Test University" in text and "2022 / Y 03/M" in text
    assert "{{" not in text
    assert generated.office_file.name == f"generated/{approved.student_id}/{approved.pk}/personal-record-{approved.pk}.docx"
    assert (generated.created_by, generated.template) == (user, approved.variant.templates.first())
    assert approved.state == "generated"


def test_without_libreoffice_the_pdf_is_skipped_and_said_so(approved, no_libreoffice):
    generated = generate(approved, staff())

    assert not generated.pdf_file
    assert "skipped" in generated.pdf_note


def test_with_libreoffice_the_pdf_is_stored_too(approved, fake_libreoffice):
    generated = generate(approved, staff())

    assert generated.pdf_file.name.endswith(f"personal-record-{approved.pk}.pdf")
    assert generated.pdf_file.read() == b"%PDF-1.7 fake"
    assert generated.pdf_note == ""


def test_a_failed_conversion_still_keeps_the_office_file(approved, monkeypatch):
    def fail(src, outdir):
        raise pdf.ConversionError("no")

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", fail)

    generated = generate(approved, staff())

    assert generated.pk and not generated.pdf_file
    assert "could not be made" in generated.pdf_note


def test_the_newest_template_is_used(approved, no_libreoffice, tmp_path):
    add_template(approved.variant, tmp_path, para("Version two: {{applicant_name}}"))

    generated = generate(approved, staff())

    assert generated.template.version == 2
    assert "Version two: TEST PERSON ONE" in document_text(generated)


def test_a_document_that_is_not_approved_is_refused(approved, no_libreoffice):
    workflow.send_back(approved, approved.approved_by)

    with pytest.raises(GenerationError, match="Only an approved document"):
        generate(approved, staff())


def test_a_blocking_check_stops_generation(approved, no_libreoffice):
    approved.student.people.update(is_sponsor=False)

    with pytest.raises(GenerationError) as error:
        generate(approved, staff())

    assert error.value.messages == ["The case must have exactly one sponsor; it has 0."]
    assert approved.generated_files.count() == 0


def test_no_template_is_refused(no_libreoffice):
    document = personal_record(make_case())
    workflow.approve(document, translator())

    with pytest.raises(GenerationError, match="no template yet"):
        generate(document, staff())
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_generation.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.generation`.

- [ ] **Step 3: Write the implementation**

Create `documents/generation.py`:

```python
"""Produce the Office file, and the PDF when it can be made, for a document."""

import tempfile
from pathlib import Path

from django.core.files import File

from . import checks, context, pdf
from .filling.engine import fill
from .models import Document, GeneratedFile


class GenerationError(Exception):
    def __init__(self, messages):
        super().__init__("; ".join(messages))
        self.messages = messages


def generate(document, user):
    """Fill the newest template of the document's variant and store the
    result. Returns the GeneratedFile; its `pdf_note` says why there is no
    PDF when there is none. Raises GenerationError with messages for staff."""
    if document.status != Document.Status.APPROVED:
        raise GenerationError(["Only an approved document can be generated."])
    failures = checks.blocking(checks.run(document))
    if failures:
        raise GenerationError([failure.message for failure in failures])
    template = document.variant.templates.first()
    if template is None:
        raise GenerationError(["This document has no template yet. An administrator uploads one."])

    scalars, groups = context.build(document)
    name = f"{document.document_type.code}-{document.pk}{Path(template.file.name).suffix.lower()}"
    generated = GeneratedFile(document=document, template=template, created_by=user)
    generated.pdf_note = ""
    with tempfile.TemporaryDirectory() as folder:
        office = Path(folder) / name
        with template.file.open("rb") as source:
            report = fill(
                source, template.file.name, office, document.variant.field_list, scalars, groups
            )
        if not report.ok:
            raise GenerationError(report.messages())
        with office.open("rb") as handle:
            generated.office_file.save(name, File(handle), save=False)
        if not pdf.available():
            generated.pdf_note = "The PDF was skipped: LibreOffice is not installed on this machine."
        else:
            try:
                made = pdf.convert_to_pdf(office, folder)
            except pdf.ConversionError:
                generated.pdf_note = "The PDF could not be made. The Office file is ready."
            else:
                with made.open("rb") as handle:
                    generated.pdf_file.save(made.name, File(handle), save=False)
    generated.save()
    return generated
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_generation.py -q
```

Expected: `8 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/generation.py tests/test_generation.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: generate the Office file and the PDF" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 23: Screens: start a school form, review, approve, generate, download

The custom screens for a school form, in the style of the `cases` app: class-based views, plain templates, an audit row for every open, change, approval and download. The audit `detail` holds field names or a fixed word, never a value.

| URL | View | Who | What |
|---|---|---|---|
| `students/<id>/documents/school-form/` | `StartSchoolFormView` | staff | Pick the application and the form; creates the document as entered |
| `documents/<id>/` | `DocumentDetailView` | staff | Review: checks, values (read-only, from the record), approval and files |
| `documents/<id>/approve/` | `ApproveView` (POST) | translator | Approve |
| `documents/<id>/send-back/` | `SendBackView` (POST) | translator | Send back to entered |
| `documents/<id>/generate/` | `GenerateView` (POST) | staff | Generate the files |
| `files/<id>/office/` or `/pdf/` | `DownloadView` | staff | Download; refused for an out-of-date file |
| `approvals/` | `ApprovalQueueView` | translator | Every entered document |

"Staff" includes translators: a translator can do everything staff can.

**Files:**
- Create: `documents/display.py`, `documents/forms.py`, `documents/views.py`, `documents/urls.py`, `documents/templates/documents/start.html`, `documents/templates/documents/document_detail.html`, `documents/templates/documents/approval_queue.html`
- Modify: `portal/urls.py`, `templates/base.html`, `cases/views.py`, `cases/templates/cases/student_detail.html`
- Test: `tests/test_document_views.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_document_views.py`:

```python
import pytest
from django.urls import reverse

from audit.models import AuditLog
from cases.models import Application, School
from documents import pdf, workflow
from documents.models import Document

from .factories import (
    PERSONAL_RECORD_BODY,
    add_template,
    make_case,
    personal_record,
    personal_record_variant,
    staff,
    translator,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def no_libreoffice(monkeypatch):
    monkeypatch.setattr(pdf, "available", lambda: False)


@pytest.fixture
def student():
    return make_case()


@pytest.fixture
def as_staff(client):
    user = staff()
    client.force_login(user)
    return client


@pytest.fixture
def as_translator(client):
    user = translator()
    client.force_login(user)
    return client


def last_log():
    return AuditLog.objects.first()


def test_every_screen_requires_sign_in(client, student):
    document = personal_record(student)

    for url in [
        reverse("documents:start_school_form", args=[student.pk]),
        reverse("documents:detail", args=[document.pk]),
        reverse("documents:approval_queue"),
        reverse("documents:download", args=[1, "office"]),
    ]:
        response = client.get(url)
        assert response.status_code == 302
        assert response["Location"].startswith("/accounts/google/login/")
    assert client.post(reverse("documents:approve", args=[document.pk])).status_code == 302
    document.refresh_from_db()
    assert document.status == "entered"


def test_the_case_record_lists_documents_and_offers_to_start_one(as_staff, student):
    personal_record(student)

    response = as_staff.get(reverse("cases:student_detail", args=[student.pk]))

    assert "Personal record (履歴書)".encode() in response.content
    assert b"Entered" in response.content
    assert reverse("documents:start_school_form", args=[student.pk]).encode() in response.content


def test_starting_a_school_form_creates_an_entered_document(as_staff, student):
    start = reverse("documents:start_school_form", args=[student.pk])
    data = {"application": student.applications.get().pk, "variant": personal_record_variant().pk}

    response = as_staff.post(start, data)

    document = Document.objects.get()
    assert response["Location"] == reverse("documents:detail", args=[document.pk])
    assert (document.status, document.application, document.scan.name) == (
        "entered", student.applications.get(), "",
    )
    assert (last_log().action, last_log().target, last_log().document) == ("create", "document", document)

    again = as_staff.post(start, data)
    assert b"already has this form" in again.content
    assert Document.objects.count() == 1


def test_a_form_of_another_school_is_refused(as_staff, student):
    other = Application.objects.create(student=student, school=School.objects.create(name="Second School"))

    response = as_staff.post(
        reverse("documents:start_school_form", args=[student.pk]),
        {"application": other.pk, "variant": personal_record_variant().pk},
    )

    assert b"belongs to a different school" in response.content
    assert Document.objects.count() == 0


def test_the_review_screen_shows_record_values_and_checks_and_logs_the_view(as_staff, student):
    document = personal_record(student)
    student.people.update(is_sponsor=False)

    response = as_staff.get(reverse("documents:detail", args=[document.pk]))

    assert response.status_code == 200
    assert b"TEST PERSON ONE" in response.content
    assert b"2003-05-17" in response.content
    assert b"Test University" in response.content
    assert b"exactly one sponsor" in response.content
    assert b"Approve</button>" not in response.content
    assert (last_log().action, last_log().target, last_log().document) == ("view", "document", document)
    assert last_log().detail == ""


def test_a_translator_approves_and_sends_back(as_translator, student):
    document = personal_record(student)
    detail = reverse("documents:detail", args=[document.pk])
    assert b"Approve</button>" in as_translator.get(detail).content

    response = as_translator.post(reverse("documents:approve", args=[document.pk]))

    document.refresh_from_db()
    assert response["Location"] == detail
    assert document.status == "approved"
    assert (last_log().action, last_log().document) == ("approve", document)

    as_translator.post(reverse("documents:send_back", args=[document.pk]))

    document.refresh_from_db()
    assert document.status == "entered"
    assert (last_log().action, last_log().detail) == ("update", "sent back")


def test_staff_cannot_approve(as_staff, student):
    document = personal_record(student)

    response = as_staff.post(reverse("documents:approve", args=[document.pk]), follow=True)

    document.refresh_from_db()
    assert document.status == "entered"
    assert b"Only a translator can approve" in response.content
    assert not AuditLog.objects.filter(action="approve").exists()


def test_the_approval_queue_is_for_translators_and_lists_entered_documents(client, student):
    waiting = personal_record(student)
    user = translator()
    client.force_login(user)

    response = client.get(reverse("documents:approval_queue"))

    assert response.status_code == 200
    assert reverse("documents:detail", args=[waiting.pk]).encode() in response.content

    workflow.approve(waiting, user)
    assert b"Nothing is waiting" in client.get(reverse("documents:approval_queue")).content

    client.force_login(staff())
    assert client.get(reverse("documents:approval_queue")).status_code == 403


def test_generate_and_download(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    workflow.approve(document, translator())

    response = as_staff.post(reverse("documents:generate", args=[document.pk]), follow=True)

    generated = document.generated_files.get()
    assert b"The file was generated" in response.content
    assert b"LibreOffice is not installed" in response.content
    assert AuditLog.objects.filter(action="create", target="generated_file", document=document).exists()

    download = as_staff.get(reverse("documents:download", args=[generated.pk, "office"]))

    assert download.status_code == 200
    assert f"personal-record-{document.pk}.docx" in download["Content-Disposition"]
    assert b"".join(download.streaming_content)[:2] == b"PK"
    assert (last_log().action, last_log().target, last_log().detail) == ("view", "generated_file", "office")
    assert as_staff.get(reverse("documents:download", args=[generated.pk, "pdf"])).status_code == 404
    assert as_staff.get(reverse("documents:download", args=[generated.pk, "other"])).status_code == 404


def test_generation_is_refused_with_reasons(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    generate = reverse("documents:generate", args=[document.pk])

    not_approved = as_staff.post(generate, follow=True)
    workflow.approve(document, translator())
    student.people.update(is_sponsor=False)
    blocked = as_staff.post(generate, follow=True)

    assert b"Only an approved document can be generated" in not_approved.content
    assert b"exactly one sponsor" in blocked.content
    assert document.generated_files.count() == 0


def test_an_out_of_date_file_cannot_be_downloaded(as_staff, student, tmp_path):
    document = personal_record(student)
    add_template(document.variant, tmp_path, PERSONAL_RECORD_BODY)
    user = translator()
    workflow.approve(document, user)
    as_staff.post(reverse("documents:generate", args=[document.pk]))
    generated = document.generated_files.get()

    workflow.send_back(document, user)

    assert as_staff.get(reverse("documents:download", args=[generated.pk, "office"])).status_code == 404
    assert b"Out of date" in as_staff.get(reverse("documents:detail", args=[document.pk])).content
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_document_views.py -q
```

Expected: FAIL, with `NoReverseMatch`: `documents` is not a registered namespace.

- [ ] **Step 3: Write the review helper, the form and the views**

Create `documents/display.py`:

```python
"""A document's values as text, for the review screen."""

from . import context
from .fieldlist import is_group, is_typed
from .formatters import render


def describe(document):
    """Return (fields, tables). `fields` is a list of (label, text, origin)
    with origin "record" or "typed". `tables` is one dict per repeating
    group: label, origin, headers and rows of text."""
    scalars, groups = context.build(document)
    fields, tables = [], []
    for field in document.variant.field_list:
        origin = "typed" if is_typed(field) else "record"
        if not is_group(field):
            fields.append((field["label"], render(scalars[field["name"]]), origin))
            continue
        tables.append(
            {
                "label": field["label"],
                "origin": origin,
                "headers": [inner["label"] for inner in field["fields"]],
                "rows": [
                    [render(row[inner["name"]]) for inner in field["fields"]]
                    for row in groups[field["name"]]
                ],
            }
        )
    return fields, tables
```

Create `documents/forms.py`:

```python
from django import forms

from .models import Document, DocumentType, Variant


class SchoolFormStartForm(forms.Form):
    """Pick which school form to prepare, and for which application."""

    application = forms.ModelChoiceField(queryset=None)
    variant = forms.ModelChoiceField(queryset=None, label="Form")

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["application"].queryset = student.applications.select_related("school")
        self.fields["variant"].queryset = Variant.objects.filter(
            document_type__kind=DocumentType.Kind.SCHOOL_FORM
        ).select_related("document_type")

    def clean(self):
        cleaned = super().clean()
        application, variant = cleaned.get("application"), cleaned.get("variant")
        if application is None or variant is None:
            return cleaned
        if variant.school_id != application.school_id:
            raise forms.ValidationError("This form belongs to a different school.")
        if Document.objects.filter(
            application=application, document_type=variant.document_type
        ).exists():
            raise forms.ValidationError("This application already has this form.")
        return cleaned
```

Create `documents/views.py`:

```python
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, FormView, ListView

from audit.models import AuditLog
from audit.services import record
from cases.models import Student

from . import checks, display, workflow
from .forms import SchoolFormStartForm
from .generation import GenerationError, generate
from .models import Document, GeneratedFile


def log(request, action, document, target="document", detail=""):
    """One audit row about a document. `detail` names fields, never values."""
    record(
        request.user, action, target=target, detail=detail[:200],
        student=document.student, document=document,
    )


class StartView(LoginRequiredMixin, FormView):
    """Shared by the two ways to start a document."""

    template_name = "documents/start.html"
    heading = ""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.student = get_object_or_404(Student, pk=kwargs["student_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["student"] = self.student
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["student"] = self.student
        context["heading"] = self.heading
        return context


class StartSchoolFormView(StartView):
    form_class = SchoolFormStartForm
    heading = "Start a school form"

    def form_valid(self, form):
        variant = form.cleaned_data["variant"]
        with transaction.atomic():
            # A school form has nothing to upload, so it starts as entered.
            document = Document.objects.create(
                student=self.student,
                document_type=variant.document_type,
                variant=variant,
                application=form.cleaned_data["application"],
                status=Document.Status.ENTERED,
            )
            log(self.request, AuditLog.Action.CREATE, document)
        return redirect("documents:detail", pk=document.pk)


class DocumentDetailView(LoginRequiredMixin, DetailView):
    """Review: the values, the check results, the files and what can be done next."""

    template_name = "documents/document_detail.html"
    context_object_name = "document"

    def get_queryset(self):
        return Document.objects.select_related(
            "student", "document_type", "variant", "application__school", "approved_by"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        document = self.object
        user = self.request.user
        context["student"] = document.student
        context["fields"], context["tables"] = display.describe(document)
        context["results"] = checks.run(document)
        context["blocked"] = bool(checks.blocking(context["results"]))
        context["files"] = document.generated_files.select_related("template")
        context["can_approve"] = user.is_translator and document.status == Document.Status.ENTERED
        context["can_send_back"] = user.is_translator and document.status == Document.Status.APPROVED
        context["can_generate"] = document.status == Document.Status.APPROVED
        return context

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        log(request, AuditLog.Action.VIEW, self.object)
        return response


class DocumentActionView(LoginRequiredMixin, View):
    """A button on the review screen. Subclasses say what it does."""

    def post(self, request, pk):
        document = get_object_or_404(Document.objects.select_related("student"), pk=pk)
        try:
            with transaction.atomic():
                self.act(request, document)
        except workflow.WorkflowError as error:
            messages.error(request, str(error))
        except GenerationError as error:
            for message in error.messages:
                messages.error(request, message)
        return redirect("documents:detail", pk=document.pk)


class ApproveView(DocumentActionView):
    def act(self, request, document):
        workflow.approve(document, request.user)
        log(request, AuditLog.Action.APPROVE, document)
        messages.success(request, "Approved.")


class SendBackView(DocumentActionView):
    def act(self, request, document):
        workflow.send_back(document, request.user)
        log(request, AuditLog.Action.UPDATE, document, detail="sent back")
        messages.success(request, "Sent back to entered.")


class GenerateView(DocumentActionView):
    def act(self, request, document):
        generated = generate(document, request.user)
        log(request, AuditLog.Action.CREATE, document, target="generated_file")
        messages.success(request, "The file was generated.")
        if generated.pdf_note:
            messages.warning(request, generated.pdf_note)


class DownloadView(LoginRequiredMixin, View):
    """Generated files are never served by URL: they come through here,
    to signed-in users only, and each download is logged."""

    def get(self, request, pk, kind):
        generated = get_object_or_404(GeneratedFile.objects.select_related("document__student"), pk=pk)
        field = {"office": generated.office_file, "pdf": generated.pdf_file}.get(kind)
        if not field or generated.out_of_date:
            raise Http404("No such file")
        log(request, AuditLog.Action.VIEW, generated.document, target="generated_file", detail=kind)
        return FileResponse(field.open("rb"), as_attachment=True, filename=Path(field.name).name)


class ApprovalQueueView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """Every entered document, waiting for a translator."""

    template_name = "documents/approval_queue.html"
    context_object_name = "documents"

    def test_func(self):
        return self.request.user.is_translator

    def get_queryset(self):
        return (
            Document.objects.filter(status=Document.Status.ENTERED)
            .select_related("student", "document_type", "variant", "application__school")
            .prefetch_related("student__people")
            .order_by("updated_at")
        )
```

`StartView` is the shared base for starting a document. `log` is a module-level helper so that the translation views of Task 32 can use both.

- [ ] **Step 4: Write the URLs**

Create `documents/urls.py`:

```python
from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path(
        "students/<int:student_pk>/documents/school-form/",
        views.StartSchoolFormView.as_view(),
        name="start_school_form",
    ),
    path("documents/<int:pk>/", views.DocumentDetailView.as_view(), name="detail"),
    path("documents/<int:pk>/approve/", views.ApproveView.as_view(), name="approve"),
    path("documents/<int:pk>/send-back/", views.SendBackView.as_view(), name="send_back"),
    path("documents/<int:pk>/generate/", views.GenerateView.as_view(), name="generate"),
    path("files/<int:pk>/<str:kind>/", views.DownloadView.as_view(), name="download"),
    path("approvals/", views.ApprovalQueueView.as_view(), name="approval_queue"),
]
```

In `portal/urls.py`, replace:

```python
    path("", include("cases.urls")),
```

with:

```python
    path("", include("cases.urls")),
    path("", include("documents.urls")),
```

- [ ] **Step 5: Write the templates**

Create `documents/templates/documents/start.html`:

```html
{% extends "base.html" %}
{% block title %}{{ heading }}{% endblock %}
{% block content %}
  <h1>{{ heading }}</h1>
  <p class="muted">{{ student }}</p>
  <form method="post" enctype="multipart/form-data">
    {% csrf_token %}
    {{ form.as_p }}
    <button type="submit">Start</button>
    <a class="button" href="{% url 'cases:student_detail' student.pk %}">Cancel</a>
  </form>
{% endblock %}
```

The form is sent as `multipart/form-data` although a school form uploads nothing: Task 32 reuses this template for translations, which upload a scan.

Create `documents/templates/documents/document_detail.html`:

```html
{% extends "base.html" %}
{% block title %}{{ document.document_type.name }}{% endblock %}
{% block content %}
  <p><a href="{% url 'cases:student_detail' student.pk %}">Back to the case</a></p>
  <h1>{{ document.document_type.name }}</h1>
  <p class="muted">
    {{ student }} · {{ document.variant.name }}
    {% if document.application %}· for {{ document.application.school.name }}{% endif %}
    · <strong>{{ document.state|capfirst }}</strong>
    {% if document.approved_by %}· approved by {{ document.approved_by.email }}{% endif %}
  </p>

  <h2>Checks</h2>
  {% if results %}
    <ul>
      {% for result in results %}
        <li class="{{ result.level }}"><strong>{{ result.level|capfirst }}:</strong> {{ result.message }}</li>
      {% endfor %}
    </ul>
  {% else %}
    <p class="muted">No problems found.</p>
  {% endif %}

  <h2>Values</h2>
  <p class="muted">Values marked "record" come from the case record and are changed there.</p>
  <table>
    {% for label, text, origin in fields %}
      <tr><th>{{ label }}</th><td>{{ text }}</td><td class="muted">{{ origin }}</td></tr>
    {% endfor %}
  </table>
  {% for table in tables %}
    <h3>{{ table.label }} <span class="muted">({{ table.origin }})</span></h3>
    <table>
      <thead><tr>{% for header in table.headers %}<th>{{ header }}</th>{% endfor %}</tr></thead>
      <tbody>
        {% for row in table.rows %}
          <tr>{% for text in row %}<td>{{ text }}</td>{% endfor %}</tr>
        {% endfor %}
      </tbody>
    </table>
  {% endfor %}

  <h2>Approval and files</h2>
  {% if can_approve %}
    <form method="post" action="{% url 'documents:approve' document.pk %}">{% csrf_token %}
      <button type="submit">Approve</button>
    </form>
  {% endif %}
  {% if can_send_back %}
    <form method="post" action="{% url 'documents:send_back' document.pk %}">{% csrf_token %}
      <button type="submit">Send back</button>
    </form>
  {% endif %}
  {% if can_generate %}
    {% if blocked %}
      <p class="blocking">Fix the blocking checks before generating.</p>
    {% else %}
      <form method="post" action="{% url 'documents:generate' document.pk %}">{% csrf_token %}
        <button type="submit">Generate</button>
      </form>
    {% endif %}
  {% elif not can_approve %}
    <p class="muted">A translator approves this document before a file can be generated.</p>
  {% endif %}

  <table>
    <thead><tr><th>Generated</th><th>Template</th><th>Files</th></tr></thead>
    <tbody>
      {% for file in files %}
        <tr>
          <td>{{ file.created_at|date:"Y-m-d H:i" }}</td>
          <td>version {{ file.template.version }}</td>
          <td>
            {% if file.out_of_date %}
              <span class="muted">Out of date</span>
            {% else %}
              <a href="{% url 'documents:download' file.pk 'office' %}">Word or Excel</a>
              {% if file.pdf_file %}· <a href="{% url 'documents:download' file.pk 'pdf' %}">PDF</a>
              {% else %}· <span class="muted">no PDF</span>{% endif %}
            {% endif %}
          </td>
        </tr>
      {% empty %}
        <tr><td colspan="3" class="muted">Nothing generated yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
{% endblock %}
```

Create `documents/templates/documents/approval_queue.html`:

```html
{% extends "base.html" %}
{% block title %}Approvals{% endblock %}
{% block content %}
  <h1>Waiting for approval</h1>
  <table>
    <thead><tr><th>Student</th><th>Document</th><th>For</th><th>Last change</th><th></th></tr></thead>
    <tbody>
      {% for document in documents %}
        <tr>
          <td>{{ document.student }}</td>
          <td>{{ document.document_type.name }}</td>
          <td>{% if document.application %}{{ document.application.school.name }}{% else %}All schools{% endif %}</td>
          <td>{{ document.updated_at|date:"Y-m-d H:i" }}</td>
          <td><a href="{% url 'documents:detail' document.pk %}">Open</a></td>
        </tr>
      {% empty %}
        <tr><td colspan="5" class="muted">Nothing is waiting.</td></tr>
      {% endfor %}
    </tbody>
  </table>
{% endblock %}
```

- [ ] **Step 6: Show messages and the Approvals link in the shared layout**

In `templates/base.html`, replace:

```html
    .muted { color: #57606a; }
```

with:

```html
    .muted { color: #57606a; }
    .blocking, .error { color: #b42318; }
    .warning { color: #9a6700; }
    .messages { list-style: none; padding: .6rem 1rem; border: 1px solid #d0d7de; border-radius: 6px; }
```

In `templates/base.html`, replace:

```html
      <span class="muted">{{ user.email }}</span>
```

with:

```html
      {% if user.is_translator %}<a href="{% url 'documents:approval_queue' %}">Approvals</a>{% endif %}
      <span class="muted">{{ user.email }}</span>
```

In `templates/base.html`, replace:

```html
  <main>{% block content %}{% endblock %}</main>
```

with:

```html
  <main>
    {% if messages %}
      <ul class="messages">
        {% for message in messages %}<li class="{{ message.tags }}">{{ message }}</li>{% endfor %}
      </ul>
    {% endif %}
    {% block content %}{% endblock %}
  </main>
```

- [ ] **Step 7: Add the Documents section to the case record**

In `cases/views.py`, in `StudentDetailView.get_context_data`, replace:

```python
        context["applications"] = student.applications.select_related("school")
        return context
```

with:

```python
        context["applications"] = student.applications.select_related("school")
        context["documents"] = student.documents.select_related(
            "document_type", "variant", "application__school"
        ).prefetch_related("generated_files")
        return context
```

At the end of `cases/templates/cases/student_detail.html`, replace:

```html
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'application' %}">Add application</a></p>
{% endblock %}
```

with:

```html
  <p><a class="button" href="{% url 'cases:child_add' student.pk 'application' %}">Add application</a></p>

  <h2>Documents</h2>
  <table>
    <thead><tr><th>Document</th><th>Format</th><th>For</th><th>State</th><th></th></tr></thead>
    <tbody>
      {% for document in documents %}
        <tr>
          <td>{{ document.document_type.name }}</td>
          <td>{{ document.variant.name }}</td>
          <td>{% if document.application %}{{ document.application.school.name }}{% else %}All schools{% endif %}</td>
          <td>{{ document.state|capfirst }}</td>
          <td><a href="{% url 'documents:detail' document.pk %}">Open</a></td>
        </tr>
      {% empty %}
        <tr><td colspan="5" class="muted">No documents started yet.</td></tr>
      {% endfor %}
    </tbody>
  </table>
  <p>
    <a class="button" href="{% url 'documents:start_school_form' student.pk %}">Start a school form</a>
  </p>
{% endblock %}
```

- [ ] **Step 8: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_document_views.py tests/test_views.py -q
```

Expected: `53 passed`, exit code 0.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `331 passed`, exit code 0. Every test so far.

- [ ] **Step 9: Commit**

```powershell
git add documents portal/urls.py templates/base.html cases tests/test_document_views.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: screens to start, review, approve, generate and download a school form" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 24: Automated end-to-end test: the personal record

One committed test walks the whole path through the screens with a made-up case and a template built in the test: start the form, fail to generate before approval, approve as translator, generate, download both files and read the Word file's text, then change a fact on the case record and see the document go back to entered. It also asserts that every step left an audit row and that no audit row holds a value.

Everything it needs already exists, so this test should pass as soon as it is written. If it fails, the failure is a real defect in Tasks 15 to 23: fix it there, not in the test.

**Files:**
- Test: `tests/test_end_to_end_personal_record.py`

- [ ] **Step 1: Write the test**

Create `tests/test_end_to_end_personal_record.py`:

```python
"""The personal record from start to download, through the screens, with a
made-up case and a template built here."""

import io
import zipfile
from pathlib import Path

import pytest
from django.urls import reverse

from audit.models import AuditLog
from documents import pdf
from documents.models import Document

from .factories import PERSONAL_RECORD_BODY, add_template, make_case, personal_record_variant, staff, translator

pytestmark = pytest.mark.django_db


@pytest.fixture
def fake_libreoffice(monkeypatch):
    def convert(src, outdir):
        made = Path(outdir) / (Path(src).stem + ".pdf")
        made.write_bytes(b"%PDF-1.7 fake")
        return made

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", convert)


def downloaded_text(response, part):
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
        return archive.read(part).decode("utf-8")


def test_personal_record_from_the_case_record_to_the_files(client, tmp_path, fake_libreoffice):
    student = make_case()
    add_template(personal_record_variant(), tmp_path, PERSONAL_RECORD_BODY)
    clerk, checker = staff(), translator()

    # Staff start the form for the application to Edo Cultural Center.
    client.force_login(clerk)
    client.post(
        reverse("documents:start_school_form", args=[student.pk]),
        {"application": student.applications.get().pk, "variant": personal_record_variant().pk},
    )
    document = Document.objects.get()
    detail = reverse("documents:detail", args=[document.pk])
    generate = reverse("documents:generate", args=[document.pk])

    # It cannot be generated before a translator approves it.
    assert b"Only an approved document" in client.post(generate, follow=True).content

    # The translator finds it in the queue and approves it.
    client.force_login(checker)
    assert detail.encode() in client.get(reverse("documents:approval_queue")).content
    client.post(reverse("documents:approve", args=[document.pk]))

    # Staff generate and download both files.
    client.force_login(clerk)
    client.post(generate)
    generated = document.generated_files.get()
    office = client.get(reverse("documents:download", args=[generated.pk, "office"]))
    text = downloaded_text(office, "word/document.xml")
    assert "Name: TEST PERSON ONE" in text
    assert "<w:t>2003</w:t>" in text and "<w:t>05</w:t>" in text and "<w:t>17</w:t>" in text
    assert "男 (Male) / 未婚 (Unmarried) / 1 Test Street, Test Township" in text
    assert text.index("Test High School") < text.index("Test University")
    assert text.index("TEST PERSON TWO") < text.index("TEST PERSON THREE")
    assert "FATHER" in text and "MOTHER" in text and "既婚 (Married)" in text
    assert text.count("<w:tr>") == 3 + 6 and "{{" not in text
    pdf_file = client.get(reverse("documents:download", args=[generated.pk, "pdf"]))
    assert b"".join(pdf_file.streaming_content) == b"%PDF-1.7 fake"
    document.refresh_from_db()
    assert document.state == "generated"

    # A change to a fact the form prints sends it back for approval.
    mother = student.people.get(role="mother")
    client.post(
        reverse("cases:child_edit", args=[student.pk, "person", mother.pk]),
        {"role": "mother", "name_en": "TEST PERSON THREE", "gender": "female",
         "birth_date": "1974-08-23", "marital_status": "married", "occupation": "Nurse",
         "sort_order": 2},
    )
    document.refresh_from_db()
    assert document.state == "entered"
    assert client.get(reverse("documents:download", args=[generated.pk, "office"])).status_code == 404

    # Every step left a row in the history, and no row holds a value.
    actions = set(AuditLog.objects.filter(document=document).values_list("action", "target"))
    assert actions == {
        ("create", "document"), ("view", "document"), ("approve", "document"),
        ("create", "generated_file"), ("view", "generated_file"), ("update", "document"),
    }
    withdrawn = AuditLog.objects.get(document=document, action="update")
    assert withdrawn.detail == "approval withdrawn: person.occupation"
    assert not AuditLog.objects.filter(detail__icontains="TEST PERSON").exists()
```

- [ ] **Step 2: Run it**

```powershell
.venv\Scripts\python -m pytest tests/test_end_to_end_personal_record.py -q
```

Expected: `1 passed`, exit code 0.

- [ ] **Step 3: Commit**

```powershell
git add tests/test_end_to_end_personal_record.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "test: personal record end to end through the screens" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 25: Recipe for the real personal record

The recipe turns `private\edit-src\3.履歴書.docx` into a placeholder template. What it does, by position:

- Above the tables: sets the applicant's runs. The birth date is three separate runs. Sex and marital status each replace the first run of the old wording and blank the rest. Where a value was typed in several runs, the first becomes the placeholder and the others are blanked.
- Education (table 0): keeps row 1 as the repeating row and deletes the data rows after it.
- Japanese study (table 1): one run of the address becomes the placeholder, the rest are blanked.
- Employment (table 2): the name and address cells are empty, so text is inserted into them.
- Family (table 3): keeps rows 0 to 2 as the three-row block for one person and deletes the rows after it.
- Past entries (table 4): keeps row 1, deletes the row after it, and inserts text into the two empty cells.

The recipe below was written when this plan was made, with the file's text visible on the build machine. A worker does not need to see the text to use it. Changing it is different: positions can be read from the structure listing, but only someone who sees the text can tell a label from a value. **Any change to this recipe is user-assisted:** the user looks at the text with `--show-text` and gives the positions to change; the agent edits the JSON.

A committed test checks the recipe against the field list without needing the real file. The real file is then prepared and inspected by hand.

**Files:**
- Create: `documents/recipes/personal-record-edo.json`
- Test: `tests/test_recipes.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_recipes.py`:

```python
"""The committed recipes hold positions and placeholders only. These tests
check them against the field lists without needing the real templates."""

import json
from pathlib import Path

import pytest

from documents.catalogue import PERSONAL_RECORD
from documents.filling.placeholders import find
from documents.filling.values import Values
from documents.formatters import FORMATTERS

RECIPES = Path(__file__).resolve().parent.parent / "documents" / "recipes"
CASES = [
    ("personal-record-edo.json", PERSONAL_RECORD),
]


def load(name):
    return json.loads((RECIPES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name, entry", CASES)
def test_every_placeholder_in_the_recipe_names_a_field(name, entry):
    values = Values(entry["field_list"], {}, {})
    recipe = load(name)

    assert len(recipe["source_sha256"]) == 64
    for operation in recipe["operations"]:
        for placeholder in find(operation.get("text", "")):
            type_ = values.type_of(placeholder)
            assert type_ is not None, placeholder.raw
            if type_ == "date":
                assert placeholder.formatter in FORMATTERS, placeholder.raw


@pytest.mark.parametrize("name, entry", CASES)
def test_the_recipe_prints_every_required_field(name, entry):
    printed = set()
    for operation in load(name)["operations"]:
        printed |= {p.group or p.name for p in find(operation.get("text", ""))}

    required = {f["name"] for f in entry["field_list"] if f.get("required") or f.get("repeat")}
    assert required <= printed
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_recipes.py -q
```

Expected: FAIL, with `FileNotFoundError` for `personal-record-edo.json`.

- [ ] **Step 3: Write the recipe**

The committed file has two operations that this listing lacks: text 13 is blanked, so the name starts right after its label, and `start_page` on text 146 puts page 2 on a new page.

Create `documents/recipes/personal-record-edo.json`:

```json
{
 "source_sha256": "4907bacf436cd5d90a59c1e47ba3fd942cb19673382a1be2ac287a8991f5c44b",
 "operations": [
  {"op": "set_text", "part": "word/document.xml", "index": 14, "text": "{{applicant_name}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 27, "text": "{{applicant_birth_date|year}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 30, "text": "{{applicant_birth_date|month2}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 32, "text": " {{applicant_birth_date|day2}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 40, "text": "{{applicant_sex}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 41, "text": "  "},
  {"op": "set_text", "part": "word/document.xml", "index": 47, "text": "　{{applicant_marital}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 48, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 49, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 70, "text": "{{applicant_address}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 71, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 72, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 73, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 74, "text": ""},
  {"op": "delete_rows", "part": "word/document.xml", "table": 0, "rows": [2, 3, 4]},
  {"op": "set_text", "part": "word/document.xml", "index": 92, "text": "{{education.place_name}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 93, "text": "{{education.address}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 94, "text": "{{education.start_date|year}} / Y {{education.start_date|month2}}/M"},
  {"op": "set_text", "part": "word/document.xml", "index": 95, "text": "{{education.end_text}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 122, "text": "{{japanese_study.place_name}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 123, "text": "{{japanese_study.address}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 124, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 125, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 126, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 127, "text": ""},
  {"op": "set_text", "part": "word/document.xml", "index": 128, "text": "{{japanese_study.start_date|year}} / Y {{japanese_study.start_date|month2}}/M"},
  {"op": "set_text", "part": "word/document.xml", "index": 129, "text": "{{japanese_study.end_text}}"},
  {"op": "insert_cell_text", "part": "word/document.xml", "table": 2, "row": 1, "cell": 0, "text": "{{employment.place_name}}"},
  {"op": "insert_cell_text", "part": "word/document.xml", "table": 2, "row": 1, "cell": 1, "text": "{{employment.address}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 144, "text": "{{employment.start_date|year}} / Y {{employment.start_date|month2}}/M"},
  {"op": "set_text", "part": "word/document.xml", "index": 145, "text": "{{employment.end_text}}"},
  {"op": "delete_rows", "part": "word/document.xml", "table": 3, "rows": [3, 4, 5, 6, 7, 8]},
  {"op": "set_text", "part": "word/document.xml", "index": 156, "text": "{{family.name_en}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 159, "text": "{{family.relationship}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 162, "text": "{{family.birth_date|year}}/"},
  {"op": "set_text", "part": "word/document.xml", "index": 163, "text": "Y  {{family.birth_date|month2}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 164, "text": "/M   {{family.birth_date|day2}}/D"},
  {"op": "set_text", "part": "word/document.xml", "index": 167, "text": "{{family.address}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 170, "text": "{{family.occupation}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 173, "text": "　{{family.marital_label}}"},
  {"op": "set_text", "part": "word/document.xml", "index": 174, "text": ""},
  {"op": "delete_rows", "part": "word/document.xml", "table": 4, "rows": [2]},
  {"op": "set_text", "part": "word/document.xml", "index": 235, "text": "{{japan_entries.start_date|year}}/Y {{japan_entries.start_date|month2}}/M {{japan_entries.start_date|day2}}/D"},
  {"op": "set_text", "part": "word/document.xml", "index": 236, "text": "{{japan_entries.end_date|year}}/Y {{japan_entries.end_date|month2}}/M {{japan_entries.end_date|day2}}/D"},
  {"op": "insert_cell_text", "part": "word/document.xml", "table": 4, "row": 1, "cell": 2, "text": "{{japan_entries.note}}"},
  {"op": "insert_cell_text", "part": "word/document.xml", "table": 4, "row": 1, "cell": 3, "text": "{{japan_entries.place_name}}"}
 ]
}
```

Two marital status entries start with a full-width space (U+3000), which the form uses there. Copy the file exactly.

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_recipes.py -q
```

Expected: `2 passed`, exit code 0.

- [ ] **Step 5: Prepare the real template**

An agent may run these two commands. They print placeholder names and structure, no text from the file.

```powershell
New-Item -ItemType Directory -Force private\templates | Out-Null
.venv\Scripts\python manage.py prepare_template "private\edit-src\3.履歴書.docx" documents\recipes\personal-record-edo.json private\templates\personal-record-edo.docx
```

Expected: `Wrote the template with 27 different placeholders:` followed by the list, and nothing about a broken placeholder.

- If the command says `This recipe was written for a different file`, the file under `private\edit-src\` is not the one this recipe was written for. Stop and tell the user. Do not edit the hash to make it pass.
- If it says `This file cannot be used as a template`, it names the part and the reason. Stop and tell the user; the fix is theirs to make in Word.

```powershell
.venv\Scripts\python manage.py inspect_template private\templates\personal-record-edo.docx
```

Check in the structure listing:

- There is no line that starts with `refused:`.
- `part docProps/core.xml` shows 2 text nodes fewer than the same line for the source file (the author and the last editor are blank).
- Every placeholder of the list above appears on a `text` line.

Note for the user the lines `part customXml/item1.xml` and `part docProps/app.xml`: they hold text the recipe does not touch.

- [ ] **Step 6: The user checks the text (the agent waits)**

This step is the user's. The agent does not run these commands and does not open the file. It asks the user to do the following and waits for the answer.

In the user's own terminal:

```powershell
.venv\Scripts\python manage.py inspect_template private\templates\personal-record-edo.docx --show-text
```

The user checks by eye:

1. No text run still holds a person's name, an address, a school or company name, or a date. The only values left should be form wording, the word after "Nationality" and the dash after "Spouse's Name".
2. The file opens in Word without a repair prompt, and File, Info shows no author.
3. Nothing personal is on the lines that start `part ... text:`. Those show, whole, the text of the parts the recipe cannot reach, such as the custom XML part and the remaining document properties.

The user answers "clean", or names what is left **by position only**: for a text run, its number in the listing of the *source* file (`inspect_template "private\edit-src\3.履歴書.docx" --show-text`), because recipe positions refer to the source. The agent then adds a `set_text` operation with an empty text for each position, runs the tests, prepares again and asks the user to check again. For anything outside the text runs, stop: the recipe has no operation for it, and the user decides what to do with the source file.

- [ ] **Step 7: Commit**

```powershell
git add documents/recipes/personal-record-edo.json tests/test_recipes.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: recipe that prepares the personal record template" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 26: Milestone B check and pull request

- [ ] **Step 1: Run every automated check**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `334 passed`, exit code 0.

```powershell
.venv\Scripts\python manage.py check
```

Expected: `System check identified no issues`.

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Expected: `No changes detected`, exit code 0.

```powershell
git ls-files private .env db.sqlite3
git status --short
```

Expected: no output from the first; from the second nothing, or only `?? .claude/`.

- [ ] **Step 2: Walk through the screens by hand, with made-up data**

The user does this walk-through, or watches it: item 1 uploads a file from `private\`. Sign in as in Plan 1 Task 14 Step 3, with a user who is an administrator and a translator. In the admin, give that user a printed name.

1. In the admin, add a template: variant "Personal record (履歴書) (Edo Cultural Center)", file `private\templates\personal-record-edo.docx`. Confirm it is accepted as version 1. Try to upload any `.docx` that is not a template with these placeholders (for example a copy of it with a placeholder changed to `{{shoe_size}}`): confirm the form refuses it.
2. Add a student with made-up people (applicant, father as sponsor, mother, one sibling), two education entries and an application to Edo Cultural Center.
3. On the case record, Documents, start a school form. Confirm the review screen shows the record's values and no blocking check.
4. Remove the sponsor flag on the case record and reload the review screen: a blocking check appears. Put the flag back.
5. Open Approvals, open the document, approve it, generate it. Download the Word file and open it. Locally the screen says the PDF was skipped; that is expected without LibreOffice.
6. Edit the applicant's address on the case record. Confirm the document is back to "Entered", its file is marked out of date, and the audit log has an "approval withdrawn" row for the document.
7. In the admin, Audit logs: confirm a row for each action, and that no row's detail holds a name, address or date.

- [ ] **Step 3: Report, then push and open the pull request when the user says so**

Tell the user, with the command output as evidence: the test count and exit code, whether Step 2 was done, whether the user's check in Task 25 was done and what they answered, and that the work is on `feat/personal-record`, not pushed. Then wait.

Only after the user says to push:

```powershell
git fetch origin
git push -u origin feat/personal-record
gh pr create --base dev --head feat/personal-record --title "Personal record end to end" --body "Milestone B of Plan 2. Adds documents and generated files, the personal record seed and recipe, the values builder, approval rules, out-of-date marking from the case record, four checks, PDF conversion, generation, and the screens to start, review, approve, generate and download a school form.`n`n🤖 Generated with [Claude Code](https://claude.com/claude-code)"
```

Do not merge it. Check the CI result with `gh pr checks` and report it.

**Milestone C starts only after this pull request has been merged into `dev`.** If it has not been merged, stop and ask the user.

---

## Milestone C: the translation flow and the tax certificate

Branch `feat/translation-flow`, one pull request into `dev`. A translation starts from a scan: staff upload it, type the values with the scan beside the fields, the portal converts and checks them, a translator approves, and the Excel file and PDF are generated. The tax certificate (納税証明書) is the first one.

Start the branch only after Milestone B's pull request has been merged into `dev`:

```powershell
git config user.email
git fetch origin
git switch -c feat/translation-flow origin/dev
```

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: the same count as at the end of Milestone B, exit code 0. If `documents/workflow.py` is missing, Milestone B has not been merged: stop and ask the user.

---

### Task 27: Conversions

Spec section 10, "Conversion rules", which run on save. Three are in this plan:

- **Numerals.** Myanmar digits become Western digits in every typed value.
- **Names.** A field marked `"convert": "name"` is written in capitals with single spaces, and one leading honorific (U, Daw, Maung, Mg, Ma, Ko) is removed when a name is left after it. A doubled word such as "Maung Maung" is a name and is kept. Maung, Ma and Ko are also the first word of many real names, so there is one exception: when the typed name, in capitals, is already the name on the case record it is compared with, nothing is removed. `convert_values` takes the record's values for that purpose; Task 30 passes them in.
- **National ID.** A field marked `"convert": "national_id"` is written as `12/ABCDEF(N)123456`. A value that cannot be put in that form is refused with a message, so staff correct it against the scan.

Myanmar-calendar dates and yen amounts are Plan 3.

**Files:**
- Create: `documents/conversions.py`
- Test: `tests/test_conversions.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_conversions.py`:

```python
import pytest

from documents.conversions import convert_values, english_name, national_id, western_numerals

from .office import FIELDS


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("၁၂၃၄၅၆၇၈၉၀", "1234567890"),
        ("၂၀၀၈-2009", "2008-2009"),
        ("no numerals", "no numerals"),
        ("", ""),
    ],
)
def test_myanmar_numerals_become_western(typed, expected):
    assert western_numerals(typed) == expected


@pytest.mark.parametrize(
    "typed, expected",
    [
        ("U Test Person", "TEST PERSON"),
        ("Daw Test Person", "TEST PERSON"),
        ("maung test person", "TEST PERSON"),
        ("Mg Test", "TEST"),
        ("Ma Test Person", "TEST PERSON"),
        ("Ko Test", "TEST"),
        ("U. Test Person", "TEST PERSON"),
        ("  test   person  ", "TEST PERSON"),
        # Names that only start with the same letters are left alone.
        ("Uma Test", "UMA TEST"),
        ("May Test", "MAY TEST"),
        ("Kory Test", "KORY TEST"),
        ("Dawn Test", "DAWN TEST"),
        # A doubled word is a name, not a title.
        ("Maung Maung", "MAUNG MAUNG"),
        ("Ma Ma Lay", "MA MA LAY"),
        ("Ko Ko Gyi", "KO KO GYI"),
        # Only one title is removed, and never the whole name.
        ("U Maung Maung Test", "MAUNG MAUNG TEST"),
        ("Daw Ma Ma Test", "MA MA TEST"),
        ("U", "U"),
        ("Test U", "TEST U"),
        ("", ""),
    ],
)
def test_names_become_capitals_without_the_honorific(typed, expected):
    assert english_name(typed) == expected


@pytest.mark.parametrize(
    "typed",
    [
        "12/TESTAB(N)123456",
        "12/testab(n)123456",
        " 12 / TESTAB ( N ) 123456 ",
        "၁၂/TESTAB(N)၁၂၃၄၅၆",
        "12/TESTAB(နိုင်)123456",
        "12/TESTAB（N）123456",
    ],
)
def test_national_ids_are_written_one_way(typed):
    assert national_id(typed) == "12/TESTAB(N)123456"


def test_a_leading_zero_in_the_region_is_dropped():
    assert national_id("09/TESTAB(E)000001") == "9/TESTAB(E)000001"


@pytest.mark.parametrize(
    "typed", ["123456", "12/TESTAB(N)12345", "12/TESTAB N 123456", "12/မဂဒ(N)123456", "AB/TESTAB(N)123456"]
)
def test_an_id_that_cannot_be_put_in_that_form_is_refused(typed):
    with pytest.raises(ValueError, match="12/ABCDEF"):
        national_id(typed)


CONVERTING = [
    {"name": "taxpayer_name", "label": "Name", "type": "text", "required": True,
     "source": {"kind": "typed"}, "convert": "name"},
    {"name": "taxpayer_id", "label": "ID", "type": "text", "required": True,
     "source": {"kind": "typed"}, "convert": "national_id"},
    {"name": "note", "label": "Note", "type": "text", "required": False, "source": {"kind": "typed"}},
    FIELDS[0],
    FIELDS[4],
]


def test_typed_values_are_converted_by_field():
    raw = {
        "taxpayer_name": "Daw Test Person",
        "taxpayer_id": "၁၂/testab(n)၁၂၃၄၅၆",
        "note": "Daw ၅",
        "years": [{"label": "၂၀၁၀", "income": "၁၂၀၀၀"}, {"label": "", "income": ""}],
    }

    converted, errors = convert_values(CONVERTING, raw)

    assert errors == {}
    assert converted == {
        "taxpayer_name": "TEST PERSON",
        "taxpayer_id": "12/TESTAB(N)123456",
        "note": "Daw 5",
        "years": [{"label": "2010", "income": "12000"}, {"label": "", "income": ""}],
    }


@pytest.mark.parametrize(
    "typed, recorded, expected",
    [
        # The record says the first word is part of this person's name.
        ("Maung Test Person", "MAUNG TEST PERSON", "MAUNG TEST PERSON"),
        ("ma  test person", "Ma Test Person", "MA TEST PERSON"),
        ("Ko Test Person", "KO TEST PERSON", "KO TEST PERSON"),
        # The record has the name without the title, so the title goes.
        ("Maung Test Person", "TEST PERSON", "TEST PERSON"),
        ("U Test Person", "", "TEST PERSON"),
        ("U Test Person", None, "TEST PERSON"),
    ],
)
def test_a_name_that_is_already_the_records_is_kept_whole(typed, recorded, expected):
    converted, errors = convert_values(CONVERTING, {"taxpayer_name": typed}, {"taxpayer_name": recorded})

    assert (converted["taxpayer_name"], errors) == (expected, {})


def test_a_value_that_cannot_be_converted_is_an_error_on_its_field():
    converted, errors = convert_values(CONVERTING, {"taxpayer_id": "123", "taxpayer_name": ""})

    assert list(errors) == ["taxpayer_id"]
    assert converted["taxpayer_name"] == ""


def test_values_the_field_list_does_not_know_are_passed_through_untouched():
    raw = {"shoe_size": "၉", "applicant_name": "u test", "years": "၂၀၁၀"}

    assert convert_values(CONVERTING, raw) == (raw, {})
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_conversions.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.conversions`.

- [ ] **Step 3: Write the implementation**

Create `documents/conversions.py`:

```python
"""Conversion rules applied to typed values before they are saved
(design section 10): numerals, names and national ID numbers."""

import re

from .fieldlist import is_group, is_typed

_MYANMAR_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")
# Titles written before a Myanmar name. They are not part of the name.
HONORIFICS = {"U", "DAW", "MAUNG", "MG", "MA", "KO"}
# How the citizenship class inside an ID number is written in Burmese.
_ID_CLASSES = {"နိုင်": "N", "ဧည့်": "E", "ပြု": "P"}
_NATIONAL_ID = re.compile(r"^(\d{1,2})/([A-Z]+)\(([A-Z])\)(\d{6})$")


def western_numerals(text):
    """Myanmar numerals become Western numerals; everything else is kept."""
    return text.translate(_MYANMAR_DIGITS)


def english_name(text):
    """A name in English capitals, without a leading honorific.

    Only a whole first word is removed, and only when a name is left: UMA
    and MAY keep their letters. A doubled word such as MAUNG MAUNG or
    MA MA LAY is a name, not a title, and is kept."""
    words = text.upper().split()
    if len(words) >= 2:
        first = words[0].rstrip(".")
        if first in HONORIFICS and words[1].rstrip(".") != first:
            words = words[1:]
    return " ".join(words)


def national_id(text):
    """A national ID number in one form: 12/ABCDEF(N)123456.

    Spaces are removed, numerals and the citizenship class are written in
    English. The township letters must already be typed in English."""
    value = western_numerals(text).upper()
    for burmese, english in _ID_CLASSES.items():
        value = value.replace(burmese, english)
    value = re.sub(r"\s+", "", value).replace("（", "(").replace("）", ")")
    match = _NATIONAL_ID.match(value)
    if match is None:
        raise ValueError("Write the ID number like 12/ABCDEF(N)123456, in English letters.")
    region, township, kind, number = match.groups()
    return f"{int(region)}/{township}({kind}){number}"


def _convert(field, value, recorded=None):
    if not isinstance(value, str):
        return value
    value = western_numerals(value)
    if not value.strip():
        return value
    if field.get("convert") == "name":
        whole = " ".join(value.upper().split())
        if isinstance(recorded, str) and whole == " ".join(recorded.upper().split()):
            # Already the name on the case record: a first word such as
            # MAUNG is part of this person's name, so nothing is removed.
            return whole
        return english_name(value)
    if field.get("convert") == "national_id":
        return national_id(value)
    return value


def convert_values(field_list, raw, recorded=None):
    """Apply the rules to typed values. Returns (converted, errors), with
    errors keyed like parse_values does. `recorded` maps a field name to
    the case record's value for the fields that are compared with it."""
    converted, errors = dict(raw), {}
    recorded = recorded or {}
    for field in field_list:
        name = field["name"]
        if not is_typed(field) or name not in raw:
            continue
        if not is_group(field):
            try:
                converted[name] = _convert(field, raw[name], recorded.get(name))
            except ValueError as error:
                errors[name] = str(error)
            continue
        if not isinstance(raw[name], list):
            continue
        inner = {f["name"]: f for f in field["fields"]}
        rows = []
        for number, row in enumerate(raw[name], start=1):
            if not isinstance(row, dict):
                rows.append(row)
                continue
            new = dict(row)
            for key, value in row.items():
                try:
                    new[key] = _convert(inner.get(key, {}), value)
                except ValueError as error:
                    errors[f"{name}.{number}.{key}"] = str(error)
            rows.append(new)
        converted[name] = rows
    return converted, errors
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_conversions.py -q
```

Expected: `45 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/conversions.py tests/test_conversions.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: convert numerals, names and national ID numbers on save" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 28: Scan uploads

A scan is accepted when its first bytes say it is a PDF, a JPEG or a PNG and it is at most 20 MB. The name the browser sent is not trusted and not kept: a scan's file name often contains the person's name. The stored name is random, with the extension that matches the content.

**Files:**
- Create: `documents/uploads.py`
- Test: `tests/test_uploads.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_uploads.py`:

```python
import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from documents.uploads import check_scan, content_type_of

PDF = b"%PDF-1.7\n" + b"0" * 50
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


@pytest.mark.parametrize(
    "content, extension, content_type",
    [(PDF, "pdf", "application/pdf"), (JPEG, "jpg", "image/jpeg"), (PNG, "png", "image/png")],
)
def test_pdf_jpeg_and_png_are_accepted_and_renamed(content, extension, content_type):
    upload = check_scan(SimpleUploadedFile("Test Person tax paper.bin", content))

    name, _, suffix = upload.name.partition(".")
    assert suffix == extension
    assert len(name) == 32 and "Test" not in upload.name
    assert upload.read() == content
    assert content_type_of(upload.name) == content_type


@pytest.mark.parametrize("content", [b"PK\x03\x04 a word file", b"<html>", b""])
def test_other_files_are_refused_whatever_they_are_called(content):
    with pytest.raises(ValidationError, match="not a PDF, a JPEG or a PNG"):
        check_scan(SimpleUploadedFile("scan.pdf", content))


def test_a_file_over_the_limit_is_refused(settings):
    settings.MAX_UPLOAD_BYTES = 40

    with pytest.raises(ValidationError, match="too large"):
        check_scan(SimpleUploadedFile("scan.pdf", PDF))


def test_an_unknown_name_gets_a_safe_content_type():
    assert content_type_of("file.exe") == "application/octet-stream"
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_uploads.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.uploads`.

- [ ] **Step 3: Write the implementation**

Create `documents/uploads.py`:

```python
"""What may be uploaded as a scan: PDF, JPEG or PNG, up to the size limit."""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError

# How each allowed kind of file begins -> (extension, content type)
_KINDS = {
    b"%PDF-": ("pdf", "application/pdf"),
    b"\xff\xd8\xff": ("jpg", "image/jpeg"),
    b"\x89PNG\r\n\x1a\n": ("png", "image/png"),
}
CONTENT_TYPES = {extension: content_type for extension, content_type in _KINDS.values()}


def check_scan(upload):
    """Validate an uploaded scan and rename it.

    The kind is decided by how the file begins, not by its name. The stored
    name is random, because the name staff gave the file may hold a
    person's name. Raises ValidationError."""
    if upload.size > settings.MAX_UPLOAD_BYTES:
        limit = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise ValidationError(f"The file is too large. The limit is {limit} MB.")
    start = upload.read(8)
    upload.seek(0)
    for signature, (extension, _) in _KINDS.items():
        if start.startswith(signature):
            upload.name = f"{uuid.uuid4().hex}.{extension}"
            return upload
    raise ValidationError("This file is not a PDF, a JPEG or a PNG.")


def content_type_of(name):
    return CONTENT_TYPES.get(name.rsplit(".", 1)[-1].lower(), "application/octet-stream")
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_uploads.py -q
```

Expected: `8 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/uploads.py tests/test_uploads.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: accept PDF, JPEG and PNG scans up to 20 MB" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 29: Catalogue seed: the tax certificate

The document type "Tax certificate (納税証明書)" with one variant, "standard", used for every school. Its field list was worked out from the structure of the real workbook: one sheet, 33 shared strings, a table of three tax years whose amounts are plain number cells, and a drawn seal.

| On the sheet | Field |
|---|---|
| Letter number and reference number | `letter_number`, `reference_number` |
| Issue date, printed twice in two forms | `issue_date` |
| Tax office's town and township | `office_town`, `office_township` |
| Business name and its kind in Japanese | `business_name`, `business_kind_ja` |
| Taxpayer's name and national ID | `taxpayer_name`, `taxpayer_national_id`, both compared with the record |
| Three rows: tax year, income, tax paid | Group `years`, exactly 3 rows: `year_from`, `year_to`, `income`, `tax_paid` |
| Officer's name | `officer_name` |
| Seal text | `seal_text` |
| Translator's name, katakana and Latin | Supplied by the portal from the approving translator |

Every field is typed from the scan. `taxpayer_name` is compared with `subject_person.name_en`, `taxpayer_national_id` with `subject_person.national_id` and `business_name` with `subject_business.name`.

**Files:**
- Create: `documents/migrations/0004_seed_tax_certificate.py`
- Modify: `documents/catalogue.py`, `tests/factories.py`
- Test: `tests/test_catalogue.py`

- [ ] **Step 1: Write the failing tests**

In `tests/test_catalogue.py`, replace:

```python
from documents.catalogue import PERSONAL_RECORD
```

with:

```python
from documents.catalogue import PERSONAL_RECORD, TAX_CERTIFICATE
```

In `tests/test_catalogue.py`, replace:

```python
seed = importlib.import_module("documents.migrations.0002_seed_personal_record")
```

with:

```python
seed = importlib.import_module("documents.migrations.0002_seed_personal_record")
tax_seed = importlib.import_module("documents.migrations.0004_seed_tax_certificate")
```

Add to the end of `tests/test_catalogue.py`:

```python
def test_the_tax_certificate_field_list_is_valid():
    assert validate_field_list(TAX_CERTIFICATE["field_list"], TAX_CERTIFICATE["core_fields"]) == []


def test_the_seed_creates_the_standard_tax_certificate():
    variant = Variant.objects.get(document_type__code="tax-certificate")

    assert variant.name == "standard"
    assert variant.school is None
    assert variant.document_type.kind == "translation"
    assert variant.document_type.core_fields == ["taxpayer_name", "taxpayer_national_id", "issue_date"]
    variant.full_clean()


def test_undoing_the_tax_certificate_seed_leaves_another_variant():
    document_type = DocumentType.objects.get(code="tax-certificate")
    other = Variant.objects.create(
        document_type=document_type, name="Test City", field_list=TAX_CERTIFICATE["field_list"]
    )

    tax_seed.remove(apps, None)

    assert list(Variant.objects.filter(document_type__code="tax-certificate")) == [other]
    other.delete()
    tax_seed.remove(apps, None)
    assert not DocumentType.objects.filter(code="tax-certificate").exists()


def test_the_tax_certificate_seed_stops_at_a_type_of_this_code_that_is_not_a_translation():
    tax_seed.remove(apps, None)
    DocumentType.objects.create(code="tax-certificate", name="Made by hand", kind="school_form")

    with pytest.raises(RuntimeError, match="is not a translation"):
        tax_seed.add(apps, None)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue.py -q
```

Expected: FAIL, with `ImportError`: cannot import name `TAX_CERTIFICATE`.

- [ ] **Step 3: Write the field list and the migration**

Add to the end of `documents/catalogue.py`:

```python
def _typed(name, label, type_="text", required=True, compare=None, convert=None):
    field = {
        "name": name,
        "label": label,
        "type": type_,
        "required": required,
        "source": {"kind": "typed"},
    }
    if compare:
        field["source"]["compare"] = compare
    if convert:
        field["convert"] = convert
    return field


TAX_CERTIFICATE = {
    "code": "tax-certificate",
    "name": "Tax certificate (納税証明書)",
    "kind": "translation",
    "core_fields": ["taxpayer_name", "taxpayer_national_id", "issue_date"],
    "variant": "standard",
    "school": None,
    "field_list": [
        _typed("taxpayer_name", "Taxpayer's name", compare="subject_person.name_en", convert="name"),
        _typed(
            "taxpayer_national_id",
            "Taxpayer's national ID number",
            compare="subject_person.national_id",
            convert="national_id",
        ),
        _typed("business_name", "Business name", compare="subject_business.name"),
        _typed("business_kind_ja", "Kind of business (Japanese)"),
        _typed("office_town", "Tax office: town"),
        _typed("office_township", "Tax office: township"),
        _typed("letter_number", "Letter number (short)"),
        _typed("reference_number", "Reference number (full)"),
        _typed("issue_date", "Date of issue", "date"),
        _typed("officer_name", "Officer's name", convert="name"),
        _typed("seal_text", "Text inside the seal (Japanese)"),
        {
            "name": "years",
            "label": "Tax years",
            "repeat": True,
            "min": 3,
            "max": 3,
            "fields": [
                _inner("year_from", "Year from", "integer", required=True),
                _inner("year_to", "Year to", "integer", required=True),
                _inner("income", "Annual income", "integer", required=True),
                _inner("tax_paid", "Tax paid", "integer", required=True),
            ],
        },
    ],
}
```

Create `documents/migrations/0004_seed_tax_certificate.py`:

```python
from django.db import migrations

from documents.catalogue import TAX_CERTIFICATE


def add(apps, schema_editor):
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant = apps.get_model("documents", "Variant")
    document_type, _ = DocumentType.objects.get_or_create(
        code=TAX_CERTIFICATE["code"],
        defaults={
            "name": TAX_CERTIFICATE["name"],
            "kind": TAX_CERTIFICATE["kind"],
            "core_fields": TAX_CERTIFICATE["core_fields"],
        },
    )
    if document_type.kind != TAX_CERTIFICATE["kind"]:
        # Someone made a type with this code by hand, of another kind: its
        # variant would be one the portal's own rules refuse.
        raise RuntimeError(
            f"A document type with the code {TAX_CERTIFICATE['code']} exists and is not a translation."
        )
    Variant.objects.get_or_create(
        document_type=document_type,
        name=TAX_CERTIFICATE["variant"],
        defaults={"field_list": TAX_CERTIFICATE["field_list"]},
    )


def remove(apps, schema_editor):
    # Only the variant this migration seeds is removed. One that already has
    # a document or a template stays, and so does its type.
    Variant = apps.get_model("documents", "Variant")
    DocumentType = apps.get_model("documents", "DocumentType")
    Variant.objects.filter(
        document_type__code=TAX_CERTIFICATE["code"],
        name=TAX_CERTIFICATE["variant"],
        documents__isnull=True,
        templates__isnull=True,
    ).delete()
    DocumentType.objects.filter(code=TAX_CERTIFICATE["code"], variants__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("documents", "0003_document")]
    operations = [migrations.RunPython(add, remove)]
```

- [ ] **Step 4: Add the tax certificate to the test helper**

In `tests/factories.py`, replace:

```python
from cases.models import Application, HistoryEntry, Person, School, Student
```

with:

```python
from cases.models import Application, Business, HistoryEntry, Person, School, Student
```

Add to the end of `tests/factories.py`:

```python
TAX_VALUES = {
    "taxpayer_name": "TEST PERSON TWO",
    "taxpayer_national_id": "12/TESTAB(N)123456",
    "business_name": "Example Company",
    "business_kind_ja": "サンプル業",
    "office_town": "EXAMPLE CITY",
    "office_township": "EXAMPLE WARD",
    "letter_number": "101",
    "reference_number": "TEST/2011(101)",
    "issue_date": "2011-08-20",
    "officer_name": "TEST OFFICER",
    "seal_text": "（捺印あり）",
    "years": [
        {"year_from": 2008, "year_to": 2009, "income": 12000000, "tax_paid": 600000},
        {"year_from": 2009, "year_to": 2010, "income": 13000000, "tax_paid": 650000},
        {"year_from": 2010, "year_to": 2011, "income": 14000000, "tax_paid": 700000},
    ],
}


def tax_certificate_variant():
    return Variant.objects.get(document_type__code="tax-certificate")


def tax_certificate(student, values=None):
    """The sponsor's tax certificate, with a scan uploaded and, when
    `values` is given, already entered."""
    variant = tax_certificate_variant()
    sponsor = student.sponsor
    business = Business.objects.create(person=sponsor, name="Example Company")
    return Document.objects.create(
        student=student, document_type=variant.document_type, variant=variant,
        subject_person=sponsor, subject_business=business,
        scan=SimpleUploadedFile("scan.pdf", b"%PDF-1.7 made up"),
        values=values or {}, status="entered" if values else "uploaded",
    )
```

- [ ] **Step 5: Run the tests to verify they pass**

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python -m pytest tests/test_catalogue.py -q
```

Expected: `12 passed`, exit code 0.

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

Expected: `No changes detected`.

- [ ] **Step 6: Commit**

```powershell
git add documents/catalogue.py documents/migrations/0004_seed_tax_certificate.py tests/factories.py tests/test_catalogue.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: seed the tax certificate" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 30: Saving typed values

`save_values(document, raw)` is the one place typed values are stored. It reads the record's value for every field that is compared with the record and hands those to the conversions, so a name that is already the record's is kept whole. It converts, parses against the field list, and stores only when everything fits. The first save moves a document from uploaded to entered. A save that changes an approved document reopens it (spec section 8); a save that changes nothing leaves the approval alone. It returns the errors by field and the names of the fields that changed, which the view writes to the audit log.

The save and the reopening it causes are kept or undone together, under the row lock the workflow uses. What changed is worked out from the stored row, not from the copy the view loaded. The whole stored object is replaced, so a key that is no longer in the field list goes: the `stored_values` check blocks a document that still has one, and saving again is how staff clear it.

**Files:**
- Create: `documents/entry.py`
- Test: `tests/test_entry.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_entry.py`:

```python
import copy

import pytest

from documents import checks, workflow
from documents.entry import save_values
from documents.models import Document, GeneratedFile

from .factories import TAX_VALUES, add_template, make_case, tax_certificate, translator
from .office import para

pytestmark = pytest.mark.django_db


def typed(**changes):
    """What the entry form sends: every value as text."""
    raw = {key: str(value) for key, value in TAX_VALUES.items() if key != "years"}
    raw["years"] = [{k: str(v) for k, v in row.items()} for row in TAX_VALUES["years"]]
    raw.update(changes)
    return raw


def test_the_first_save_converts_stores_and_moves_to_entered():
    document = tax_certificate(make_case())

    errors, changed = save_values(
        document,
        typed(taxpayer_name="U Test Person Two", taxpayer_national_id="၁၂/testab(n)၁၂၃၄၅၆",
              officer_name="Daw Test Officer"),
    )

    document.refresh_from_db()
    assert errors == {}
    assert document.status == "entered"
    assert document.values == TAX_VALUES
    assert "taxpayer_name" in changed and "years" in changed


def test_a_name_that_begins_with_a_title_word_can_be_entered():
    student = make_case()
    sponsor = student.sponsor
    sponsor.name_en = "Maung Test Person"
    sponsor.save()
    document = tax_certificate(student)

    errors, _ = save_values(document, typed(taxpayer_name="Maung Test Person"))

    document.refresh_from_db()
    assert errors == {}
    assert document.values["taxpayer_name"] == "MAUNG TEST PERSON"
    assert [r.code for r in checks.run(document)] == []


def test_values_that_do_not_fit_are_rejected_and_nothing_is_saved():
    document = tax_certificate(make_case())
    raw = typed(issue_date="20/8/2011", taxpayer_national_id="123")
    raw["years"][1]["income"] = "a lot"

    errors, changed = save_values(document, raw)

    document.refresh_from_db()
    assert set(errors) == {"issue_date", "taxpayer_national_id", "years.2.income"}
    assert changed == []
    assert (document.status, document.values) == ("uploaded", {})


def test_a_half_entered_document_can_be_saved_and_is_blocked_by_the_check():
    document = tax_certificate(make_case())

    errors, _ = save_values(document, typed(officer_name="", seal_text=""))

    assert errors == {}
    missing = [r.field for r in checks.run(document) if r.code == "required_empty"]
    assert missing == ["officer_name", "seal_text"]


def test_changing_an_approved_document_returns_it_to_entered(tmp_path):
    document = tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))
    template = add_template(document.variant, tmp_path, para("{{taxpayer_name}}"))
    workflow.approve(document, translator())
    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")

    errors, changed = save_values(document, typed(letter_number="102"))

    document.refresh_from_db()
    generated.refresh_from_db()
    assert (errors, changed) == ({}, ["letter_number"])
    assert (document.status, document.approved_by) == ("entered", None)
    assert generated.out_of_date is True


def test_saving_an_approved_document_without_changes_keeps_the_approval():
    document = tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))
    workflow.approve(document, translator())

    errors, changed = save_values(document, typed())

    document.refresh_from_db()
    assert (errors, changed) == ({}, [])
    assert document.status == "approved"


@pytest.mark.parametrize(
    "stored",
    [
        dict(TAX_VALUES, old_field="no longer in the field list"),
        dict(TAX_VALUES, years="not a list"),
        ["not an object"],
        dict(TAX_VALUES, years=[dict(TAX_VALUES["years"][0], income=12000000.0), *TAX_VALUES["years"][1:]]),
    ],
)
def test_saving_again_repairs_stored_values_that_do_not_fit(stored):
    document = tax_certificate(make_case(), values=stored)
    assert [r.code for r in checks.run(document)] == ["stored_values"]

    errors, changed = save_values(document, typed())

    document.refresh_from_db()
    assert errors == {} and changed
    assert document.values == TAX_VALUES
    assert checks.run(document) == []


def test_what_changed_is_measured_against_the_stored_row():
    document = tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))
    in_hand = Document.objects.get(pk=document.pk)
    save_values(document, typed(letter_number="102"))
    workflow.approve(document, translator())

    # This copy was loaded before the change and the approval.
    errors, changed = save_values(in_hand, typed(letter_number="101"))

    document.refresh_from_db()
    assert (errors, changed) == ({}, ["letter_number"])
    assert (document.status, document.values["letter_number"]) == ("entered", "101")


def test_the_approval_stands_when_the_new_values_cannot_be_saved(monkeypatch):
    document = tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))
    workflow.approve(document, translator())
    really_save = Document.save

    def save(self, *args, **kwargs):
        # The reopening is saved first, then the values: only the second fails.
        if "values" in kwargs["update_fields"]:
            raise RuntimeError("the save failed")
        really_save(self, *args, **kwargs)

    monkeypatch.setattr(Document, "save", save)
    with pytest.raises(RuntimeError):
        save_values(document, typed(letter_number="102"))

    stored = Document.objects.get(pk=document.pk)
    assert (stored.status, stored.values) == ("approved", TAX_VALUES)
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_entry.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.entry`.

- [ ] **Step 3: Write the implementation**

Create `documents/entry.py`:

```python
"""Save the values staff type for a document."""

import json

from django.db import transaction

from . import paths, workflow
from .conversions import convert_values
from .fieldlist import parse_values
from .models import Document


def _stored_form(value):
    """A value as it is stored. To Python 12 equals 12.0 and 1 equals True,
    but only the first of each fits an integer field."""
    return json.dumps(value, sort_keys=True)


def save_values(document, raw):
    """Convert, validate and store typed values.

    Returns (errors, changed). With errors nothing is saved. `changed` is
    the names of the fields whose stored value changed. A first save moves
    an uploaded document to entered; a change to an approved document
    returns it to entered and flags its generated files."""
    field_list = document.variant.field_list
    recorded = {
        field["name"]: paths.read_scalar(field["source"]["compare"], document)
        for field in field_list
        if field.get("source", {}).get("compare")
    }
    converted, errors = convert_values(field_list, raw, recorded)
    clean, parse_errors = parse_values(field_list, converted)
    errors = {**parse_errors, **errors}
    if errors:
        return errors, []
    with transaction.atomic():
        # The copy in hand may be older than the row: what changed is
        # measured against what is stored now, and the row is held.
        workflow.lock(document)
        document.refresh_from_db(fields=["values"])
        stored = document.values
        before = stored if isinstance(stored, dict) else {}
        # A stored key the field list no longer has counts as a change too.
        changed = sorted(
            name
            for name in clean.keys() | before.keys()
            if _stored_form(clean.get(name)) != _stored_form(before.get(name))
        )
        if changed:
            workflow.reopen(document)
        if _stored_form(stored) != _stored_form(clean) or document.status == Document.Status.UPLOADED:
            document.values = clean
            if document.status == Document.Status.UPLOADED:
                document.status = Document.Status.ENTERED
            document.save(update_fields=["values", "status", "updated_at"])
    return {}, changed
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_entry.py -q
```

Expected: `12 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/entry.py tests/test_entry.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: save typed values with conversion and reopening" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 31: Checks for typed values, and the katakana name

Two more checks join the registry:

- **A typed value differs from the case record** (blocking). For each field with a `compare` path, the typed value is compared with the record. Capitals and spacing are ignored. A national ID on the record is put in the same form first. A name is the same when the two are equal as typed or equal after the name rule has been applied to both, so "U ..." on the record matches the name typed without it, and a name that really begins with Maung matches itself. A record with nothing to compare against also blocks: staff have to fill the case record first.
- **The tax certificate's subject must be the sponsor** of the same case (blocking).

Approving a translation also needs the translator's name in katakana, because the tax certificate prints it. `workflow.approve` refuses without it, and `generate` refuses when it was emptied after the approval. School forms do not need it. A newly generated file prints the name as it is now, not as it was at the approval: that is the owner's decision, and a test records it. The same new test file holds the missing test of the row lock in `workflow.lock`.

`differs_from_record` skips a field that has not been typed yet; the required check already reports it.

**Files:**
- Modify: `documents/checks.py`, `documents/workflow.py`, `documents/generation.py`
- Test: `tests/test_checks_translation.py`, `tests/test_translation_approval.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_checks_translation.py`:

```python
import copy

import pytest
from django.utils import timezone

from cases.models import Person, Student
from documents import checks

from .factories import TAX_VALUES, make_case, personal_record, tax_certificate

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))


def results(document, code):
    return [r for r in checks.run(document) if r.code == code]


def test_a_correct_tax_certificate_has_no_results(document):
    assert checks.run(document) == []


def test_a_typed_name_that_differs_from_the_record_blocks(document):
    document.values["taxpayer_name"] = "TEST PERSON TWOO"

    found = results(document, "differs_from_record")

    assert [(r.level, r.field) for r in found] == [("blocking", "taxpayer_name")]
    assert found[0].message == "Taxpayer's name differs from the case record."


def test_capitals_and_spacing_are_not_a_difference(document):
    document.values["business_name"] = "example   COMPANY"

    assert results(document, "differs_from_record") == []


@pytest.mark.parametrize(
    "recorded, typed, same",
    [
        # The record was typed with the honorific, the translation without.
        ("U Test Person Two", "TEST PERSON TWO", True),
        ("Daw Test Person Two", "TEST PERSON TWO", True),
        # MAUNG is part of the name on the record, and was typed whole.
        ("Maung Test Person", "MAUNG TEST PERSON", True),
        # Typed with the title, recorded without.
        ("Test Person Two", "U TEST PERSON TWO", True),
        ("Maung Test Person", "MAUNG TEST PERSONN", False),
        ("U Test Person Two", "TEST PERSON THREE", False),
    ],
)
def test_names_are_compared_by_the_name_rule(document, recorded, typed, same):
    sponsor = document.subject_person
    sponsor.name_en = recorded
    sponsor.save()
    document.values["taxpayer_name"] = typed

    assert (results(document, "differs_from_record") == []) is same


def test_a_business_name_is_not_a_person_name(document):
    business = document.subject_business
    business.name = "U Example Company"
    business.save()

    assert [r.field for r in results(document, "differs_from_record")] == ["business_name"]


def test_the_record_id_is_compared_in_the_same_form(document):
    sponsor = document.subject_person
    sponsor.national_id = "12 / testab (N) 123456"
    sponsor.save()
    assert results(document, "differs_from_record") == []

    sponsor.national_id = "12/TESTAB(N)654321"
    sponsor.save()
    assert [r.field for r in results(document, "differs_from_record")] == ["taxpayer_national_id"]


def test_a_record_with_no_value_to_compare_blocks(document):
    sponsor = document.subject_person
    sponsor.national_id = ""
    sponsor.save()

    assert [r.field for r in results(document, "differs_from_record")] == ["taxpayer_national_id"]


def test_a_field_not_typed_yet_is_left_to_the_required_check(document):
    document.values["taxpayer_name"] = ""

    assert results(document, "differs_from_record") == []
    assert [r.field for r in results(document, "required_empty")] == ["taxpayer_name"]


def test_the_tax_certificate_must_be_the_sponsors(document):
    assert results(document, "subject_is_sponsor") == []

    document.subject_person = document.student.people.get(role="mother")
    assert [r.level for r in results(document, "subject_is_sponsor")] == ["blocking"]

    document.subject_person = None
    assert len(results(document, "subject_is_sponsor")) == 1


def test_the_sponsor_of_another_case_is_refused(document):
    document.subject_person = Person.objects.create(
        student=Student.objects.create(intake="2027-04"), role="father", name_en="Test Person Two",
        is_sponsor=True, national_id="12/TESTAB(N)123456",
    )

    assert [r.level for r in results(document, "subject_is_sponsor")] == ["blocking"]


def test_other_documents_are_not_asked_about_the_sponsor():
    form = personal_record(make_case())

    assert results(form, "subject_is_sponsor") == []


def test_a_translation_gets_no_passport_or_education_warnings(document):
    document.student.passport_expiry_date = timezone.localdate()
    document.student.save()

    assert results(document, "passport_expiry") == []
```

Create `tests/test_translation_approval.py`:

```python
import copy

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from documents import context, pdf, workflow
from documents.generation import GenerationError, generate

from .factories import TAX_VALUES, add_template, make_case, personal_record, tax_certificate, translator
from .office import para

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return tax_certificate(make_case(), values=copy.deepcopy(TAX_VALUES))


def without_katakana():
    user = translator()
    user.printed_name_kana = " "
    user.save()
    return user


def test_a_translation_needs_the_katakana_name(document):
    with pytest.raises(workflow.WorkflowError, match="katakana"):
        workflow.approve(document, without_katakana())

    document.refresh_from_db()
    assert document.status == "entered"


def test_a_school_form_does_not_need_the_katakana_name():
    form = personal_record(make_case())

    workflow.approve(form, without_katakana())

    assert form.status == "approved"


def test_a_katakana_name_emptied_after_the_approval_stops_generation(document, tmp_path, monkeypatch):
    monkeypatch.setattr(pdf, "available", lambda: False)
    add_template(document.variant, tmp_path, para("{{taxpayer_name}} {{translator_name_kana}}"))
    user = translator()
    workflow.approve(document, user)
    user.printed_name_kana = ""
    user.save()

    with pytest.raises(GenerationError, match="katakana"):
        generate(document, user)
    assert document.generated_files.count() == 0


def test_a_printed_name_corrected_after_the_approval_is_the_one_printed(document):
    user = translator()
    workflow.approve(document, user)
    user.printed_name = "TEST TRANSLATOR CORRECTED"
    user.save()

    document.refresh_from_db()
    assert document.status == "approved"
    assert context.build(document)[0]["translator_name"] == "TEST TRANSLATOR CORRECTED"


def test_the_row_is_locked_while_a_document_is_approved(document):
    user = translator()

    with CaptureQueriesContext(connection) as queries:
        workflow.approve(document, user)

    reads = [q["sql"] for q in queries if q["sql"].startswith("SELECT") and '"documents_document"' in q["sql"]]
    assert len(reads) == 1
    if connection.features.has_select_for_update:
        # PostgreSQL in CI proves the lock; SQLite has no row locks to ask for.
        assert "FOR UPDATE" in reads[0]
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_checks_translation.py tests/test_translation_approval.py -q
```

Expected: FAIL, on assertions: no check reports the difference yet, and nothing asks for the katakana name. The tests of the row lock and of the corrected name pass already: they record what Milestone B built.

- [ ] **Step 3: Write the two checks and the katakana rule**

In `documents/checks.py`, add one import. Replace:

```python
from . import context, paths
from .fieldlist import is_group, is_typed, missing_required, parse_values
```

with:

```python
from . import context, paths
from .conversions import english_name, national_id
from .fieldlist import is_group, is_typed, missing_required, parse_values
```

Add to the end of `documents/checks.py`:

```python
def _squeezed(text):
    return " ".join((text or "").upper().split())


def _same(field, typed, recorded):
    """Whether a typed value and the record's value are the same fact.
    Capitals and spacing do not count as a difference, and neither does
    an honorific in front of a name."""
    if field["type"] != "text":
        return typed == recorded
    if field.get("convert") == "name":
        if _squeezed(typed) == _squeezed(recorded):
            return True
        return english_name(typed) == english_name(recorded or "")
    if field.get("convert") == "national_id":
        try:
            recorded = national_id(recorded or "")
        except ValueError:
            return False
    return _squeezed(typed) == _squeezed(recorded)


@check
def differs_from_record(document, scalars, groups):
    results = []
    for field in document.variant.field_list:
        compare = field.get("source", {}).get("compare")
        typed = scalars.get(field["name"])
        if compare is None or typed in (None, ""):
            continue
        if not _same(field, typed, paths.read_scalar(compare, document)):
            results.append(
                Result(
                    BLOCKING,
                    "differs_from_record",
                    f"{field['label']} differs from the case record.",
                    field["name"],
                )
            )
    return results


# Document types that must be the sponsor's own paper.
SPONSOR_PAPERS = {"tax-certificate"}


@check
def subject_is_sponsor(document, scalars, groups):
    if document.document_type.code not in SPONSOR_PAPERS:
        return []
    person = document.subject_person
    if person is not None and person.is_sponsor and person.student_id == document.student_id:
        return []
    return [Result(BLOCKING, "subject_is_sponsor", "The tax certificate must be the sponsor's.")]
```

In `documents/workflow.py`, replace:

```python
from .models import Document
```

with:

```python
from .models import Document, DocumentType
```

In `documents/workflow.py`, replace:

```python
            "Your printed name is not set. An administrator adds it in the admin before you approve."
        )
```

with:

```python
            "Your printed name is not set. An administrator adds it in the admin before you approve."
        )
    if document.document_type.kind == DocumentType.Kind.TRANSLATION and not user.printed_name_kana.strip():
        raise WorkflowError(
            "Your printed name in katakana is not set. "
            "An administrator adds it in the admin before you approve a translation."
        )
```

In `documents/generation.py`, replace:

```python
from .models import Document, GeneratedFile
```

with:

```python
from .models import Document, DocumentType, GeneratedFile
```

In `documents/generation.py`, replace:

```python
BAD_FIELD_LIST = "This form's field list is not valid. An administrator has to correct it."
```

with:

```python
NO_KATAKANA_NAME = (
    "The translator who approved this document has no printed name in katakana. "
    "An administrator sets the name on the translator's account."
)
BAD_FIELD_LIST = "This form's field list is not valid. An administrator has to correct it."
```

In `documents/generation.py`, replace:

```python
        raise GenerationError([NO_PRINTED_NAME])
```

with:

```python
        raise GenerationError([NO_PRINTED_NAME])
    if (
        document.document_type.kind == DocumentType.Kind.TRANSLATION
        and not approver.printed_name_kana.strip()
    ):
        raise GenerationError([NO_KATAKANA_NAME])
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_checks_translation.py tests/test_translation_approval.py tests/test_checks.py tests/test_workflow.py tests/test_generation.py -q
```

Expected: `114 passed`, exit code 0.

- [ ] **Step 5: Commit**

```powershell
git add documents/checks.py documents/workflow.py documents/generation.py tests/test_checks_translation.py tests/test_translation_approval.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: check typed values against the case record and the sponsor, and ask for the katakana name" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 32: Screens: start a translation, typed entry and the scan

| URL | View | What |
|---|---|---|
| `students/<id>/documents/translation/` | `StartTranslationView` | Pick the document, whose it is, the business where one is needed, and upload the scan. Creates the document as uploaded and opens the entry screen |
| `documents/<id>/edit/` | `EntryView` | The scan on one side, the fields on the other. Built from the variant's field list: one input per typed field, one table per group |
| `documents/<id>/scan/` | `ScanView` | The scan itself, to signed-in users only, logged |
| `documents/<id>/scan/replace/` | `ReplaceScanView` (POST) | Puts a new scan in place of the old one, under the same type and size rules. Logged. An approved document returns to entered, because its values were approved against the old scan |

The entry form is not a model form: its fields come from JSON. A group's inputs are named `years__1__income`, `years__2__income`. Errors from `save_values` are put back on the input they belong to. The scan is shown in a frame on the same page, which Django forbids by default; `ScanView` alone allows framing by the portal's own pages.

Four more rules, taken from how Milestone B's screens were built:

- **The scan is part of what a translator approves.** The digest behind the Approve button covers the scan's stored name, so a scan replaced after the review screen was opened refuses the approval.
- **The entry screen opens on values that do not fit.** It shows what it can read and leaves the rest empty, because saving is how such a document is repaired. When the variant's field list itself is not valid there is no form to build, so staff are sent to the review screen with the reason.
- **A scan is a personal document.** It is opened before its row is written to the audit log, a missing file is "not found", and no browser or proxy keeps it.
- **A wrong start is refused at once.** This plan has no screen to change whose document it is or to delete it, and a student has one of each. So the form refuses a tax certificate that is not the sponsor's, and a document that is compared with a business when no business is chosen.
- **A scan is stored before its row is saved.** When the row is not saved after all, the file is taken out of storage again. Two requests that start the same translation at once give one document and one message.

Not in this plan: changing whose document it is after it was started, and deleting a document. Both are listed for Plan 3.

**Files:**
- Create: `documents/translation_forms.py`, `documents/translation_views.py`, `documents/templates/documents/document_entry.html`
- Modify: `documents/display.py`, `documents/urls.py`, `documents/templates/documents/document_detail.html`, `cases/templates/cases/student_detail.html`
- Test: `tests/test_translation_views.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_translation_views.py`:

```python
import copy
from pathlib import Path

import pytest
from django.conf import settings as portal_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from audit.models import AuditLog
from cases.models import Business
from documents import workflow
from documents.models import Document, Variant
from documents.translation_forms import TranslationStartForm

from .factories import TAX_VALUES, make_case, staff, tax_certificate, tax_certificate_variant, translator
from .test_document_views import CHANGED_SINCE_OPENED, failing_record, seen_on_page

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.7 made up"


@pytest.fixture
def student():
    return make_case()


@pytest.fixture
def signed_in(client):
    client.force_login(staff())
    return client


def start_data(student, scan):
    sponsor = student.sponsor
    business = Business.objects.create(person=sponsor, name="Example Company")
    return {
        "variant": tax_certificate_variant().pk,
        "subject_person": sponsor.pk,
        "subject_business": business.pk,
        "scan": scan,
    }


def stored_scans(student):
    """The names of the files in the student's folder of scans."""
    folder = Path(portal_settings.MEDIA_ROOT) / "scans" / str(student.pk)
    return sorted(path.name for path in folder.rglob("*") if path.is_file())


def form_data(**changes):
    """The entry form as a browser posts it."""
    data = {key: str(value) for key, value in TAX_VALUES.items() if key != "years"}
    for number, row in enumerate(TAX_VALUES["years"], start=1):
        for key, value in row.items():
            data[f"years__{number}__{key}"] = str(value)
    data.update(changes)
    return data


def test_the_translation_screens_require_sign_in(client, student):
    document = tax_certificate(student)

    for name, args in [("start_translation", [student.pk]), ("edit", [document.pk]), ("scan", [document.pk])]:
        response = client.get(reverse(f"documents:{name}", args=args))
        assert response.status_code == 302
        assert response["Location"].startswith("/accounts/google/login/")


def test_starting_a_translation_stores_the_scan_and_opens_the_entry_screen(signed_in, student):
    start = reverse("documents:start_translation", args=[student.pk])

    response = signed_in.post(start, start_data(student, SimpleUploadedFile("Test Person tax.pdf", PDF)))

    document = Document.objects.get()
    assert response["Location"] == reverse("documents:edit", args=[document.pk])
    assert (document.status, document.application, document.subject_person) == (
        "uploaded", None, student.sponsor,
    )
    assert document.scan.name.startswith(f"scans/{student.pk}/")
    assert document.scan.name.endswith(".pdf") and "Test" not in document.scan.name
    assert document.scan.read() == PDF
    entry = AuditLog.objects.first()
    assert (entry.action, entry.target, entry.document) == ("create", "document", document)


def test_a_scan_of_the_wrong_kind_or_a_second_document_is_refused(signed_in, student):
    start = reverse("documents:start_translation", args=[student.pk])

    wrong = signed_in.post(start, start_data(student, SimpleUploadedFile("scan.pdf", b"PK not a scan")))
    assert b"This file is not a PDF, a JPEG or a PNG." in wrong.content
    assert Document.objects.count() == 0

    tax_certificate(student)
    data = start_data(student, SimpleUploadedFile("scan.pdf", PDF))
    again = signed_in.post(start, data)
    assert b"already has this document" in again.content
    assert Document.objects.count() == 1


def test_a_translation_started_twice_at_the_same_moment_is_a_form_error(signed_in, student, monkeypatch):
    tax_certificate(student)  # the other request's document, saved after this one's check
    really_started = TranslationStartForm.already_started
    answers = iter([False])  # what the check saw, a moment too early

    def already_started(self, variant):
        return next(answers, really_started(self, variant))

    monkeypatch.setattr(TranslationStartForm, "already_started", already_started)
    before = stored_scans(student)

    response = signed_in.post(
        reverse("documents:start_translation", args=[student.pk]),
        start_data(student, SimpleUploadedFile("scan.pdf", PDF)),
    )

    assert response.status_code == 200
    assert b"already has this document" in response.content
    assert Document.objects.count() == 1
    assert stored_scans(student) == before


def test_no_scan_is_kept_when_its_audit_row_fails(signed_in, student, monkeypatch):
    monkeypatch.setattr("documents.views.record", failing_record)

    with pytest.raises(RuntimeError):
        signed_in.post(
            reverse("documents:start_translation", args=[student.pk]),
            start_data(student, SimpleUploadedFile("scan.pdf", PDF)),
        )

    assert Document.objects.count() == 0
    assert stored_scans(student) == []


def test_a_tax_certificate_cannot_start_without_a_business(signed_in, student):
    data = start_data(student, SimpleUploadedFile("scan.pdf", PDF))
    data["subject_business"] = ""

    response = signed_in.post(reverse("documents:start_translation", args=[student.pk]), data)

    assert b"Choose the business" in response.content
    assert Document.objects.count() == 0


def test_a_tax_certificate_cannot_start_for_someone_who_is_not_the_sponsor(signed_in, student):
    mother = student.people.get(role="mother")
    data = start_data(student, SimpleUploadedFile("scan.pdf", PDF))
    data["subject_person"] = mother.pk
    data["subject_business"] = Business.objects.create(person=mother, name="Example Shop").pk

    response = signed_in.post(reverse("documents:start_translation", args=[student.pk]), data)

    assert b"This document must be the sponsor" in response.content
    assert Document.objects.count() == 0


def test_a_translation_with_a_field_list_that_is_not_valid_cannot_start(signed_in, student):
    Variant.objects.filter(pk=tax_certificate_variant().pk).update(field_list=[{"name": "Bad Name"}])

    response = signed_in.post(
        reverse("documents:start_translation", args=[student.pk]),
        start_data(student, SimpleUploadedFile("scan.pdf", PDF)),
    )

    assert b"field list is not valid" in response.content
    assert Document.objects.count() == 0


def test_a_business_of_another_person_is_refused(signed_in, student):
    data = start_data(student, SimpleUploadedFile("scan.pdf", PDF))
    data["subject_person"] = student.people.get(role="mother").pk

    response = signed_in.post(reverse("documents:start_translation", args=[student.pk]), data)

    assert b"belongs to a different person" in response.content
    assert Document.objects.count() == 0


def test_the_entry_screen_shows_the_fields_beside_the_scan(signed_in, student):
    document = tax_certificate(student)

    response = signed_in.get(reverse("documents:edit", args=[document.pk]))

    assert response.status_code == 200
    assert b'name="taxpayer_name"' in response.content
    assert b'name="years__3__tax_paid"' in response.content
    assert b'name="years__4__tax_paid"' not in response.content
    assert f'<iframe src="{reverse("documents:scan", args=[document.pk])}"'.encode() in response.content
    assert AuditLog.objects.filter(action="view", target="document", document=document).exists()


def test_saving_converts_the_values_and_logs_field_names_only(signed_in, student):
    document = tax_certificate(student)

    response = signed_in.post(
        reverse("documents:edit", args=[document.pk]),
        form_data(taxpayer_name="U Test Person Two", years__1__income="၁၂၀၀၀၀၀၀"),
    )

    document.refresh_from_db()
    assert response["Location"] == reverse("documents:detail", args=[document.pk])
    assert document.status == "entered"
    assert document.values == TAX_VALUES
    entry = AuditLog.objects.filter(action="update", document=document).get()
    assert "taxpayer_name" in entry.detail and "years" in entry.detail
    assert "TEST PERSON" not in entry.detail


def test_a_value_that_does_not_fit_is_shown_on_its_field_and_nothing_is_saved(signed_in, student):
    document = tax_certificate(student)

    response = signed_in.post(
        reverse("documents:edit", args=[document.pk]),
        form_data(taxpayer_national_id="123", years__2__income="a lot"),
    )

    document.refresh_from_db()
    assert response.status_code == 200
    assert b"Write the ID number like" in response.content
    assert b"Enter a whole number." in response.content
    assert b'value="a lot"' in response.content
    assert (document.status, document.values) == ("uploaded", {})


@pytest.mark.parametrize(
    "stored",
    [
        ["not an object"],
        dict(TAX_VALUES, years="not a list", letter_number={"a": 1}),
        dict(TAX_VALUES, years=["not a row"], old_field="x"),
    ],
)
def test_the_entry_screen_opens_on_stored_values_that_do_not_fit_and_repairs_them(signed_in, student, stored):
    document = tax_certificate(student, values=stored)
    edit = reverse("documents:edit", args=[document.pk])

    response = signed_in.get(edit)
    assert response.status_code == 200
    assert b"do not fit its field list" in response.content

    signed_in.post(edit, form_data())
    document.refresh_from_db()
    assert document.values == TAX_VALUES


def test_a_field_list_that_is_not_valid_sends_staff_to_the_review_screen(signed_in, student):
    document = tax_certificate(student)
    Variant.objects.filter(pk=document.variant_id).update(field_list=[{"name": "Bad Name"}])
    edit = reverse("documents:edit", args=[document.pk])

    for response in (signed_in.get(edit, follow=True), signed_in.post(edit, form_data(), follow=True)):
        assert response.redirect_chain[0][0] == reverse("documents:detail", args=[document.pk])
        assert b"field list is not valid" in response.content


def test_a_document_deleted_meanwhile_is_not_found(signed_in, student, monkeypatch):
    document = tax_certificate(student)

    def deleted_meanwhile(document):
        raise Document.DoesNotExist("made up: deleted between the page and the action")

    monkeypatch.setattr(workflow, "lock", deleted_meanwhile)

    edit = signed_in.post(reverse("documents:edit", args=[document.pk]), form_data())
    replace = signed_in.post(
        reverse("documents:replace_scan", args=[document.pk]), {"scan": SimpleUploadedFile("scan.pdf", PDF)}
    )
    assert (edit.status_code, replace.status_code) == (404, 404)
    assert len(stored_scans(student)) == 1


def test_the_review_screen_shows_typed_values_checks_and_the_way_back_to_entry(signed_in, student):
    values = copy.deepcopy(TAX_VALUES)
    values["taxpayer_name"] = "SOMEBODY ELSE"
    document = tax_certificate(student, values=values)

    response = signed_in.get(reverse("documents:detail", args=[document.pk]))

    assert b"SOMEBODY ELSE" in response.content
    assert "Taxpayer&#x27;s name differs from the case record.".encode() in response.content
    assert reverse("documents:edit", args=[document.pk]).encode() in response.content
    assert reverse("documents:scan", args=[document.pk]).encode() in response.content


def test_editing_an_approved_translation_returns_it_to_entered(signed_in, student):
    document = tax_certificate(student, values=copy.deepcopy(TAX_VALUES))
    workflow.approve(document, translator())

    signed_in.post(reverse("documents:edit", args=[document.pk]), form_data(letter_number="102"))

    document.refresh_from_db()
    assert document.status == "entered"


def test_the_scan_is_served_inline_to_signed_in_users_and_logged(signed_in, student):
    document = tax_certificate(student)

    response = signed_in.get(reverse("documents:scan", args=[document.pk]))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["X-Frame-Options"] == "SAMEORIGIN"
    assert "attachment" not in response.get("Content-Disposition", "")
    assert response["Cache-Control"] == "private, no-store"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert b"".join(response.streaming_content) == PDF
    entry = AuditLog.objects.first()
    assert (entry.action, entry.target, entry.document) == ("view", "scan", document)


def test_a_scan_that_is_not_in_storage_is_not_found_and_not_logged(signed_in, student):
    document = tax_certificate(student)
    document.scan.storage.delete(document.scan.name)

    response = signed_in.get(reverse("documents:scan", args=[document.pk]))

    assert response.status_code == 404
    assert not AuditLog.objects.exists()


def test_a_school_form_has_no_entry_screen_and_no_scan(signed_in, student):
    from .factories import personal_record

    form = personal_record(student)

    assert signed_in.get(reverse("documents:edit", args=[form.pk])).status_code == 404
    assert signed_in.get(reverse("documents:scan", args=[form.pk])).status_code == 404


JPEG = b"\xff\xd8\xff\xe0 made up"


def test_the_scan_can_be_replaced(signed_in, student):
    document = tax_certificate(student, values=copy.deepcopy(TAX_VALUES))
    workflow.approve(document, translator())
    old_name = document.scan.name
    replace = reverse("documents:replace_scan", args=[document.pk])
    assert replace.encode() in signed_in.get(reverse("documents:edit", args=[document.pk])).content

    response = signed_in.post(replace, {"scan": SimpleUploadedFile("Test Person page 2.jpg", JPEG)})

    document.refresh_from_db()
    assert response["Location"] == reverse("documents:edit", args=[document.pk])
    assert document.scan.name != old_name and document.scan.name.endswith(".jpg")
    assert "Test" not in document.scan.name
    assert document.scan.read() == JPEG
    assert (document.status, document.approved_by, document.values) == ("entered", None, TAX_VALUES)
    entry = AuditLog.objects.filter(document=document, target="scan", action="update").get()
    assert entry.detail == "scan replaced"


def test_a_scan_replaced_after_the_screen_was_opened_refuses_the_approval(client, student):
    document = tax_certificate(student, values=copy.deepcopy(TAX_VALUES))
    client.force_login(translator())
    approve = reverse("documents:approve", args=[document.pk])
    seen = seen_on_page(client, document)
    client.post(
        reverse("documents:replace_scan", args=[document.pk]), {"scan": SimpleUploadedFile("scan.jpg", JPEG)}
    )

    response = client.post(approve, {"seen": seen}, follow=True)

    document.refresh_from_db()
    assert document.status == "entered"
    assert CHANGED_SINCE_OPENED in response.content
    client.post(approve, {"seen": seen_on_page(client, document)})
    document.refresh_from_db()
    assert document.status == "approved"


def test_the_old_scan_stays_when_the_audit_row_of_a_replacement_fails(signed_in, student, monkeypatch):
    document = tax_certificate(student)
    before = stored_scans(student)
    monkeypatch.setattr("documents.views.record", failing_record)

    with pytest.raises(RuntimeError):
        signed_in.post(
            reverse("documents:replace_scan", args=[document.pk]), {"scan": SimpleUploadedFile("scan.jpg", JPEG)}
        )

    document.refresh_from_db()
    assert document.scan.read() == PDF
    assert stored_scans(student) == before


def test_a_replacement_of_the_wrong_kind_or_size_is_refused(signed_in, student, settings):
    document = tax_certificate(student)
    replace = reverse("documents:replace_scan", args=[document.pk])

    response = signed_in.post(replace, {"scan": SimpleUploadedFile("scan.pdf", b"PK not a scan")}, follow=True)
    assert b"This file is not a PDF, a JPEG or a PNG." in response.content

    settings.MAX_UPLOAD_BYTES = 10
    response = signed_in.post(replace, {"scan": SimpleUploadedFile("scan.pdf", PDF)}, follow=True)
    assert b"The file is too large." in response.content

    document.refresh_from_db()
    assert document.scan.read() == PDF
    assert not AuditLog.objects.filter(document=document, target="scan", action="update").exists()


def test_replacing_a_scan_needs_sign_in_and_a_translation(client, signed_in, student):
    from .factories import personal_record

    document = tax_certificate(student)
    form = personal_record(student)

    client.logout()
    response = client.post(reverse("documents:replace_scan", args=[document.pk]), {})
    assert response.status_code == 302 and response["Location"].startswith("/accounts/google/login/")

    client.force_login(translator())
    assert client.post(reverse("documents:replace_scan", args=[form.pk]), {}).status_code == 404
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_translation_views.py -q
```

Expected: FAIL, with `ModuleNotFoundError` for `documents.translation_forms`.

- [ ] **Step 3: Write the forms and the views**

Create `documents/translation_forms.py`:

```python
from django import forms

from cases.models import Business

from .checks import SPONSOR_PAPERS
from .fieldlist import is_group, is_typed, validate_field_list
from .generation import BAD_FIELD_LIST
from .models import Document, DocumentType, Variant
from .uploads import check_scan

ALREADY_STARTED = "This student already has this document."


class TranslationStartForm(forms.Form):
    """Pick the translation, say whose paper it is and upload the scan."""

    variant = forms.ModelChoiceField(queryset=None, label="Document")
    subject_person = forms.ModelChoiceField(queryset=None, label="Whose document is it?")
    subject_business = forms.ModelChoiceField(
        queryset=None, required=False, label="Which business is it about?"
    )
    scan = forms.FileField(label="Scan (PDF, JPEG or PNG)")

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student
        self.fields["variant"].queryset = Variant.objects.filter(
            document_type__kind=DocumentType.Kind.TRANSLATION
        ).select_related("document_type")
        self.fields["subject_person"].queryset = student.people.all()
        self.fields["subject_business"].queryset = Business.objects.filter(person__student=student)

    def clean_scan(self):
        return check_scan(self.cleaned_data["scan"])

    def already_started(self, variant):
        return Document.objects.filter(
            student=self.student, document_type=variant.document_type, application__isnull=True
        ).exists()

    def clean(self):
        cleaned = super().clean()
        variant = cleaned.get("variant")
        person, business = cleaned.get("subject_person"), cleaned.get("subject_business")
        if variant and self.already_started(variant):
            raise forms.ValidationError(ALREADY_STARTED)
        if variant and validate_field_list(variant.field_list, variant.document_type.core_fields):
            raise forms.ValidationError(BAD_FIELD_LIST)
        # Refused here because nothing could correct it after the start.
        if variant and person and variant.document_type.code in SPONSOR_PAPERS and not person.is_sponsor:
            self.add_error(
                "subject_person", "This document must be the sponsor's. The case record says who that is."
            )
        if variant and not business and "subject_business" not in self.errors:
            compared = [field.get("source", {}).get("compare") or "" for field in variant.field_list]
            if any(path.startswith("subject_business.") for path in compared):
                self.add_error("subject_business", "Choose the business this document is about.")
        if person and business and business.person_id != person.pk:
            self.add_error("subject_business", "This business belongs to a different person.")
        return cleaned


class ScanForm(forms.Form):
    """Replace a translation's scan, under the same rules as the first upload."""

    scan = forms.FileField(label="Replace the scan (PDF, JPEG or PNG)")

    def clean_scan(self):
        return check_scan(self.cleaned_data["scan"])


class EntryForm(forms.Form):
    """The typed fields of a field list, as one form.

    Every input is text: the conversion rules and the field list do the
    checking, so Myanmar numerals can be typed. A group shows `max` rows;
    a row inside a group is named like years__2__income. Stored values that
    do not fit the field list are shown where they can be and left empty
    where they cannot: saving this form is how they are repaired."""

    def __init__(self, *args, field_list, values=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.typed = [field for field in field_list if is_typed(field)]
        values = values if isinstance(values, dict) else {}
        for field in self.typed:
            if not is_group(field):
                self._add(field["name"], field, values.get(field["name"]))
                continue
            rows = values.get(field["name"])
            rows = rows if isinstance(rows, list) else []
            for number in range(1, field["max"] + 1):
                row = rows[number - 1] if number <= len(rows) else {}
                row = row if isinstance(row, dict) else {}
                for inner in field["fields"]:
                    self._add(f"{field['name']}__{number}__{inner['name']}", inner, row.get(inner["name"]))

    def _add(self, key, field, initial):
        widget = forms.DateInput(attrs={"type": "date"}) if field["type"] == "date" else None
        self.fields[key] = forms.CharField(
            label=field["label"], required=False, widget=widget,
            initial=initial if isinstance(initial, (str, int, float)) else "",
        )

    def raw(self):
        """The cleaned inputs in the shape the field list describes. Empty
        rows at the end of a group, beyond its `min`, are left out."""
        raw = {}
        for field in self.typed:
            name = field["name"]
            if not is_group(field):
                raw[name] = self.cleaned_data[name]
                continue
            rows = [
                {inner["name"]: self.cleaned_data[f"{name}__{number}__{inner['name']}"]
                 for inner in field["fields"]}
                for number in range(1, field["max"] + 1)
            ]
            while len(rows) > field["min"] and not any(rows[-1].values()):
                rows.pop()
            raw[name] = rows
        return raw

    def add_errors(self, errors):
        """Show errors keyed like "issue_date" or "years.2.income"."""
        for key, message in errors.items():
            name = key.replace(".", "__")
            self.add_error(name if name in self.fields else None, message)

    def scalars(self):
        return [self[field["name"]] for field in self.typed if not is_group(field)]

    def tables(self):
        return [
            {
                "label": field["label"],
                "headers": [inner["label"] for inner in field["fields"]],
                "rows": [
                    [self[f"{field['name']}__{number}__{inner['name']}"] for inner in field["fields"]]
                    for number in range(1, field["max"] + 1)
                ],
            }
            for field in self.typed
            if is_group(field)
        ]
```

Create `documents/translation_views.py`:

```python
import contextlib

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.clickjacking import xframe_options_sameorigin

from audit.models import AuditLog

from . import checks, workflow
from .entry import save_values
from .fieldlist import validate_field_list
from .generation import BAD_FIELD_LIST
from .models import Document, DocumentType
from .translation_forms import ALREADY_STARTED, EntryForm, ScanForm, TranslationStartForm
from .uploads import content_type_of
from .views import StartView, log


@contextlib.contextmanager
def discarding_scan(document):
    """Saving a document writes its new scan to storage at once, before the
    transaction ends. When it fails, no row names that file, so it is taken
    out again. A file that cannot be removed must not hide why it failed."""
    try:
        yield
    except BaseException:
        with contextlib.suppress(Exception):
            document.scan.delete(save=False)
        raise


class StartTranslationView(StartView):
    form_class = TranslationStartForm
    heading = "Start a translation"

    def form_valid(self, form):
        variant = form.cleaned_data["variant"]
        document = Document(
            student=self.student,
            document_type=variant.document_type,
            variant=variant,
            subject_person=form.cleaned_data["subject_person"],
            subject_business=form.cleaned_data["subject_business"],
            scan=form.cleaned_data["scan"],
            status=Document.Status.UPLOADED,
        )
        try:
            with discarding_scan(document), transaction.atomic():
                document.save()
                log(self.request, AuditLog.Action.CREATE, document)
        except IntegrityError:
            # Someone else started the same translation after this form was checked.
            if not form.already_started(variant):
                raise
            form.add_error(None, ALREADY_STARTED)
            return self.form_invalid(form)
        return redirect("documents:edit", pk=document.pk)


class EntryView(LoginRequiredMixin, View):
    """Type a translation's values with the scan beside the fields."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.document = get_object_or_404(
            Document.objects.select_related("student", "document_type", "variant__document_type"),
            pk=kwargs["pk"],
            document_type__kind=DocumentType.Kind.TRANSLATION,
        )
        variant = self.document.variant
        if validate_field_list(variant.field_list, variant.document_type.core_fields):
            # No form can be built from it. The review screen can still open.
            messages.error(request, BAD_FIELD_LIST)
            return redirect("documents:detail", pk=self.document.pk)
        return super().dispatch(request, *args, **kwargs)

    def form(self, data=None):
        return EntryForm(
            data, field_list=self.document.variant.field_list, values=self.document.values
        )

    def show(self, request, form):
        document = self.document
        scan_kind = ""
        if document.scan:
            scan_kind = "pdf" if document.scan.name.lower().endswith(".pdf") else "image"
        return render(
            request,
            "documents/document_entry.html",
            {
                "document": document,
                "student": document.student,
                "form": form,
                "scan_form": ScanForm(),
                "scan_kind": scan_kind,
                "results": checks.run(document),
            },
        )

    def get(self, request, pk):
        log(request, AuditLog.Action.VIEW, self.document)
        return self.show(request, self.form())

    def post(self, request, pk):
        form = self.form(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    errors, changed = save_values(self.document, form.raw())
                    if changed:
                        log(request, AuditLog.Action.UPDATE, self.document, detail=", ".join(changed))
            except Document.DoesNotExist:
                # Deleted between the page and the button.
                raise Http404("No such document") from None
            if not errors:
                return redirect("documents:detail", pk=self.document.pk)
            form.add_errors(errors)
        return self.show(request, form)


@method_decorator(xframe_options_sameorigin, name="dispatch")
class ScanView(LoginRequiredMixin, View):
    """Serve a scan to a signed-in user, inline, so the entry screen can
    show it beside the fields. Each opening is logged."""

    def get(self, request, pk):
        document = get_object_or_404(Document.objects.select_related("student"), pk=pk)
        if not document.scan:
            raise Http404("This document has no scan")
        # Opened before the view is logged: a file that is not in storage is
        # not found, and no row says it was shown.
        try:
            opened = document.scan.open("rb")
        except FileNotFoundError:
            # The error names the place on disk, so it is not passed on.
            raise Http404("No such file") from None
        try:
            log(request, AuditLog.Action.VIEW, document, target="scan")
        except BaseException:
            opened.close()
            raise
        response = FileResponse(opened, content_type=content_type_of(document.scan.name))
        response["X-Content-Type-Options"] = "nosniff"
        # A scan shows a person's details: no browser or proxy keeps it.
        response["Cache-Control"] = "private, no-store"
        return response


class ReplaceScanView(LoginRequiredMixin, View):
    """Put a new scan in place of the old one, for example when the first
    was the wrong page. What was typed stays, but it was typed from the old
    scan: an approved document returns to entered and its files go out of
    date. The old file is left in the media folder."""

    def post(self, request, pk):
        document = get_object_or_404(
            Document.objects.select_related("student"),
            pk=pk,
            document_type__kind=DocumentType.Kind.TRANSLATION,
        )
        form = ScanForm(request.POST, request.FILES)
        if not form.is_valid():
            for message in form.errors.get("scan", []):
                messages.error(request, message)
            return redirect("documents:edit", pk=document.pk)
        # Set before the block below, which on failure removes the scan the
        # document has in hand: that must be the new one, never the old.
        document.scan = form.cleaned_data["scan"]
        try:
            with discarding_scan(document), transaction.atomic():
                workflow.reopen(document)
                document.save(update_fields=["scan", "updated_at"])
                log(request, AuditLog.Action.UPDATE, document, target="scan", detail="scan replaced")
        except Document.DoesNotExist:
            # Deleted between the page and the button.
            raise Http404("No such document") from None
        messages.success(request, "The scan was replaced.")
        return redirect("documents:edit", pk=document.pk)
```

Create `documents/templates/documents/document_entry.html`:

```html
{% extends "base.html" %}
{% block title %}{{ document.document_type.name }}{% endblock %}
{% block content %}
  <p><a href="{% url 'documents:detail' document.pk %}">Back to the document</a></p>
  <h1>{{ document.document_type.name }}</h1>
  <p class="muted">{{ student }} · type what the paper says. Names, numerals and ID numbers are tidied when you save.</p>
  {% if document.status == "approved" %}
    <p class="warning">This document is approved. Changing a value returns it to entered and its files go out of date.</p>
  {% endif %}

  <div style="display: flex; gap: 1.5rem; align-items: flex-start;">
    <div style="flex: 1; min-width: 0; position: sticky; top: 1rem;">
      {% if scan_kind == "pdf" %}
        <iframe src="{% url 'documents:scan' document.pk %}" title="Scan" style="width: 100%; height: 80vh; border: 1px solid #d0d7de;"></iframe>
      {% elif scan_kind == "image" %}
        <img src="{% url 'documents:scan' document.pk %}" alt="Scan" style="max-width: 100%; border: 1px solid #d0d7de;">
      {% else %}
        <p class="muted">No scan was uploaded.</p>
      {% endif %}
      <form method="post" enctype="multipart/form-data" action="{% url 'documents:replace_scan' document.pk %}">
        {% csrf_token %}
        <p>{{ scan_form.scan.label_tag }}{{ scan_form.scan }} <button type="submit">Replace</button></p>
      </form>
    </div>
    <form method="post" style="flex: 1; min-width: 0;">
      {% csrf_token %}
      {{ form.non_field_errors }}
      {% for field in form.scalars %}
        <p>{{ field.label_tag }}{{ field }}{{ field.errors }}</p>
      {% endfor %}
      {% for table in form.tables %}
        <h3>{{ table.label }}</h3>
        <table>
          <thead><tr>{% for header in table.headers %}<th>{{ header }}</th>{% endfor %}</tr></thead>
          <tbody>
            {% for row in table.rows %}
              <tr>{% for field in row %}<td>{{ field }}{{ field.errors }}</td>{% endfor %}</tr>
            {% endfor %}
          </tbody>
        </table>
      {% endfor %}
      <button type="submit">Save</button>
    </form>
  </div>

  <h2>Checks</h2>
  {% if results %}
    <ul>
      {% for result in results %}
        <li class="{{ result.level }}"><strong>{{ result.level|capfirst }}:</strong> {{ result.message }}</li>
      {% endfor %}
    </ul>
  {% else %}
    <p class="muted">No problems found.</p>
  {% endif %}
{% endblock %}
```

- [ ] **Step 4: Cover the scan in the digest, and add the URLs and the links**

In `documents/display.py`, replace:

```python
    """A digest of everything the review screen shows of a document: which
    variant it is, that variant's field list and the values built from the
    record and from what was typed. The screen hands it to the Approve
    button, and an approval is taken only while it is still the same, so a
    translator never approves facts other than the ones they were shown.
```

with:

```python
    """A digest of what a translator approves: which variant it is, that
    variant's field list, the scan, and the values built from the record and
    from what was typed. The screen hands it to the Approve button, and an
    approval is taken only while it is still the same, so a translator never
    approves facts other than the ones they were shown. The check results
    are left out: generating runs the checks again.
```

In `documents/display.py`, replace:

```python
        "variant": document.variant_id,
```

with:

```python
        "variant": document.variant_id,
        # A scan's stored name is random, so a replaced scan has another one.
        "scan": document.scan.name,
```

In `documents/templates/documents/document_detail.html`, replace:

```html
  {% elif not can_approve %}
```

with:

```html
  {% elif readable and not can_approve %}
```

Replace `documents/urls.py` (one import changed, four routes added at the end):

```python
from django.urls import path

from . import translation_views, views

app_name = "documents"

urlpatterns = [
    path(
        "students/<int:student_pk>/documents/school-form/",
        views.StartSchoolFormView.as_view(),
        name="start_school_form",
    ),
    path("documents/<int:pk>/", views.DocumentDetailView.as_view(), name="detail"),
    path("documents/<int:pk>/approve/", views.ApproveView.as_view(), name="approve"),
    path("documents/<int:pk>/send-back/", views.SendBackView.as_view(), name="send_back"),
    path("documents/<int:pk>/generate/", views.GenerateView.as_view(), name="generate"),
    path("files/<int:pk>/<str:kind>/", views.DownloadView.as_view(), name="download"),
    path("approvals/", views.ApprovalQueueView.as_view(), name="approval_queue"),
    path(
        "students/<int:student_pk>/documents/translation/",
        translation_views.StartTranslationView.as_view(),
        name="start_translation",
    ),
    path("documents/<int:pk>/edit/", translation_views.EntryView.as_view(), name="edit"),
    path("documents/<int:pk>/scan/", translation_views.ScanView.as_view(), name="scan"),
    path(
        "documents/<int:pk>/scan/replace/",
        translation_views.ReplaceScanView.as_view(),
        name="replace_scan",
    ),
]
```

In `documents/templates/documents/document_detail.html`, replace:

```html
  <h2>Checks</h2>
```

with:

```html
  {# translations #}
  {% if document.document_type.kind == "translation" %}
    <p>
      <a class="button" href="{% url 'documents:edit' document.pk %}">Type or change the values</a>
      {% if document.scan %}<a class="button" href="{% url 'documents:scan' document.pk %}">Open the scan</a>{% endif %}
    </p>
  {% endif %}
  {# end translations #}

  <h2>Checks</h2>
```

In `cases/templates/cases/student_detail.html`, replace:

```html
    <a class="button" href="{% url 'documents:start_school_form' student.pk %}">Start a school form</a>
```

with:

```html
    <a class="button" href="{% url 'documents:start_school_form' student.pk %}">Start a school form</a>
    {# translations #}
    <a class="button" href="{% url 'documents:start_translation' student.pk %}">Start a translation</a>
    {# end translations #}
```

- [ ] **Step 5: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_translation_views.py tests/test_document_views.py tests/test_views.py -q
```

Expected: `114 passed`, exit code 0.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `894 passed`, exit code 0. Every test so far.

- [ ] **Step 6: Commit**

```powershell
git add documents/translation_forms.py documents/translation_views.py documents/display.py documents/urls.py documents/templates/documents/document_entry.html documents/templates/documents/document_detail.html cases/templates/cases/student_detail.html tests/test_translation_views.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: screens to start a translation, type its values beside the scan and replace the scan" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 33: Recipe for the real tax certificate and the automated end-to-end test

The recipe turns `private\edit-src\7_納税証明書翻訳.xlsx` into a placeholder template. It replaces shared strings (the labels keep their Japanese wording; only the value inside each becomes a placeholder), turns the six amount cells D22 to E24 into number placeholders with `set_cell`, and sets the seal's drawing text. The three year labels in column C and the sentence that lists all three years are built from `year_from` and `year_to`.

Like the personal record's recipe, this one was written when the plan was made, with the text visible on the build machine. Using it needs no sight of the text. **Any change to it is user-assisted:** the user gives the positions, the agent edits the JSON.

The end-to-end test uses a synthetic workbook and walks the screens: upload the scan, type values with Myanmar numerals and an honorific, see a mismatch with the record block generation, correct it, approve, generate, download, and read real number cells out of the Excel file.

**Files:**
- Create: `documents/recipes/tax-certificate.json`
- Modify: `tests/test_recipes.py`
- Test: `tests/test_recipes.py`, `tests/test_end_to_end_tax_certificate.py`

- [ ] **Step 1: Extend the recipe tests**

In `tests/test_recipes.py`, replace:

```python
from documents.catalogue import PERSONAL_RECORD
```

with:

```python
from documents.catalogue import PERSONAL_RECORD, TAX_CERTIFICATE
```

In `tests/test_recipes.py`, replace:

```python
    ("personal-record-edo.json", PERSONAL_RECORD),
```

with:

```python
    ("personal-record-edo.json", PERSONAL_RECORD),
    ("tax-certificate.json", TAX_CERTIFICATE),
```

In `tests/test_recipes.py`, replace:

```python
from documents.filling.placeholders import find
```

with:

```python
from documents.filling.placeholders import find
from documents.filling.recipe import _check
```

Add to the end of `tests/test_recipes.py`:

```python
def test_every_committed_recipe_is_checked_here():
    assert sorted(path.name for path in RECIPES.iterdir()) == sorted(name for name, _ in CASES)


@pytest.mark.parametrize("name, entry", CASES)
def test_the_recipe_holds_positions_and_placeholders_only(name, entry):
    _check(load(name))  # raises RecipeError, as prepare_template would


@pytest.mark.parametrize("name, entry", CASES)
def test_the_recipe_prints_every_required_field_of_a_row(name, entry):
    printed = set()
    for operation in load(name)["operations"]:
        printed |= {(p.group, p.name) for p in find(operation.get("text", "")) if p.group}

    required = {
        (group["name"], inner["name"])
        for group in entry["field_list"] if group.get("repeat")
        for inner in group["fields"] if inner.get("required")
    }
    assert required <= printed
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
.venv\Scripts\python -m pytest tests/test_recipes.py -q
```

Expected: FAIL, with `FileNotFoundError` for `tax-certificate.json`.

- [ ] **Step 3: Write the recipe**

Create `documents/recipes/tax-certificate.json`:

```json
{
 "source_sha256": "9af43cd5e95efe2c79d9c2f7f58188a430f2a651811d74e17e93a6f008dab57e",
 "operations": [
  {"op": "set_string", "index": 10, "text": "{{translator_name_kana}}"},
  {"op": "set_string", "index": 11, "text": "翻訳者：　　{{translator_name}}　"},
  {"op": "set_string", "index": 18, "text": "{{years.1.year_from}}-{{years.1.year_to}}"},
  {"op": "set_string", "index": 19, "text": "{{years.2.year_from}}-{{years.2.year_to}}"},
  {"op": "set_string", "index": 21, "text": "{{years.3.year_from}}-{{years.3.year_to}}"},
  {"op": "set_string", "index": 22, "text": "{{years.1.year_from}}年-{{years.1.year_to}}年、{{years.2.year_from}}年-{{years.2.year_to}}年、{{years.3.year_from}}年-{{years.3.year_to}}年の賦課年度（３）年間のため、"},
  {"op": "set_string", "index": 23, "text": "紋章番号：{{letter_number}}"},
  {"op": "set_string", "index": 24, "text": "日付：{{issue_date|dmy_slash}}"},
  {"op": "set_string", "index": 25, "text": "{{office_town}}市{{office_township}}郡区"},
  {"op": "set_string", "index": 26, "text": "紋章番号：{{reference_number}}"},
  {"op": "set_string", "index": 27, "text": "日付：{{issue_date|ymd_slash}}"},
  {"op": "set_string", "index": 28, "text": "上記のことについて、“{{business_name}}”という{{business_kind_ja}}より"},
  {"op": "set_string", "index": 29, "text": "{{taxpayer_name}}（国民登録番号：{{taxpayer_national_id}}）は"},
  {"op": "set_string", "index": 30, "text": "{{taxpayer_name}}  の年収と賦課年度により、納付した税金は下記の通りである。"},
  {"op": "set_string", "index": 31, "text": "{{officer_name}}"},
  {"op": "set_string", "index": 32, "text": "{{office_town}}市"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "D22", "text": "{{years.1.income}}"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "D23", "text": "{{years.2.income}}"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "D24", "text": "{{years.3.income}}"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "E22", "text": "{{years.1.tax_paid}}"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "E23", "text": "{{years.2.tax_paid}}"},
  {"op": "set_cell", "sheet": "xl/worksheets/sheet1.xml", "cell": "E24", "text": "{{years.3.tax_paid}}"},
  {"op": "set_drawing_text", "part": "xl/drawings/drawing1.xml", "index": 0, "text": "{{seal_text}}"}
 ]
}
```

- [ ] **Step 4: Run the tests to verify they pass**

```powershell
.venv\Scripts\python -m pytest tests/test_recipes.py -q
```

Expected: `9 passed`, exit code 0.

- [ ] **Step 5: Write the end-to-end test**

Like Task 24, this test should pass as soon as it is written. A failure is a defect in Tasks 27 to 32.

Create `tests/test_end_to_end_tax_certificate.py`:

```python
"""The tax certificate from scan to download, through the screens, with a
made-up case and an Excel template built here."""

import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from cases.models import Business
from documents import pdf
from documents.models import Document, Template

from .factories import TAX_VALUES, make_case, staff, tax_certificate_variant, translator
from .office import make_xlsx
from .test_document_views import seen_on_page
from .test_translation_views import form_data

pytestmark = pytest.mark.django_db

STRINGS = [
    "{{taxpayer_name}}（国民登録番号：{{taxpayer_national_id}}）は",                       # 0
    "上記のことについて、“{{business_name}}”という{{business_kind_ja}}より",               # 1
    "{{office_town}}市{{office_township}}郡区",                                          # 2
    "紋章番号：{{letter_number}}",                                                        # 3
    "日付：{{issue_date|dmy_slash}}",                                                     # 4
    "日付：{{issue_date|ymd_slash}}",                                                     # 5
    "{{years.1.year_from}}-{{years.1.year_to}}",                                         # 6
    "{{years.1.income}}",                                                                # 7
    "{{years.3.tax_paid}}",                                                              # 8
    '<si><t>翻訳者：{{translator_name}}</t><rPh sb="0" eb="3"><t>ホンヤクシャ</t></rPh></si>',  # 9
    "{{translator_name_kana}} {{officer_name}} {{reference_number}}",                    # 10
    # An upload is refused unless every numbered row prints the same fields.
    "{{years.2.year_from}}-{{years.2.year_to}}",                                         # 11
    "{{years.3.year_from}}-{{years.3.year_to}}",                                         # 12
    "{{years.2.income}}",                                                                # 13
    "{{years.3.income}}",                                                                # 14
    "{{years.1.tax_paid}}",                                                              # 15
    "{{years.2.tax_paid}}",                                                              # 16
]
CELLS = {"A1": 0, "A2": 1, "A3": 2, "A4": 3, "A5": 4, "A6": 5, "A7": 6, "B7": 7, "C7": 8,
         "A8": 9, "A9": 10, "B8": "1",
         "A10": 11, "A11": 12, "B10": 13, "B11": 14, "C10": 15, "C11": 16}


def add_tax_template(tmp_path):
    path = make_xlsx(tmp_path / "tax.xlsx", STRINGS, CELLS, drawing="{{seal_text}}")
    template = Template(variant=tax_certificate_variant(), file=SimpleUploadedFile("tax.xlsx", path.read_bytes()))
    template.full_clean()
    template.save()
    return template


def part(response, name):
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
        return archive.read(name).decode("utf-8")


def test_tax_certificate_from_the_scan_to_the_file(client, tmp_path, monkeypatch):
    monkeypatch.setattr(pdf, "available", lambda: False)
    student = make_case()
    sponsor = student.sponsor
    business = Business.objects.create(person=sponsor, name="Example Company")
    add_tax_template(tmp_path)
    clerk, checker = staff(), translator()

    # Staff upload the scan and type what the paper says, with one slip.
    client.force_login(clerk)
    client.post(
        reverse("documents:start_translation", args=[student.pk]),
        {"variant": tax_certificate_variant().pk, "subject_person": sponsor.pk,
         "subject_business": business.pk, "scan": SimpleUploadedFile("scan.png", b"\x89PNG\r\n\x1a\n...")},
    )
    document = Document.objects.get()
    edit = reverse("documents:edit", args=[document.pk])
    generate = reverse("documents:generate", args=[document.pk])
    assert b"<img src=" in client.get(edit).content
    client.post(edit, form_data(taxpayer_name="Daw Test Person Too", taxpayer_national_id="၁၂/testab(n)၁၂၃၄၅၆"))

    # The translator approves it, but the name does not match the record.
    client.force_login(checker)
    client.post(reverse("documents:approve", args=[document.pk]), {"seen": seen_on_page(client, document)})
    blocked = client.post(generate, follow=True)
    assert "Taxpayer&#x27;s name differs from the case record.".encode() in blocked.content
    assert document.generated_files.count() == 0

    # Staff correct it, which needs a new approval, and then it generates.
    client.force_login(clerk)
    client.post(edit, form_data(taxpayer_name="U Test Person Two"))
    document.refresh_from_db()
    assert (document.status, document.values) == ("entered", TAX_VALUES)
    client.force_login(checker)
    client.post(reverse("documents:approve", args=[document.pk]), {"seen": seen_on_page(client, document)})
    client.post(generate)
    generated = document.generated_files.get()

    download = reverse("documents:download", args=[generated.pk, "office"])
    strings = part(client.get(download), "xl/sharedStrings.xml")
    assert "<t>TEST PERSON TWO（国民登録番号：12/TESTAB(N)123456）は</t>" in strings
    assert "<t>上記のことについて、“Example Company”というサンプル業より</t>" in strings
    assert "<t>日付：20/8/2011</t>" in strings and "<t>日付：2011/8/20</t>" in strings
    assert "<t>2008-2009</t>" in strings
    assert "<si><t>翻訳者：TEST TRANSLATOR</t></si>" in strings
    assert "テスト TEST OFFICER TEST/2011(101)" in strings
    assert "{{" not in strings

    sheet = part(client.get(download), "xl/worksheets/sheet1.xml")
    assert '<c r="B7" s="2"><v>12000000</v></c>' in sheet
    assert '<c r="C7" s="2"><v>700000</v></c>' in sheet
    assert '<c r="A7" s="2" t="s"><v>6</v></c>' in sheet
    assert "<a:t>（捺印あり）</a:t>" in part(client.get(download), "xl/drawings/drawing1.xml")
```

```powershell
.venv\Scripts\python -m pytest tests/test_end_to_end_tax_certificate.py -q
```

Expected: `1 passed`, exit code 0.

- [ ] **Step 6: Prepare the real template**

An agent may run these two commands. They print placeholder names and structure, no text from the file.

```powershell
.venv\Scripts\python manage.py prepare_template "private\edit-src\7_納税証明書翻訳.xlsx" documents\recipes\tax-certificate.json private\templates\tax-certificate.xlsx
```

Expected: `Wrote the template with 25 different placeholders:` followed by the list. If it says the recipe was written for a different file, or that the file cannot be used as a template, stop and tell the user.

```powershell
.venv\Scripts\python manage.py inspect_template private\templates\tax-certificate.xlsx
```

Check in the structure listing:

- There is no line that starts with `refused:`, and no `formula` line.
- The only `number` cells left are in column B (the row numbers of the table). D22 to E24 are no longer listed as numbers.
- The one drawing text line shows the placeholder `{{seal_text}}`.
- `part docProps/core.xml` shows at least 2 text nodes fewer than the same line for the source file, and `part xl/workbook.xml` is smaller than in the source (the saved folder path is gone).

Tell the user about the line `sheet 1 name:`. The sheet's name is not default wording, the recipe does not change it, and it is also repeated in `docProps/app.xml`. Only the user can say whether it is a label or a person's name.

- [ ] **Step 7: The user checks the text (the agent waits)**

This step is the user's. The agent does not run this command and does not open the file. In the user's own terminal:

```powershell
.venv\Scripts\python manage.py inspect_template private\templates\tax-certificate.xlsx --show-text
```

The user checks by eye:

1. No shared string holds a person's or business's name, an ID number, a reference number, an amount or a date.
2. The sheet name is form wording, not a name.
3. Nothing personal is on the lines that start `part ... text:` (the remaining document properties).
4. The file opens in Excel without a repair prompt, and File, Info shows no author.

The user answers "clean", or names what is left by position only: a string number or a cell from the listing of the *source* file. The agent then adds a `set_string` or `set_cell` operation, runs the tests, prepares again and asks again. If the sheet name is a person's name, stop: the recipe has no operation for sheet names, and the user decides whether to rename the sheet in the source file (the recipe's hash then changes, by the user's decision) or to ask for an operation to be added.

- [ ] **Step 8: Commit**

```powershell
git add documents/recipes/tax-certificate.json tests/test_recipes.py tests/test_end_to_end_tax_certificate.py
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "feat: tax certificate recipe and end-to-end test" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 34: Private acceptance in Docker, by hand

The automated tests prove the flow with synthetic files and a faked LibreOffice. This task proves the two real templates with the real LibreOffice, and compares the result with the PDFs staff made by hand: `private\reference\personal-record.pdf` and `private\reference\tax-certificate.pdf`.

**Who does what.** The user does this task. It uses real data: the values typed in are those of the reference documents, so the outputs can be compared line by line. An agent may run Step 1's commands up to and including `migrate`, and Step 7's, because they touch no document. Everything in between (signing in, uploading the templates, typing the case, generating, opening and comparing files) is done by the user at their own screen. The agent does not open the reference PDFs, the generated files or anything else under `private\`, and waits for the user to say what they saw. The user reports results by field name, never by value.

Everything stays under `private\acceptance\`, which is git-ignored, and inside a container that is removed afterwards. The port is published on `127.0.0.1` only, so the portal with real data in it is not reachable from the network. Only the result table, which names fields and never values, is committed.

**Files:**
- Create: `docs/superpowers/decisions/2026-12-plan-2-acceptance.md`

- [ ] **Step 1: Build the image and start the portal with a private database and media folder**

```powershell
docker build -t nm-portal:plan2 .
New-Item -ItemType Directory -Force private\acceptance | Out-Null
docker run -d --name nm-plan2 -p 127.0.0.1:8000:8000 -v "${PWD}\private:/app/private" -e DATABASE_URL=sqlite:////app/private/acceptance/db.sqlite3 -e MEDIA_ROOT=/app/private/acceptance/media nm-portal:plan2 python manage.py runserver 0.0.0.0:8000
docker exec nm-plan2 python manage.py migrate
```

Expected: every migration `OK`. The image does not contain `private/` (it is docker-ignored); the folder is mounted, so the database, the uploads and the generated files all land in `private\acceptance\` on the build machine. `runserver` is used instead of the image's default command so that the admin's style sheets are served.

Create a user who is an administrator and a translator. `changepassword` asks at the keyboard, so the user runs it:

```powershell
docker exec nm-plan2 python manage.py invite local.tester@example.test --administrator
docker exec -it nm-plan2 python manage.py changepassword local.tester@example.test
```

Sign in at `http://localhost:8000/admin/`. On that user set the role to Translator and fill in the printed name, in Latin letters and in katakana, as the reference tax certificate prints it.

- [ ] **Step 2: Upload the two prepared templates (user)**

In the admin, Templates, add `private\templates\personal-record-edo-v2.docx` (prepared in Milestone B with the command of Task 25 and this output name, from the committed recipe) to the personal record's Edo variant and `private\templates\tax-certificate.xlsx` to the tax certificate's standard variant. Both must be accepted without a validation message.

- [ ] **Step 3: Enter the reference case and produce the personal record (user)**

1. Add a student and enter the case record from the reference personal record: the applicant, the parents and siblings with one sponsor, every education entry, the Japanese study entry, and an application to Edo Cultural Center.
2. Start the school form. The review screen must show no blocking check.
3. Approve it, generate it, download the Word file and the PDF into `private\acceptance\`.

- [ ] **Step 4: Produce the tax certificate (user)**

1. Add the sponsor's business on the case record.
2. Start a translation: tax certificate, the sponsor, the business, and any scan of the original (a PDF, JPEG or PNG).
3. Type the values from the scan. Type at least one number in Myanmar numerals and the name with its honorific, to see the conversions.
4. Review. If a check says a typed value differs from the record, decide which is right and correct it there.
5. Approve, generate, download the Excel file and the PDF into `private\acceptance\`.

- [ ] **Step 5: Compare with the references (user)**

Open each generated PDF beside its reference. For each document check and note:

- Every value is present, correct and in the right place.
- The page count is the same.
- Dates and numbers are written the same way. In the Excel file, click an income cell: it must be a number, not text.
- Open the Word and Excel files in Microsoft Office: no repair prompt, and the layout matches the reference at least as well as the PDF does.
- Differences in typeface, weight, wrapping and line thickness. Known before this run, from the template test and from a trial conversion while this plan was written: the seal text is not bold and wraps onto two lines; table borders look lighter. Settled in Milestone B, so a difference here is a defect: page 2 of the personal record always starts on a new page, and the applicant's name stays on its line unless it is very long.

A wrong, missing or misplaced value is a defect: stop, fix it in the task that owns the code or the recipe, with a test, and repeat this task. A difference in appearance is recorded and goes to Task 35.

- [ ] **Step 6: Record the result**

Create `docs/superpowers/decisions/2026-12-plan-2-acceptance.md`. The user fills in every cell, or dictates it to the agent. Refer to values by field name only ("the taxpayer's name", "income, year 2"). No name, number, address, amount or date from the documents goes into this file:

```markdown
# Plan 2 acceptance: personal record and tax certificate

Date: (fill in)
Image: `nm-portal:plan2`, built from branch `feat/translation-flow` at commit (fill in)
Templates: prepared with `documents/recipes/personal-record-edo.json` and `documents/recipes/tax-certificate.json`

No personal data is recorded here. Values are referred to by field only.

## Result

| Document | Word or Excel file opens without repair | PDF pages (ours / reference) | Every value correct | Result |
|---|---|---|---|---|
| Personal record | | | | |
| Tax certificate | | | | |

## Differences seen

| Document | Where on the page | Difference | Blocks use? |
|---|---|---|---|
| | | | |

## Layout investigation

| Difference | What was tried | Outcome |
|---|---|---|
| Japanese text in a Gothic face in the Word file | | |
| Seal text weight and wrapping | | |
| Table border weight | | |
| Position of the second page of the personal record | | |

## Not checked
```

- [ ] **Step 7: Stop the container**

```powershell
docker rm -f nm-plan2
```

Leave `private\acceptance\` in place until Task 35 is done. It holds real data: tell the user it is there, and delete it only when the user says to.

- [ ] **Step 8: Commit the record**

```powershell
git add docs/superpowers/decisions/2026-12-plan-2-acceptance.md
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "docs: result of the Plan 2 acceptance run" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

---

### Task 35: Layout differences: a time-boxed investigation

The template test listed layout differences between LibreOffice's output and the hand-made PDFs. This task looks for the cause of each for a limited time and records the outcome. **The time box is half a working day for the whole task.** When it runs out, the outcome of whatever is left is "accepted as is" or "carried to Plan 4", written in the acceptance record. A document with correct values and a slightly different border is usable; this task must not grow.

**Who does what.** Every look inside a file under `private\` in this task is the user's: reading font names, opening a PDF, reading attributes out of a template's XML. The agent proposes what to look at, waits, and works from the user's answers, which are attribute values and yes or no, never document text. The agent's own part is the code: a change to `docker/60-office-fonts.conf`, to the recipe code or to a recipe, each with its tests.

The user works on copies under `private\acceptance\` and changes one thing at a time.

**Files:**
- Modify: `docs/superpowers/decisions/2026-12-plan-2-acceptance.md`
- Possibly modify: `docker/60-office-fonts.conf`, `documents/filling/recipe.py`, `tests/test_recipe.py`

- [ ] **Step 1: Japanese text in a Gothic face in the Word file**

First find out whether the difference still exists. The template test converted `private\templates-src\personal-record.docx`, a small file with no fonts inside. This plan's recipe starts from `private\edit-src\3.履歴書.docx`, which embeds its fonts, and a trial conversion of that file while this plan was written showed the Japanese text in a Mincho face.

The user opens the personal record PDF from Task 34, looks at the document properties, Fonts tab, and says which Japanese face is listed.

- A Mincho face: record "no longer occurs with the template that embeds its fonts" and go on.
- A Gothic face: the document takes its East Asian font from the theme, and LibreOffice falls back to its default CJK font. The user reads the font name the theme asks for (in Word: Design, Fonts, the body font for East Asian text) and tells the agent the name. The agent adds a mapping from that name to `IPAMincho` in `docker/60-office-fonts.conf`, in the same form as the mappings already there. The user rebuilds the image, generates again and compares.

- [ ] **Step 2: Seal text weight and wrapping on the tax certificate**

The agent runs the structure-only `inspect_template` on the source file and on the prepared template and compares the drawing text lines: the same number of text lines in both means the recipe replaced one run with one run.

The user then looks at the seal in Excel, in the source file and in the prepared template, and answers three questions:

- Is the seal text bold in the source, and still bold in the prepared template? If it was bold and no longer is, `set_drawing_text` lost the run's formatting: a defect in `documents/filling/recipe.py`, fixed by the agent with a test in `tests/test_recipe.py`.
- If it is bold in both and the PDF is not: the stand-in font has no bold face for those characters. Record it.
- Does the text fit on one line in Excel? The stand-in font is wider than the original, so the same text needs more room in the PDF. The shape's size in the school's template is not changed without the user deciding to.

- [ ] **Step 3: Table border weight in the personal record**

The user zooms the reference PDF and ours to the same size before judging: thin lines look different at different zoom levels. In Word, the user reads the border width of the tables (Table Design, Borders, line weight) and compares it with what the reference shows. If the width in the file is what the reference shows and LibreOffice simply draws it lighter, record "accepted as is".

- [ ] **Step 4: Position of the second page**

Done in Milestone B by the owner's decision: the recipe puts page 2 on a new page with `start_page`. Record it as "fixed" when the PDFs of Task 34 show page 2 starting with its own heading.

- [ ] **Step 5: Record the outcomes and commit**

The "Layout investigation" table of the acceptance record is filled in with what was tried and the outcome, which may be "fixed", "no longer occurs", "accepted as is" or "carried to Plan 3" or "Plan 4". If code or `docker/60-office-fonts.conf` changed, run the whole test suite, prepare the templates again and have the user repeat the comparison of Task 34 for that document.

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: exit code 0.

```powershell
git add docs/superpowers/decisions/2026-12-plan-2-acceptance.md
git status
git diff --staged
```

Read the status and the diff. Confirm that only the files of this task are staged, that nothing under `private/` is staged, and that no real name, number or date appears anywhere in the diff.

```powershell
git commit -m "docs: outcome of the layout investigation" -m "Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
```

If `docker/60-office-fonts.conf`, `documents/filling/recipe.py` or `tests/test_recipe.py` changed, name each of them in `git add` as well and say so in the commit message.

---

### Task 36: Final check of the whole plan and pull request

- [ ] **Step 1: Run every automated check**

```powershell
.venv\Scripts\python -m pytest -q
```

Expected: `902 passed`, exit code 0.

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
git status --short
```

Expected: no output from the first; from the second nothing, or only `?? .claude/`.

```powershell
git diff origin/dev --stat
```

Read the list. Every file is one this milestone names. No `.docx`, `.xlsx` or `.pdf` is in it: templates and outputs are never committed.

- [ ] **Step 3: Walk through the translation screens by hand, with made-up data**

The user does this walk-through, or watches it: item 1 uploads a file from `private\`. Locally, signed in as in Plan 1 Task 14 Step 3:

1. In the admin, add `private\templates\tax-certificate.xlsx` as the tax certificate's template.
2. On a made-up student with a sponsor and a business, start a translation with any small PDF as the scan.
3. On the entry screen, confirm the scan shows beside the fields. Save with one field empty: it saves, and the review screen shows a blocking check for that field.
4. Type a name that differs from the case record: the review screen blocks. Correct it.
5. As translator, approve and generate. Download the Excel file and confirm the amounts are numbers.
6. Edit one typed value. Confirm the document is back to "Entered" and the file is marked out of date. Approve again, then replace the scan from the entry screen: the document is back to "Entered" again.
7. Sign in as a user who is not a translator: there is no Approvals link, `/approvals/` is refused, and the review screen has no Approve button.
8. In the admin, Audit logs: a row for each action, with field names and never a value.

- [ ] **Step 4: Report, then push and open the pull request when the user says so**

Tell the user, with the command output as evidence:

- The test count and exit code, and the result of `manage.py check` and the migration check.
- The acceptance result for each document, from `docs/superpowers/decisions/2026-12-plan-2-acceptance.md`, and the outcome of each layout item.
- What was not checked. Always include: the CI result until it has been seen, and that local success says nothing about a deployed environment, which does not exist yet.
- That `private\acceptance\` still holds real data and is waiting for the user's word to be deleted.
- Decisions that staff should confirm: the national ID format and the refusal of IDs with Burmese township letters, the honorific rule, the six-month education gap, that amounts take commas between groups of three only, and that out-of-date files cannot be downloaded.
- The points still open in the table "Left open by the reviews of Milestones A and B".

Only after the user says to push:

```powershell
git fetch origin
git push -u origin feat/translation-flow
gh pr create --base dev --head feat/translation-flow --title "Translation flow and the tax certificate" --body "Milestone C of Plan 2. Adds conversions on save, scan uploads, the tax certificate seed and recipe, typed entry beside the scan, the checks against the case record, and the acceptance record for both documents.`n`n🤖 Generated with [Claude Code](https://claude.com/claude-code)"
```

Do not merge it. Check the CI result with `gh pr checks` and report it.

Plan 2 is complete when the three pull requests are merged into `dev` and the acceptance record shows both documents usable. Plan 3 (the remaining document types) starts from there.
