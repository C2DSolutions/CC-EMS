# CC-EMS: check of public claims (29 December 2026)

Checked on branch `fix/phase1-tests-and-shared-ids`, then updated the same day after fixes to risk scores and the AI switch. **The fixes are not yet committed or deployed: the live demo still has the old behaviour.** PASS means the code exists and a test proves it. PARTIAL means it exists but is incomplete or behaves differently from the claim. MISSING means it is not there.

## Before the Jonathan call

| Claim sent to Jonathan | Status |
| --- | --- |
| Each school's data is separate, with automated tests | **PASS** |
| Staff see only what their role allows | **PASS** after today's fix |
| Audit log of every change and every AI action | **PARTIAL**. Do not say "every" yet |
| Per-school switch to turn each AI feature off | **PASS** after today's fix |

### Fixed today

- **Parents and students could see risk information.** The first check missed the worst part: two older endpoints gave any signed-in person a list of low-attendance students by name, and a school-wide summary including pending fees. Attendance risk lists and risk scores for their own child were also readable. All of these are now staff only. No screen a family uses called them.
- **The AI switch** now also covers the older risk assessment, saved translations, and the template drafts returned when no AI provider is set up.

### Still open: the audit log (about 2 to 3 days)

- A change made through the app is logged with who, when and which screen address. It does **not** say which record changed or what changed. Example: a report-card comment is logged only as "POST gradebook/comments", with no student and no text.
- Changes made outside the app's API (background jobs, scripts) are not logged. The code meant to log student, attendance and invoice changes watches the wrong app name, so it never runs (`services/core/audit/signals.py`, `MONITORED`).
- AI chat answers, AI approval requests and AI setting changes are recorded in full, in a tamper-evident chain. AI **drafts** (report comments, lesson plans, translations, summaries, hints) are not: only the request and a usage count.
- Three tests in `tests/test_claims_audit.py` describe this and are marked as expected failures.

Wording that is true today: "Changes made in the app are logged with who and when. AI chat answers and AI approvals are recorded in a tamper-evident trail."

## A claim that is not true as worded

**"Nothing AI-generated reaches parents or students without approval": MISSING.** About 1 to 2 days to build approval, or change the wording (recommended).

- Parents and students can use the AI assistant and get its answers directly.
- Homework hints go straight to the student.
- Translations and message summaries go straight to the reader.

Wording that is true today: "AI drafts for staff are edited by a person before they are sent. Parents and students can use AI help tools, which each school can switch off."

## All claims

### Core modules

| Claim | Status | Evidence (in `backend/`) | Fix needed |
| --- | --- | --- | --- |
| Admissions | PASS | `services/education/admissions`; `tests/test_admissions.py`, `test_admissions_extras.py` | None |
| Fees, with records per student | PASS | `services/education/finance`; `test_finance.py`, `test_invoice_rules.py` | None |
| Grades and report cards | PASS | `services/education/gradebook`; `test_gradebook.py` | None |
| Timetables | PASS | `services/education/academics/scheduler.py`; `test_scheduling_rules.py` | None |
| Attendance | PASS | `services/education/attendance`; `test_attendance.py` | None |
| Parent portal, own children only | PASS | `services/education/students/portal.py`; `test_parent_portal.py`, `test_a_parent_sees_only_their_own_child` | None (but see risk scores above) |

### Multi-school and security

| Claim | Status | Evidence | Fix needed |
| --- | --- | --- | --- |
| Many schools on one system | PASS | `services/core/tenants`; `test_tenant_isolation.py` | None |
| School A cannot read school B | PASS | `test_tenant_isolation.py`, `test_school_isolation_sweep.py` (checks every table with a school link) | None |
| Role-based access | PASS | `test_role_access.py`, `test_permissions.py`, `test_staff_role.py`, `test_families_get_no_risk_information` | Fixed today. Deploy it. |
| Audit log of every change and AI action | PARTIAL | `services/core/audit`; `test_audit_chain.py` | Gap 1 |
| Data deletion and retention | PASS | `services/core/privacy/subject.py` (`erase_student`); `test_retention.py`, `test_privacy.py` | Say what it does: erasing removes the name and personal details but keeps attendance, marks and invoices without a name. Nothing is deleted on a schedule until the school sets the rules. I did not check whether names remain in free text, chat history or backups. |

### AI features

| Claim | Status | Evidence | Fix needed |
| --- | --- | --- | --- |
| Report comments from grades, attendance, behaviour; teacher edits and approves | PASS | `gradebook/api.py` `ai_comment_draft`; `ReportCardView.tsx`; `test_gradebook.py` | There is no "Approve" button: the text is saved when the teacher leaves the box, and families see it after an administrator releases report cards. |
| Nothing AI-generated reaches families without approval | MISSING | See above | Build or reword |
| Risk indicators are advice to staff only | PASS | `analytics/model_card.py`; `test_risk_model_card.py`, `test_a_parent_does_not_receive_unreviewed_risk_scores` | Fixed today. Deploy it. |
| Per-school switch for each AI feature | PASS | `services/ai/quota.py`; `test_ai_master_switch.py`, the switch tests in `test_claims_audit.py` | Fixed today. Deploy it. |
| Dropout-risk flagging | PARTIAL | `ai-ml/predictions/dropout_fee_model.py`; `test_risk_model_card.py` | It reproduces a written scoring rule. It was not learned from students who actually left and has no accuracy figure. Call it "early-warning flags from attendance, marks and behaviour notes". |
| Fee-default prediction | PARTIAL | Same file | It flags students with 40% or more of billing overdue. That is a rule, not a prediction. Call it "overdue-fee risk flags". |
| Timetable generation from constraints | PASS | `scheduler.py`; `test_scheduling_rules.py` | It is a rule-based scheduler, so avoid calling it AI, although the button says "AI Timetable Optimizer". |
| Parent messages translated into the parent's language | PASS | `communication/inbox.py`; `test_family_messages_ai.py` | On demand, when the reader presses translate. Needs an AI provider. |

