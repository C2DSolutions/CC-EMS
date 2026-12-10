# US standards: what is covered and what is still missing

Checked 10 Dec 2026 against branch `us-readiness-plan`, then built on branch `us-standards-gap`. The checklist is Phase 6 of
`docs/INTERNATIONAL_READINESS_PLAN.md` plus the US items in `docs/CLIENT_READINESS.md`.

Nothing here is a certification. "FERPA-aligned" is the most the product can say; "FERPA-compliant" is a status a school holds, not software.

Branch note: `origin/main` was rolled back to 17 Nov "before the US readiness work". The earlier US work is on `us-readiness` and
`us-readiness-plan`; this work sits on top of `us-readiness-plan`.

## Covered before this work

US defaults (USD, US time zones, K-12, sample US school), school-to-school isolation with a test that fails on unreviewed models, privacy requests
with a 30-day clock, copy and erase of a student's data, consent records, privacy notice acceptance, incident register with a 72-hour clock,
retention with preview, face recognition off by default with parental consent and deletion on withdrawal, two-step sign-in, lockout, password policy,
HTTPS-only cookies, HSTS, CSP, rate limits, pip-audit / npm audit / CodeQL in CI, governed AI with masking and a hash-chained trail, Stripe with ACH,
households and guardians, Google sign-in, **Microsoft Entra sign-in per school** (found while checking; the first version of this report missed it),
**GPA (weighted and unweighted), transcripts and report cards** (also missed), OneRoster 1.1 export.

## Built in this work

| # | Item | Standard | Where |
|---|---|---|---|
| 1 | Directory information: the school picks the fields, nothing is released until it does; per-student opt-out by the family or the office; download without opt-outs | FERPA | Security & privacy > Privacy; `core/privacy/us_api.py` |
| 2 | Disclosure log: manual entries with a legal basis, automatic entries when a roster with contacts is downloaded, visible to the family | FERPA 99.32 | same |
| 3 | Family rights: download the whole record, ask for a correction (45-day clock), denial needs a reason, hearing request, statement of disagreement | FERPA | Privacy & consent page; `UsFamilyRights.tsx` |
| 3b | Rights pass to the student at 18 unless the school records a dependent student | FERPA | `us_service.rights_holder` |
| 4 | Under-13 report, school authorisation with a named contact, AI assistant held back for under-13 students until authorised | COPPA | Privacy panel; `ai/permissions.py` |
| 5 | Surveys on the eight protected topics: families told which topics, one-click opt-out, 14 days' notice enforced at publish | PPRA | Forms; `forms/views.py` |
| 6 | Public page of student data held, who handles it, rights; New York Parents' Bill of Rights; breach notice template with NY and IL rules | NY Ed Law 2-d, IL SOPPA | `/legal/student-data/<school code>` |
| 7 | No-sale / no-ads / no-profiling commitments shown to schools and families | SOPIPA | `us_service.COMMITMENTS` |
| 8 | School's state; facial recognition cannot be turned on in New York; warning for IL, TX, WA | NY ban, BIPA | `ai/settings_api.py` |
| 9 | Student program data: race and ethnicity (blank allowed), English learner, IEP, 504, meal program, McKinney-Vento, foster, military, migrant. Admin edits, counsellor reads, every access audited. Counts report hides groups under 10 | IDEA, Section 504, state reports | Student profile > Programs; `students/program_api.py` |
| 11 | US attendance reasons (in-school suspension, court, college visit, field trip, military, housing transition) | State reporting | `attendance/models.py` |
| 12 | OneRoster 1.1/1.2 zip import: classes, teachers, students, through the school's own importer | 1EdTech | Data > Load data; `records/oneroster_import.py` |
| 14 | Accessibility: `eslint-plugin-jsx-a11y` on the whole app (warnings), errors on the new screens, axe tests, a CI step | WCAG 2.1 AA | `frontend/eslint.config.js`, `ci-cd.yml` |
| 15 | Security headers for a Netlify deploy (same as Vercel) | NY 2-d | `frontend/public/_headers` |

Item 17 (in-app account deletion request) already exists: Privacy & consent > Ask the school about your data > Erase.

### Also built (second pass)

- Families are notified when an amendment is decided or a hearing is set; the office can send the annual FERPA notice to all parent accounts.
- Under-13 students cannot sign in until the school authorises COPPA use.
- Program data (race, 504, IDEA, EL) is in the data pack.
- State attendance code mapping and a state CSV report (Attendance > Absence Reports).

## Still missing

**Code that could be built next**

- Directory opt-out is honoured by the directory download and by roster exports with contacts. Other places that list students (message recipients, printed lists, yearbook-style exports) do not check it yet.
- Record transfers now write a disclosure entry; the data pack export does not.
- Hearings are scheduled (date and officer, family notified); there is no written-decision step after the hearing beyond the decision note.
- The under-13 sign-in gate covers student logins; other sign-up routes are not checked.
- No AI feature reads program data (it is in the data pack import).
- State attendance codes are entered by the school (none are built in); class rank; an official signed transcript PDF.
- OneRoster: no sync, no parents, no results or demographics files, no 1.2 export.
- Clever and ClassLink sign-in and rostering (the vendors must approve the integration); Google Workspace domain restriction; LTI 1.3; Ed-Fi.
- Accessibility: about 2,700 lint warnings remain in older pages; colour contrast is not checked by the tests (jsdom cannot); help videos have no captions.
- Biometric retention schedule publication for IL, TX, WA.

**Not code (the owner has to do these)**

- SOC 2 Type I and II; external penetration test; external accessibility audit and the VPAT that depends on it.
- Sign the SDPC National Data Privacy Agreement and state addenda; master subscription agreement; SLA.
- US entity, bank account, cyber and errors-and-omissions insurance; a US-only data region.
- A lawyer's review of COPPA (2025 rule) and each state's rules, including the breach deadlines in the template (only NY and IL are included, and they must be confirmed).
- SIG Lite, CAIQ and HECVAT questionnaires.
