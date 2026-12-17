# Document portal MVP: design

Date: 2026-12-18
Status: draft for review
Planning board: https://claude.ai/artifact/9pc9cQkMDDc2Kr2X92tjmq

## 1. Purpose

The school prepares application packages for students who want to study at Japanese language schools. Today staff collect documents from each student, retype the same facts into each Japanese school's forms, and rebuild certified Japanese translations of Myanmar documents by hand in Word and Excel.

The portal stores each student's facts once and produces every school's forms and the certified translations from them. The goal of the first version (the MVP) is to remove the retyping and catch contradictions between documents before a package is sent.

## 2. What the sample package showed

One finished student package was examined: 15 source files and 12 finished Japanese documents. The work falls into three kinds.

| Kind | Documents | Manual work today |
|---|---|---|
| School forms | Application form (願書), personal record (履歴書), reason for study (留学理由書) | Typing student and family facts into the school's templates |
| Certified translations | Household list, bank balance certificate, bank statement, passbook, business licence, tax certificate, tax receipts, graduation certificate, university transcripts | Rebuilding the original's layout in Excel, replacing the variable values, adding the translator's certification line |
| Originals only | Photo, passport, Japanese test result, university recommendation | None; passed through as they are |

Three findings shape the design:

- **Translations are templates.** Each document type has a fixed Japanese layout. Only names, numbers, dates and amounts change per student.
- **The same facts repeat.** A person's name, ID number, birth date and address appear in many documents.
- **The finished set contradicted itself.** A family member's birth date, the family address and the sponsor's identity differed between documents in the same package. A system that stores each fact once and checks documents against each other would have caught all of them.

Sources vary in difficulty: bank documents are printed in English, the tax certificate and business licence are typed Burmese, and the household list is handwritten Burmese.

## 3. Decisions

| Topic | Decision |
|---|---|
| Users | Staff and translator only. No student logins. |
| Schools | Several. Each school has its own forms and its own list of required documents. |
| Translations | Done once per student and reused for every school the student applies to. |
| Entry in the first version | Typed entry only. No scan is sent to an AI service. |
| Approval | The translator approves each document before a file is generated. |
| Tax certificate and tax receipts | One format for all townships. |
| Business licence | One format per township. |
| Bank documents | One format per bank. AYA Bank only for now. |
| Document values | Stored as flexible data (JSON) per document, following a field list. |
| Stack | Python and Django, PostgreSQL. |
| Hosting | Django on a container platform. Supabase for the database and file storage. |
| Output format | Word and Excel files always. PDF as well if the template test (section 14, step 1) shows the conversion is faithful; otherwise staff save as PDF from Office. |
| Access | All staff see all students. A history records who opened and changed what. |
| Retention | No automatic deletion of student files. |
| Sign-in | Google Workspace work accounts on the school's own domain; only invited addresses get in. |
| Build method | AI builds; people review and test. |

## 4. Scope

### In the first version

- Sign-in for staff and translator; only translators can approve.
- The case record: student, people, history, bank account, business.
- Schools with their forms and required-document checklists: Edo Cultural Center plus one more school, to prove the multi-school design.
- The document types in section 7.
- The entry screen with the scan beside the fields, the conversion rules (section 10) and about ten consistency checks (section 9).
- Generation to Word and Excel always, and to PDF as well if the template test passes.
- School, checklist and template maintenance through Django's built-in admin, not custom screens.

### Left out for now

- AI reading of scans. The slot for it exists but stays empty.
- Student logins and uploads.
- A screen for staff to design field lists. The developer sets these up.
- Dashboards beyond a student list with document statuses.
- Translation of the reason-for-study text. Staff paste in the finished Japanese text.
- Automatic deletion or archiving.

### Definition of done

- From one entered record, the portal reproduces the 12 finished documents of the sample package for Edo Cultural Center, and they match the files staff made by hand.
- For the second school, the portal generates that school's three school forms from the same record and reuses the nine translations unchanged.
- The portal refuses to generate when the record contains the kinds of contradiction found in the manual set.

## 5. Architecture

Two things run: one Django application and one Supabase project.

```
Staff browser
     |
     v
Django application (one Docker image on a container platform)
  - Web screens        entry and review
  - Case record        students, families
  - Rules              conversions and checks
  - Generator          fills Word and Excel templates
  - Schools            forms and checklists
  - Document types     fields and templates
  - Approvals          sign-off and history
  - PDF converter      LibreOffice with Japanese fonts
     |
     v
Supabase
  - PostgreSQL         records, rules, history
  - File storage       scans, templates, generated files (private)
```

