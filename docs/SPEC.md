# CallReady — Specification (v0.2)

> Job trackers help you apply. CallReady makes sure you're ready when they call back.

**Where the build stands.** Stage 1 of the original plan is done on the Android side: the Compose project, the Room schema and DAOs, the phone-number matcher and CI. All of it carries over, except two Room tables that the server now replaces (C-12). The only thing replaced is the FastAPI scaffold, which had a health route and nothing else.

**What changed from v0.1 of this spec.** The backend is no longer a new stateless FastAPI service. It is a fork of the Organisational Knowledge Management Platform (`halfpelican/KMP_Prototype`), used with the team's approval. That reverses three earlier decisions: data now lives on the server (the phone keeps a cache), the AI provider is Anthropic + Voyage instead of Gemini, and the stack is Django instead of FastAPI. The caller alert, the reason the project exists, is unchanged.

## 1. Problem

Existing trackers (Eztrackr, Teal, Huntr) cover saving, tailoring and tracking applications. None help at the moment a recruiter rings. The author lost an internship after taking a call he assumed was an admin clarification and that turned out to be the interview.

## 2. What the platform already gives CallReady

| Platform capability | CallReady use |
|---|---|
| Documents: upload, extraction, chunking, embeddings, browse, download | Job ads, resume versions, cover letters, saved at the moment of applying |
| Classification and tags (admin-managed vocabularies) | Employer, role type, document kind. Covers "tags" and "custom columns" |
| Meetings: transcript, attendees, summary, action items | Calls and interviews: notes, who called, summary, next steps |
| Ask: grounded answers with verified citations, conversations | Answer generator and prep Q&A grounded in the user's own ads, resume and call notes |
| Keyword search | Find anything across applications |
| Knowledge-gap log | Questions the corpus could not answer, i.e. what to prepare |
| Dashboard | Pipeline analytics |
| Accounts, roles, lockout, password reset | Sign-in for the web app and the phone |
| React front end | Desktop web app for entering and managing applications |
| Provider interface: Claude Haiku 5.5 + Voyage `voyage-4`, FLM offline | Unchanged |

What it does not have, and CallReady adds: an Application entity with contacts and phone numbers, a status timeline, prep cards, an API a phone can sign in to, internet hosting, and the Android app.

## 3. Goals and non-goals

**Goals**

1. When a call arrives while applications are live, show a one-glance brief before the user answers.
2. Keep a frozen copy of what was sent for every application.
3. Generate a prep card per application, grounded in the ad and the resume.
4. Capture what happened after each call and make it searchable.
5. Give the user a desktop web app that covers what a commercial tracker covers, on data they own.

**Non-goals**

- Multi-user product. One person uses each deployment. Registration is closed.
- Blocking, silencing, rejecting or recording calls.
- Browser extension, autofill, resume builder.
- iOS.
- Rewriting platform internals that work. RBAC, retrieval scoping and citation verification stay as built.

## 4. Decisions

Inherited decisions keep their `D-` numbers in `backend/docs/decisions.md`. CallReady decisions are numbered `C-` in dated notes in `docs/decisions/`.

| No. | Decision | Status |
|---|---|---|
| C-01 | CallReady keeps its existing repository and history. The platform is imported into `backend/` with `git subtree add`, replacing the FastAPI scaffold, and the team is credited in the README. Platform paths in its own docs are relative to `backend/` | Settled |
| C-02 | The phone signs in with a revocable per-device API token. The web app keeps session cookies. Alternative considered: cookie and CSRF handling on Android | Settled; `security-reviewer` reviewed the design, and reviews the build before it ships |
| C-03 | v0.1 is hosted on one small cloud VM with Docker Compose (Django, PostgreSQL 16 + pgvector, HTTPS reverse proxy), which is the nearest step from the existing alpha runbook. Cloud Run + Cloud SQL + object storage is a later upgrade | Design settled on 5 December 2026, after S3-1 priced it against the managed alternative (C-20). Provider chosen at go-live |
| C-04 | Prep-card generation is a new operation on the AI provider interface with its own structured-output schema, built the way classification and meeting summaries were. Requirements and suggested stories cite passage IDs and go through citation verification. The 60-second pitch is labelled a draft | Proposed |
| C-05 | Calls are stored as Meetings linked to an Application, so notes are chunked, embedded and answerable, and summaries and action items come for free | Settled; S6-4 decides what a call note under 50 words becomes |
| C-06 | Registration is disabled by a setting in every deployment reachable from the internet. Both accounts are created from the command line (C-19) | Settled |
| C-07 | AI provider is `anthropic` (Claude Haiku 5.5 + Voyage `voyage-4`). The hosted database is an anthropic database and stays one (D-131). FLM remains available for offline development on its own database | Settled |
| C-08 | Android: Kotlin, Jetpack Compose, Room, Hilt, Retrofit, minSdk 29 | Settled |
| C-09 | Requirement IDs are `CR-nn`. Commits keep this repository's existing convention, `S<stage>-<n>: <what changed>`, one per ticket. The platform's migration rules and invariants in `backend/CLAUDE.md` apply to all backend work | Settled |
| C-15 | Everything CallReady creates is visible to the owner role only by default: applications, contacts, phone numbers, status events, call records, prep cards, and any Document or Meeting created through or linked to an application. Sharing is always an explicit act. New CallReady code checks permissions, never role names | Settled |

## 5. Requirements

### v0.1 (Max week)

