# EMSwiz: School & Campus ERP

**Status:** Completed · **Type:** Multi-tenant school ERP (also called ERP V2)
**Stack:** Django + DRF, JWT, Celery, Redis, SQLite/PostgreSQL; React 18 + TypeScript + Vite + Tailwind; AI/ML utilities; Docker, Cloudflare Pages and R2, Render, Vercel

## What it is
Manages the full student lifecycle for schools and campuses, with separate portals for each role.

## Features
- **Core platform:** multi-tenant administration, role-based access (admin, teacher, parent, student, finance), auth with password reset, audit and monitoring, document/PDF generation, media storage
- **Academics:** student, teacher and staff management; academic years, classes, sections, courses, curriculum; timetable editor; homework and assignments; behaviour, skills and learning progress
- **Attendance:** capture, summaries, alerts, analytics
- **Exams:** schedules, result entry, marksheets, reports
- **Finance:** fee structures, invoices, payments, reminders (AI-prompted reminders need approval), receipts
- **Admissions:** applicant workflows
- **Portals:** student, teacher and parent
- **Communication:** realtime notifications, WhatsApp messaging workflows, auto alerts for attendance and fees, message templates, background jobs
- **Analytics and AI:** operational dashboards, risk and performance tracking, chatbot and prediction modules in `ai-ml`; AI assistant on OpenAI, Claude or Gemini; risk model files saved with a signature and checked on load; risk scoring fitted to written rules (not learned from outcomes) with a model card and a record of every scan
- **Governed AI:** the assistant can only ask and people approve (two different approvers by default, named delegates); approval is tied to the exact action and re-checked against current data; intent is saved before the action runs and an unconfirmed result is kept as unknown; decision records and a hash-chained trail (assistant answers, risk-flag reviews, approvals, setting changes) with a records page and file download; a person can settle an unconfirmed result; the audit-chain check can keep the newest hashes outside the database; one "All AI" switch; SSN, birth dates and health details always masked before text reaches a provider
- **Menus and onboarding:** top menu with Admin (security, imports, integrations, AI) and a separate Settings tab (profile, theme, language, account, plan, help); guided tour repeats at every sign-in until all steps are finished
- **US readiness:** FERPA directory information with opt-outs, a disclosure log (manual and automatic, including record transfers), family inspection and correction requests with a 45-day clock, denial reasons, hearing date and officer, statements of disagreement and notices to the family; rights passing to the student at 18; the annual notice sent to all parents; COPPA authorisation with an under-13 sign-in block and AI block; PPRA protected-topic surveys with 14 days' notice; NY Education Law 2-d public page and breach template, Illinois SOPPA, facial recognition blocked in New York; student program data (race, 504, IDEA, English learner) with small-group suppression in the data pack and reports; OneRoster zip import; state attendance code mapping and CSV; accessibility checks in the build. Not a certification (see `docs/US_STANDARDS_GAP.md`)
- **Languages:** 23 interface languages; page text (buttons, labels, tabs, messages) translated in 19 and nearly so in Croatian and Serbian; Albanian partly; machine-made, needs native review
- **Quizzes:** teachers write multiple-choice questions with a reason for every option and release them one at a time; students answer with instant feedback, a score and retries
- **Top menu:** favourite stars on the left of each page, a small arrow on the right that opens a page's own tabs on hover
- **Sample school and IDs:** Maple Grove Academy (83 students) loaded through the same importer a school uses; student and staff IDs carry a per-school prefix so they cannot be confused across schools; a second admin login for the approval demo
- **API:** versioned REST API with OpenAPI/Swagger/Redoc docs
- **Android app:** opens the web app full screen, so website updates reach it without a new install file

## Security and operations
- **Private files:** uploads and reports open only through signed links that expire; each stored file belongs to one school
- **Production setup:** automatic HTTPS, database and cache kept off the public network, health checks, capped logs, optional error tracking without personal data
- **Run on a PC:** the same stack can be served from a PC through a Cloudflare Tunnel, with no open router ports, until a server is bought
- **Backups:** nightly, encrypted and read back, with a restore check that leaves the live database alone; copied to Cloudflare R2 once its keys are set (the PC setup keeps them on the PC until then)

## Client handover material
Technical summary, known issues, transferred assets, dependency schedule, training plan, acceptance, handover checklist and IP assignment templates, plus a disaster recovery plan, key rotation guide, tenant isolation test summary and user manual.

## Docs
`README.md`, `docs/PROJECT_OVERVIEW.md`, `docs/USER_MANUAL.md`, `docs/CLIENT_READINESS.md`, `docs/CASE_STUDY_CC-EMS.md`, `docs/AI_GOVERNANCE.md`, `docs/AI_GOVERNANCE_DEMO.md`, `docs/AI_GOVERNANCE_GAPS.md`, `deploy/production/DEPLOY.md`, `docs/US_STANDARDS_GAP.md`