How one document moves through it:

1. Staff enter the student once into the case record.
2. Staff upload a scan, which goes to file storage, and type that document's values beside it.
3. The rules convert numerals, dates and names, then check the values against the record and other documents.
4. The translator approves, and the approval is logged.
5. The generator fills the template. If PDF output is in, the converter produces the PDF. The result is saved to file storage.

The AI pre-fill slot is an interface that returns proposed field values for a scan. In the first version it has no implementation; the entry screen works without it.

## 6. Data model

The record is the reference for every shared fact: names, ID numbers, birth dates, addresses and account numbers live in real columns on the person, bank account or business. A document holds what its own piece of paper says. Where a paper repeats a shared fact, staff type it from the scan and the checks compare it with the record (see "Field lists and JSON values" below).

### The case

| Table | Holds | Key fields |
|---|---|---|
| Student | The case itself | intake, status, passport number, passport issue and expiry dates, issuing authority, place of birth, reason-for-study text (Japanese), plan after study, exchange rate (kyat to yen) and its date |
| Person | Everyone in the case, including the student | student, role (self, father, mother, sibling, other), is_sponsor, sort order (set automatically, adjustable by hand), name in English, national ID number, birth date, gender, father's name, ethnicity, religion, occupation, address, phone, marital status, annual income |
| History entry | Schooling, Japanese study, employment, past visits to Japan | student, kind, place name, address, start date, end date |
| Bank account | An account held by a person | person, bank, account number, account type |
| Business | A business run by a person | person, name, address, licence details |

The sponsor is a person with `is_sponsor` set, not a separate record. This prevents the sponsor being typed twice with different details.

### The catalogue

| Table | Holds | Key fields |
|---|---|---|
| School | A Japanese language school | name |
| School requirement | One line of a school's checklist | school, document type, required |
| Document type | What a school asks for | code, name, kind (school form, translation, original only), core field list |
| Variant | A specific format of a document type | document type, name (for example a bank, a township or a school), school (school forms only), field list |
| Template | A Word or Excel file with placeholders | variant, version, file |

- A translation with a single format has one variant called "standard".
- A school form has one variant per school, and that variant carries the school. Each school's form therefore has its own field list and its own template.
- Checklists point at the document type, so adding a new bank, township or school form never changes any other school's requirements.

### The work

| Table | Holds | Key fields |
|---|---|---|
| Application | A student applying to one school | student, school, status |
| Document | One student's instance of a document type | student, document type, variant, application (school forms only), subject person, subject bank account, subject business (each set where the document type needs it), scan file, values (JSON), status, out-of-date flag, approved by, approved at |
| Generated file | Each output produced | document, template and its version, file, created at |

- **Translations** are one document per student and are reused across applications. Their `application` is empty.
- **School forms** are one document per application, so a student applying to two schools has two application forms, each entered, approved and generated separately.
- **Subject references** say whose paper it is: the tax certificate points at the person and business it was issued to, and the bank documents point at the bank account. The checks use these to know which record values to compare.

### Supporting tables