- **CR-01 Applications.** Application, Contact, PhoneNumber and StatusEvent models in a new `backend/apps/applications/`. Statuses: Draft, Applied, Contacted, Interview, Offer, Rejected, Withdrawn, Closed. "Live" means Applied, Contacted or Interview. Routes documented in `backend/docs/api-contract.md`, tested from both roles.
- **CR-02 Snapshot.** Documents and Meetings can be linked to an Application. Marking an application Applied requires the job ad text and records which resume and cover letter were sent.
- **CR-03 Caller alert (Android).** Section 6.
- **CR-04 Prep card.** One per application: summary, key requirements, 60-second pitch, stories mapped to requirements, likely questions, questions to ask, gaps to prepare for. Stored server-side, cached on the phone.
- **CR-05 After-call capture.** A 30-second form on the phone after a screened call. Saved to an outbox, posted as a call record linked to the application when online.
- **CR-06 Phone sign-in and sync.** Token sign-in; pull of every application with its contacts and numbers, and the prep cards of live applications, into Room (C-12); outbox for writes made offline.
- **CR-07 Hosting.** Internet-reachable over HTTPS, registration closed, secrets outside the repo, backups of the database and uploaded files.
- **CR-08 Web app.** Applications list and detail pages in the React front end; navigation and wording changed from the capstone's to CallReady's.
- **CR-13 Demo corpus.** Synthetic applications, ads, resumes and call notes replace the capstone corpus in the working tree. The capstone corpus and its k6 load tests are removed, with the scripts and the management command that only serve them and the tests of those (C-16); git history keeps them. A test of a property CallReady still needs is kept and re-pointed at synthetic inputs, or dropped where another kept test holds the property, and C-16 names, for each dropped test, the kept test that holds its property, by file and test name.

### v0.2 (Pro phase)

- **CR-09 Answer generator.** Ask scoped to one application ("why this role?", "tell me about a time…"), answers cited to the user's own documents.
- **CR-10 Skill match and resume analysis.** Resume-versus-ad fit with a skill-gap list, using the stored embeddings; compared against a TF-IDF baseline in a notebook.
- **CR-11 Timeline, reminders, tags.** Status timeline view, follow-up reminders, tag management surfaced for applications.
- **CR-12 Analytics.** Response rate by role type, days to first contact, callbacks by resume version, with sample-size warnings.
- **CR-14 Text generators.** Cover-letter draft, job summary, LinkedIn headline and summary. One prompt each, low priority.

## 6. Caller alert design

Mechanism: a `CallScreeningService`, with the app holding the call-screening role. The service responds "allow" to every call immediately, then posts a notification.

| Incoming call | Behaviour |
|---|---|
| Number matches a saved contact | High-priority notification naming the employer, role and date applied. Tap opens that prep card |
| Unknown number, live applications exist | "Possible recruiter · N live applications." Tap opens the live list |
| Private or withheld number, live applications exist | Same as unknown |
| No live applications | Silent |

Rules:

- Lookup is a local Room query. No network on the call path, ever. The alert works with no signal as long as the phone has synced once.
- Numbers are normalised to E.164 (libphonenumber, default region AU) on the server when saved and on the phone when matched.
- "Not a job call" dismisses the alert and records nothing.
- The prep card opened from a call uses a compact layout: role, employer, date applied, three key requirements, pitch, questions to ask.

To verify against current Android documentation and on the real phone before building: whether screening fires for numbers in the phone's contacts and what permission changes that; how long the service has to respond; whether the notification shows over the incoming-call screen on this phone; the notification permission flow on Android 13 and later; whether call end can be detected without extra sensitive permissions (fallback: a follow-up notification at least 10 minutes after the alert).

## 7. Architecture

```
Android app (Compose, Room cache, call screening)
        |  HTTPS, device token
        v
CallReady server = platform fork (Django 5 + DRF, PostgreSQL 16 + pgvector)
        |                      \
        |                       React web app (session cookie, same origin)
        v
Claude Haiku 5.5 (generation)  +  Voyage voyage-4 (embeddings)
```

- The server is the source of truth. The phone holds a read cache plus an outbox. The Room schema already built becomes that cache, less its Snapshot and MatchScore tables; its CallLog table becomes the outbox (C-12).
- Sync is deliberately simple: pull on app open and on a periodic background job; server wins; the outbox retries until the server accepts a note or refuses it for good (C-12).
- The platform's ten invariants in `backend/CLAUDE.md` section 6 stay in force, including permission filtering before ranking and citation verification in application code.

## 8. Privacy and security

- Job ads, resumes, cover letters and call notes are stored on the user's own server and are sent to Anthropic for generation and to Voyage for embedding. The README and the first-run screen say so.
- The repository is public. Real applications, documents, phone numbers and keys never enter it. The demo corpus is synthetic.
- The deployment is single-user: registration closed, HTTPS only, lockout policy on, device tokens revocable from the web app.
- The phone reads the incoming number only. It does not read call audio, SMS or the contact list (unless verification shows a contacts permission is required, in which case it is optional and explained). CallReady never records calls.
- Opening the platform to the internet is a new exposure the capstone alpha never had (it ran on loopback only). `security-reviewer` signs off CR-06 and CR-07 before real data is loaded into the hosted instance. Before go-live it may be loaded into the local instance once `security-reviewer` has checked the local setup (S3-4d, C-03).

## 9. Definition of done, v0.1

1. A call from a saved number on the real phone shows the right brief before answering, with mobile data and Wi-Fi off.
2. A call from an unknown or withheld number shows the live-applications alert.
3. A prep card generated from a real job ad opens offline on the phone.
4. After-call capture reaches the server as a call record on the right application.
5. The server is reachable over HTTPS, registration is closed, and `security-reviewer` reports no must-fix items.
6. `pytest`, the front-end suite and the Android unit tests pass in CI.
7. The web app lists and edits applications.
8. Commit tagged `v0.1`.

If the week runs short, cut in this order: CR-08 beyond a basic list, then CR-05's summary step, then CR-13 polish. CR-03 is never cut.
