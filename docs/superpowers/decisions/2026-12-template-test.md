# Template test result

Date: 2026-12-18
Status: provisional, tax certificate not yet tested

Two real templates were filled by replacing text inside the file's XML and
converted to PDF with LibreOffice 26.8 in the project's Docker image. Five
values were replaced in each file. The PDFs were compared with the PDFs staff
made by hand from the same templates.

| Check | Personal record (Word) | Graduation certificate (Excel) | Tax certificate (Excel) |
|---|---|---|---|
| All replacements found | Yes, 5 of 5 | Yes, 5 of 5 | Not tested |
| Opens in Office without repair | Yes, by automation (2 pages) | Yes, by automation (1 sheet, 1 shape) | Not tested |
| Page count matches | Yes, 2 | Yes, 1 | Not tested |
| Drawn shapes present | None in this file | Yes, the seal circle and its text | Not tested |
| Japanese font correct | Readable, no empty boxes, but Gothic where the original is Mincho | Yes | Not tested |
| Layout acceptable | Close; see findings 4 and 5 | Close; see finding 6 | Not tested |

"By automation" means Word and Excel opened the filled files through a script
with no error. Nobody has opened them by hand yet.

## Findings

1. Filling changed exactly one part in each file (`word/document.xml`,
   `xl/sharedStrings.xml`). Every other part, including the drawing and the
   printer settings, is byte for byte the same as the original.
2. In the Word file, dates are split across several runs (year, month and day
   are separate pieces of text), so a whole date cannot be found as one piece
   of text. Names and wording were each in one run and were found.
3. The first image had no stand-in for Century and Calibri. LibreOffice fell
   back to a fixed-width font, which wrapped dates and the word
   "Relationship" and made rows taller. Adding Carlito (for Calibri), TeX Gyre
   Schola (for Century) and aliases for the MS Mincho and MS Gothic families
   fixed the wrapping. The Dockerfile now includes these.
4. Word, after the font fix: Japanese text still renders in a Gothic face
   where the hand-made PDF uses Mincho.
5. Word, after the font fix: the second page starts lower on the sheet than
   in the hand-made PDF, and table rows are slightly taller.
6. Excel: the text inside the seal circle wraps onto three lines instead of
   two and is not bold. The circle itself is the right size and place.
7. The Excel file carries phonetic guide text for Japanese words. Replacing a
   Japanese phrase leaves its old phonetic guide behind. It does not print,
   but it is stale data inside the file.
8. Number and date cells in Excel were not tested. They are stored as numbers,
   not text, and need a different method.
9. The hand-made graduation PDF came from a slightly later edit of the
   template (two wordings differ), so it was compared for layout only.

## Decisions

Confirmed by the owner on 2026-12-18. Both stay provisional for the tax
certificate until that template is tested:

- Template-filling method: replace text inside the file's XML. It kept every
  shape and setting and both files open in Office.
- PDF output in the first version: yes, provided findings 4 to 6 are fixed or
  accepted by a school-facing member of staff. Word and Excel output stays
  available as the fallback.
- Follow-ups for Plan 2:
  - Templates get purpose-made placeholders, each typed in one go so it is
    never split across runs. Real sample values are not used as markers.
  - Dates are filled as separate year, month and day placeholders.
  - Decide how number and date cells in Excel are filled, and test it.
  - Remove or rewrite phonetic guide text when a Japanese phrase is replaced.
  - Find why Japanese text in the Word file falls to Gothic, and fix the
    second-page position and the seal text wrapping.
  - Repeat this test on the tax certificate Excel template once the school
    supplies it.