| Table | Holds | Key fields |
|---|---|---|
| User | Staff allowed to sign in (Django's user table) | work email address, role (staff or translator), administrator flag, active |
| Audit log | Who opened, changed or approved what | user, time, action, student, document |
| Glossary term | Fixed Japanese wording | category (office, relationship, occupation, wording), source term, Japanese term |

The invited list is the user table: an administrator creates a user with a work address before that person's first sign-in, and sign-in is refused for any address without an active user.

### Field lists and JSON values

- A variant's **field list** describes the values for that format: field names, types, which are required, and which repeat (for example one row per tax year).
- Each field has a **source**, one of two kinds:
  - **From the record.** The value is read from a named record column at generation time and is not typed. School forms use this for almost every field.
  - **Typed from the scan.** Staff type what the paper says. Such a field may also name a record column to be **compared with**; a difference is a blocking check failure.
- The named record columns are also what links a record change to its documents: when a column changes, every document whose field list reads from it or compares with it is marked out of date.
- The entry screen is drawn from the field list, and saved values are validated against it.
- A document's **values** hold what was entered, as JSON in that shape.
- Each document type also defines **core fields** that every variant must include. The consistency checks read only core fields, so they keep working whichever variant was used.

The database does not enforce the shape of JSON values. The application's validation does, and that validation must have tests.

## 7. Document types in the first version

| Document | Kind | Formats | Filled from |
|---|---|---|---|
| Application form (願書) | School form | One per school | The record |
| Personal record (履歴書) | School form | One per school | The record |
| Reason for study (留学理由書) | School form | One per school | The record, plus pasted Japanese text |
| Household list (親族関係証明書) | Translation | Standard | The record and values typed from the scan |
| Bank balance certificate (預金残高証明書) | Translation | Per bank; AYA only | The record and values typed from the scan |
| Bank statement (出入金明細書) | Translation | Per bank; AYA only | The record and values typed from the scan |
| Passbook (通帳) | Translation | Per bank; AYA only | The record and values typed from the scan |
| Business licence (営業許可書) | Translation | Per township | The record and values typed from the scan |
| Tax certificate (納税証明書) | Translation | Standard | The record and values typed from the scan |
| Tax receipts, 3 years (納税領収書) | Translation | Standard | The record and values typed from the scan |
| Graduation certificate (卒業証明書) | Translation | Standard | The record and values typed from the scan |
| University transcripts (成績証明書) | Translation | Standard | The record and values typed from the scan |
| Photo, passport, Japanese test result, university recommendation | Original only | None | Uploaded and tracked on the checklist; nothing generated |

To add once samples are available: matriculation mark sheet, Myanmar-calendar birth date explanation, fund formation statement (資金形成過程証明書, in Burmese and Japanese).

Assumption to confirm: the reason-for-study form has a separate layout per school.

## 8. Document workflow

Staff see five states. Three are stored on the document; two are worked out.

| State | Meaning | How it is held |
|---|---|---|
| Missing | A school's checklist requires it; nothing uploaded | Worked out: the checklist has a line and no document exists |
| Uploaded | The scan is stored; no values entered | Stored status |
| Entered | Staff have typed the values and the rules have run | Stored status |
| Approved | The translator has compared it with the original and signed off | Stored status |
| Generated | The Japanese file has been produced from the approved values | Worked out: the document is approved and has a generated file that is not out of date |

Because "generated" is worked out from the document, a translation generated once shows as generated on every school's checklist.

Rules:

- Only a translator can move a document to approved. The translator can also send it back to entered.
- A translator can do everything staff can. In the first version a translator may approve a document they entered themselves (assumption to confirm, section 17).
- Editing an approved or generated document returns it to entered. Its approval and generated file are marked out of date.
- Changing a shared fact on the record does the same to every document that prints that fact.
- A document cannot be generated unless it is approved and has no blocking check failures.
- School forms skip the upload step, since they come entirely from the record. They still need approval before generation.
- Original-only documents (photo, passport, Japanese test result, university recommendation) have no values, approval or generated file. For them "uploaded" is the final, complete state, and the checklist and progress count treat it as done. The download set includes the uploaded file unchanged.

## 9. Checks

Checks run when values are saved and again before generation.

| Level | Effect |
|---|---|
| Blocking | The file cannot be generated until the problem is fixed |
| Warning | Shown to staff, who can proceed |

Starting examples, to be confirmed and extended by staff to about ten:

| Level | Check |
|---|---|
| Blocking | A person's name, ID number or birth date differs between the record and a document |
| Blocking | The bank account holder is not the sponsor |
| Blocking | A required field is empty |
| Warning | The passport expires within a year |
| Warning | The bank balance certificate is over a month old |
| Warning | The education dates leave a gap |

Staff decide what the checks are, because they know what schools and immigration reject. In the first version each check is code written by the developer from the staff's list, with its own tests. There is no screen for staff to add or edit checks.

## 10. Conversion rules

These come from the developer's proposal and are carried over.

- **Names.** Written in English capitals. Honorifics such as U, Daw and Maung are removed. Staff can correct the spelling.
- **Numerals.** Myanmar numerals are converted to Western numerals.
- **Dates.** Myanmar-calendar dates are converted to Gregorian dates. The original and the converted value are shown together for checking. Each template defines its own date format.
- **National ID numbers.** Written with Western numerals and English letters in a consistent format.
- **Language by field.** Names, dates and ID numbers are output in English. Relationships, occupations and fixed wording are output in Japanese from the glossary.
- **Family ordering.** Father first, mother second, then the remaining members from oldest to youngest. The head of household is not assumed to be the student's father. Staff can reorder by hand when a birth date is missing.
- **Household list.** Table rows grow and shrink with the number of family members while keeping the template's layout, and the result stays on the original single page. The address, the officials' names and the dates on the back are typed by staff.
- **Money.** Totals and sums are calculated by ordinary arithmetic, not by AI. Where a form needs an amount in yen, it is calculated from the single exchange rate and date stored on the student's case.
- **Glossary.** A fixed list of Japanese terms for office names, relationships, occupations and document wording. The translator owns it. Existing renderings of government office names should be reviewed when it is first set up.

## 11. Screens

| Screen | Who | What they do there |
|---|---|---|
| Student list | Staff | Find a student by intake or name, see a progress count of documents, add a student |
| Case record | Staff | Enter the student, family, sponsor, history, bank account and business |
| Checklist | Staff | See, per school applied to, which documents are missing, uploaded, entered, approved or generated |
| Entry and review | Staff | Upload a scan and type its values beside it; see check results |
| Approval queue | Translator | Open each entered document, compare with the scan, approve or send back |
| Generate and download | Staff | Produce the files for one school and download them as a set |
| School setup | Administrator | Maintain each school's forms and required-document list |

The first six follow one student's file in order and are custom screens. School setup is done once per school and, in the first version, is provided by Django's built-in admin.

Who can use the admin (assumption to confirm, section 17):

| Who | Can edit in the admin |
|---|---|
| Administrator (a user with the administrator flag, whatever their role) | Users, schools, checklist lines, variants, templates, glossary |
| Translator | Glossary only |
| Staff | No admin access |

## 12. Security and privacy

The portal holds passports, national ID numbers, bank records and tax records.

- **Sign-in.** Sign in with Google, limited to the school's own Google Workspace domain and, within it, to an invited list of addresses. The portal stores no passwords.
- **Two-step verification.** Enforced for all staff in the Workspace admin settings. This is done by the school, outside the portal.
- **Roles.** Staff and translator. Only translators approve.
- **Access.** All staff see all students.
- **History.** The portal records who opened a student's file and who changed or approved what.
- **Storage.** File storage buckets are private. Files are served to signed-in users only, through the application.
- **Database access.** Only the Django application's database role connects. Supabase's public data API is not used: row-level security is enabled on every table with no public policies, so nothing is readable through it.
- **Retention.** Nothing is deleted automatically.
- **Backups.** Supabase automated backups on a paid plan.
- **Code repository.** No real student files or personal data are committed. Tests use an anonymised copy of a package.
- **Secrets.** Database, storage and Google sign-in credentials come from environment variables and are never stored in source.

## 13. Tech spec

| Area | Choice | Why, or what to watch |
|---|---|---|
| Language and framework | Python with Django | Sign-in, roles and data-entry screens are built in; readable for a junior reviewer |
| Database | PostgreSQL, hosted on Supabase | Shared facts in columns; document values as JSON |
| File storage | Supabase Storage, private buckets | Never on the application's own disk, which is wiped on each deploy |
| Hosting | Container platform, one Docker image, Singapore or Tokyo region | Candidates: Render, Railway, Fly.io. Test access from the office first |
| Template filling | Placeholders replaced inside the existing Word and Excel files | Must keep drawn shapes such as the seal circle. Method confirmed by the template test |
| PDF conversion | LibreOffice with Japanese fonts, inside the same image | Fallback: output Word and Excel and staff save as PDF |
| Field definitions | JSON field list per variant, validated on save | Core fields shared by every variant feed the checks |
| Sign-in and roles | Google Workspace sign-in; roles staff and translator | Limited to the school's domain and an invited list |
| Change history | Log of who opened, changed and approved what | Needed because the translator's name goes on each file |
| Backups | Supabase automated backups | Needs a paid plan; check current pricing |
| AI pre-fill | Interface only | Not in the first version; added later per document type |

Not yet chosen: the specific container platform. It does not affect the design.

## 14. Build order

1. **Template test.** Fill three real templates and convert them to PDF: the personal record (Word), the graduation certificate (Excel) and the tax certificate (Excel, with the drawn seal). The result fixes the template-filling method and decides whether PDF output is in the first version.
2. **Case record and sign-in.** Includes the school and application tables with Edo Cultural Center as the only school, since school forms need them.
3. **One school form end to end.** The personal record, since it exercises family and history data.
4. **One translation end to end.** The tax certificate: upload, entry, checks, approval, generation.
5. **The remaining document types**, one at a time.
6. **Checklists and the second school.** Required-document lists per school, the checklist screen, and the second school's forms.

Each step is reviewed and tested before the next begins.

## 15. Testing

- **Sample package comparison.** An anonymised copy of the sample student's data is entered, and the generated files are compared with the ones staff made by hand. This is the main acceptance test.
- **Rule tests.** Each conversion rule and each check has automated tests, including awkward cases: Myanmar numerals, Myanmar-calendar dates, names with honorifics, missing birth dates.
- **Field list validation tests.** Saved values that do not match a variant's field list are rejected.
- **Staff trial.** One real student is processed in the portal alongside the manual method before the manual method is dropped.

People own three things that tests cannot settle: the translation wording and glossary, the list of checks, and who may access the data.

## 16. From the developer's proposal

The junior developer's requirements document (105 functional requirements) was reviewed and is the basis for several parts of this design.

### Kept

- A person confirms values before they are used in a document.
- Bank account details are entered once for all three bank documents.
- Word and Excel templates that staff can add and replace, with old versions kept and the original template never modified by generation.
- The conversion rules in section 10.
- Township-based templates for the business licence, chosen before generation, with new townships added later.
- A common format for the tax certificate and tax receipts.
- A status per document and a side-by-side comparison of the original and the translation.
- The additional document types listed at the end of section 7.

### Changed

| Proposal | This design | Reason |
|---|---|---|
| OCR is the core, with fixed areas drawn on each scan | Typed entry is the baseline; scan reading is a later, optional pre-fill | Fixed areas fail on photos taken at an angle, and handwritten Burmese reads poorly |
| The same upload, read, verify, fill and generate steps are written out for each document | One shared process, plus a field list per variant | Less to build and test; a new document type needs no new screens |
| Sponsor stored separately from family | One list of people, with one flagged as sponsor | Prevents the same person being typed twice with different details |
| Consistency handled only among bank documents | Checks across all documents and the record | The sample's contradictions were between different kinds of document |
| No concept of a school | Schools with their own forms and checklists | The school works with several Japanese schools |
| AI calculates financial figures | Ordinary arithmetic, with the exchange rate stored | Sums must be exact and repeatable |
| Free editing of a generated document | Edits go back through the values and approval | Keeps the file consistent with the record |
| No sign-in, roles, history or data protection | Section 12 | The data is highly sensitive |
| All requirements equal in priority | Scope and build order in sections 4 and 14 | Allows a first version to be finished and tested |

## 17. Open items

### Questions for staff

- Which second school joins the first version besides Edo Cultural Center?
- Which townships' business licences are handled today?
- How many students per intake, and how many staff will use the portal?
- May an AI service ever read scans that show ID numbers and bank balances? (Needed only when pre-fill is considered.)
- Does the reason-for-study form differ per school?
- May a translator approve a document they entered themselves, or must a second person approve it?
- Who are the administrators, and is the split of admin rights in section 11 right?

### Material to gather

- Three to five more finished student packages, including a high-school graduate and a different sponsor.
- Blank form templates from each school.
- Each school's list of required documents.
- The Word and Excel translation templates staff use today, including the tax certificate as an Excel file for the template test.
- The Japanese glossary: office names, relationships, occupations.
- The ten mistakes staff see most often, for the checks.
- Samples of the three document types not yet seen.
- The school's Google Workspace domain name, needed when sign-in is configured.

## 18. Risks

| Risk | Effect | Response |
|---|---|---|
| Server-side PDF conversion does not match the Excel layouts | Output looks wrong | The template test runs first; fallback is Word and Excel output |
| Template filling drops drawn shapes | Seal marks disappear from translations | Fill by replacing placeholders inside the file; verified in the template test |
| A subtly wrong output goes unnoticed | A wrong date or value reaches a school | Sample package comparison, rule tests, translator approval |
| Reviewer cannot follow the generated code | Review becomes a rubber stamp | Small steps, one document type at a time; plain Django |
| The design is based on one sample package | Other students' cases do not fit | Gather more packages before step 5 of the build |
| Hosting or Supabase is slow or unreachable from the office | Staff cannot work | Test access from the office before committing |