### Numbers in older posts

| Claim | Status | What the code shows |
| --- | --- | --- |
| 22 core modules | PARTIAL | The project's own list has 22 phases, but some are not modules (global search, regionalisation, privacy, interface). The 22: student and household records, admissions, fees, attendance, academics, gradebook, communication, calendar, behaviour, student portal, parent portal, teacher workspace, library, transport, inventory, cafeteria, integrations, reports, search, regionalisation, privacy and security, interface and navigation. Say "20+ areas" or list them. |
| 23 languages | PARTIAL | 23 can be selected and all have complete menus. Page text is complete or nearly so in all except Albanian (4,050 phrases against about 7,430). |
| 4 region modes | PARTIAL | There are now **5**: Pakistan, US, UK, Japan, International. Update the number. |
| Multi-currency | PASS | `services/core/tenants/localization.py`; `test_region.py`. Each school has one currency; there is no exchange-rate conversion. |
| 9 AI features | PARTIAL | There are **16** switches: assistant chat, lesson plans, quizzes, parent message drafts, rubrics, daily briefs, report summaries, report card comments, homework hints, admission screening, behaviour patterns, message summaries, translation, timetable suggestions, face-recognition attendance, risk scoring. Face recognition does not run on the hosted demo, and the timetable one is not AI. Update the number. |
| "Enterprise-grade security" | PARTIAL | Remove the phrase. There is no penetration test or certification. Say instead: "role-based access, separate data for each school, two-factor sign-in, tamper-evident records of AI approvals". GitHub also reported 109 vulnerable dependencies on `main` (6 critical, 41 high). |

### Service claims ("we build")

| Claim | Status | Evidence |
| --- | --- | --- |
| Google Classroom | PARTIAL | Connect, list courses, compare rosters (`integrations/api.py`). Not tested against real Google. Say "prototype". |
| Canvas | MISSING | No code. Say "can build". |
| SIS integration | PARTIAL | OneRoster file export and import (`records/oneroster.py`); `test_oneroster.py`, `test_oneroster_import.py`. No live connection to another system. |
| Clever / ClassLink | MISSING | No code. OneRoster files only. |
| SSO | PASS | Sign in with Microsoft; `test_integrations.py` `test_sign_in_with_microsoft` (Microsoft simulated). |
| Payment gateway | PASS (simulated) | Stripe, including ACH (`finance/payments`); `test_stripe_ach.py`. Not run here with a real Stripe account. |

## Demo readiness

| Item | Status |
| --- | --- |
| Runs locally from a clean clone with one command | PARTIAL: `demo.bat` (Windows). Not tried from a fresh clone. |
| Sample data only | PASS: Maple Grove Academy |
| Logins for each role | PASS: admin, teacher, parent, student |
| 2 to 3 minute recording | MISSING: not made |
| Recording shows AI draft, approve, audit entry | PARTIAL: use the approval request below. An AI draft does not create an audit entry holding its text. |

## Run it locally

1. On Windows, double-click `demo.bat` in the project root.
2. Open http://localhost:5179.
3. Sign in: `admin@code.com` / `Admin@123`, `teacher@code.com` / `Teacher@123`, `parent@code.com` / `Parent@123`, `student@code.com` / `Student@123`.
4. To rebuild the sample data: in `backend/`, run `.venv\Scripts\python manage.py seed_demo --reset`.

## 3-minute demo script (PASS features only)

I wrote this from the code and tests. I have not clicked through it, so rehearse once.

1. **0:00** Sign in as admin. Show the dashboard and say "sample data".
2. **0:20** Admissions (`/education/admissions`): open one application.
3. **0:45** Fees: open the past-due list (`/education/finance/fees-defaulters`).
4. **1:05** Timetable: preview a generated timetable. Do not save it.
5. **1:25** Sign in as teacher. Gradebook, then Report cards: draft a comment, edit it, click outside the box to save.
6. **1:55** Sign in as parent. Show only their own children.
7. **2:20** As admin, request a fee reminder from Analytics, approve it under AI approvals (`/education/ai-governance`), and open its record.
8. **2:45** AI settings (`/settings/ai`): switch report comments off.

Leave out of the demo: risk scores (they are rules, not predictions), "every change is logged", and any second-school sign-in (the demo has one school; say the automated tests cover it, or create a second school first).

## Commands and results

Run in `backend/` with `DEBUG=1`:

- `python -m pytest tests/test_claims_audit.py --no-cov --nomigrations` (with `USE_SQLITE=true`): 8 passed, 5 failed. The five failures are the gaps above and are meant to stay failing until fixed.
- `python -m pytest --no-cov -n auto -p no:randomly` (full suite): 1,208 passed, 7 failed, 1 skipped (25 minutes). The 7 are:
  - 5 gap tests from this check (above).
  - `test_hr.py::test_balance_counts_working_days_and_new_types`: fails because of today's date. It books leave on next Monday, which is in 2027, while the balance counts this year. A fault in the test, not in the leave feature. About 15 minutes to fix.
  - `test_ai_security.py::...student_cannot_get_finance_even_when_claiming_admin`: passes when run on its own. It also failed in an earlier full run; I have not found the cause, so check it before relying on the full suite.

Run in `frontend/`:

- `npx vitest run`: 408 passed, 1 failed (a translation completeness check, while the backend suite was running on the same machine). That test file passed when rerun on its own (6 of 6).
- `npm run build`: succeeds, with bundling warnings only.
