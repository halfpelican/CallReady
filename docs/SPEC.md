# CallReady — Specification (v0.1)

> Job trackers help you apply. CallReady makes sure you're ready when they call back.

## 1. Problem

Existing trackers (Eztrackr, Teal, Huntr) cover saving, tailoring and tracking applications. None help at the moment a recruiter rings. The author lost an internship after taking a call he assumed was an admin clarification and that turned out to be the interview. CallReady exists so that never happens again.

## 2. Goals and non-goals

**Goals**

1. When a call arrives while applications are live, show a one-glance brief before the user answers.
2. Keep a frozen copy of what was sent (job ad text, resume, cover letter) for every application, because ads disappear once they close.
3. Generate a prep card per application from the job ad and resume.
4. Capture what happened after each call, building a dataset of real interview questions and outcomes.
5. Score resume-to-ad fit and report pipeline analytics honestly (small-sample caveats stated).

**Non-goals**

- Kanban board, browser extension, cover-letter generator, autofill. Commodity features stay minimal.
- Multi-user accounts. This is a single-user app with a demo mode.
- Blocking, silencing or rejecting calls. CallReady never interferes with a call.
- iOS.

## 3. Decisions locked

| Area | Decision |
|---|---|
| Phone | Android 10+ (minSdk 29) |
| Android UI | Kotlin, Jetpack Compose, Material 3 |
| Android architecture | MVVM, Hilt, Room, Retrofit, Coroutines/Flow |
| Data | Phone-first: Room is the source of truth. No user data stored in the cloud |
| Backend | FastAPI (Python), Docker, Cloud Run. Stateless |
| AI | Gemini API, called only from the backend. Key in Secret Manager |
| Repo | Public from day one. Synthetic demo data only |
| Build machine | ThinkPad P16s, Windows 11, Android Studio |
| Working mode | Claude builds, Benjamin reviews and approves each stage |

## 4. Features

### v0.1 (Max week, must ship)

- **F1 Tracker.** List, add, edit applications. Fields in section 6. Statuses: Draft, Applied, Contacted, Interview, Offer, Rejected, Withdrawn, Closed. "Live" means Applied, Contacted or Interview.
- **F2 Snapshot.** On marking Applied, store the job ad text, the resume file and cover letter file (copied into app storage), and the date.
- **F3 Caller alert.** See section 5.
- **F4 Prep card.** Backend turns ad text + resume text into a structured card (section 7). Cached in Room so it opens offline.
- **F5 After-call capture.** When a screened call ends, a notification offers a 30-second form: which application, who called, call type (admin / screen / interview / other), questions asked, next step and date.
- **F6 Demo mode.** A switch that loads synthetic applications and contacts, used for screenshots, the demo video and anyone cloning the repo.

### v0.2 (finish on Pro)

- **F7 Match score.** Resume-vs-ad fit with a skill-gap list.
- **F8 Analytics.** Response rate by role type, days to first contact, callbacks by resume version, most common questions.
- **F9 Polish.** Reminders for follow-ups, export/import of the database as an encrypted file, README, demo video.

## 5. Caller alert design

Mechanism: a `CallScreeningService`, with the app holding the call-screening role (requested through `RoleManager`). The service must respond to every call straight away with "allow", then post a notification.

| Incoming call | Behaviour |
|---|---|
| Number matches a saved contact | High-priority notification: "VU Careers · Digital Health Intern · applied 4 Nov. Tap for your brief." Tap opens that prep card |
| Unknown number, live applications exist | "Possible recruiter · 3 live applications." Tap opens the live list, most recent first |
| Private / withheld number, live applications exist | Same as unknown. Common for switchboards and recruiters, so it must not be skipped |
| No live applications | Silent. No notification |

Rules:

- Numbers are normalised to E.164 (libphonenumber, default region AU) on save and on lookup.
- Lookup is a local Room query only. No network on the call path.
- The notification includes a "Not a job call" action that dismisses it and records nothing.
- The prep card opened from a call shows a compact "on the call" layout: role, employer, date applied, three key requirements, 60-second pitch, questions to ask.

**To verify in the Day 4 spike, against current Android documentation and on the real phone:**

1. Whether screening fires for numbers already in the phone's contacts, and whether a contacts permission changes that.
2. How long the service has to respond, and that posting the notification never delays the response.
3. That the notification appears over the incoming-call screen on this phone's manufacturer skin.
4. Notification permission flow on Android 13+.
5. Whether call-end can be detected for F5 without extra sensitive permissions. If not, fall back to a follow-up notification 10 minutes after the alert.

## 6. Data model (Room)

- **Application**: id, roleTitle, employer, roleType, source (Seek, LinkedIn, direct, uni), sourceUrl, status, appliedOn, closesOn, nextStep, nextStepDue, resumeVersionLabel, notes, isDemo
- **Snapshot**: applicationId, adText, resumePath, coverLetterPath, capturedAt
- **Contact**: id, applicationId, name, organisation, role, email
- **PhoneNumber**: id, contactId, e164, label
- **PrepCard**: applicationId, json, model, generatedAt
- **CallLog**: id, applicationId (nullable), e164 (nullable), startedAt, callType, whoCalled, questionsAsked, outcome, nextStep, nextStepDue
- **MatchScore**: applicationId, score, matchedSkills, missingSkills, method, computedAt

## 7. Backend API (FastAPI)

All endpoints are stateless and store nothing. Auth is a shared secret header for personal use.

- `GET /health`
- `POST /prep-card` — in: adText, resumeText. Out: JSON card:
  - `summary` (two sentences)
  - `keyRequirements` (max 6)
  - `pitch60s`
  - `stories` (requirement → suggested example from the resume, STAR outline)
  - `likelyQuestions` (max 6)
  - `questionsToAsk` (max 3)
  - `redFlags` (gaps to prepare for)
- `POST /match-score` — in: adText, resumeText. Out: score 0–100, matchedSkills, missingSkills, method.

Gemini is called with a JSON response schema; the response is validated with Pydantic and retried once on failure. The model name is a config value, checked against Google's current docs at build time.

Match scoring v1: TF-IDF cosine similarity (scikit-learn) plus a skills-vocabulary overlap. v2: embeddings, compared against v1 in the write-up.

## 8. Privacy

- Applications, contacts, call logs and documents never leave the phone, except that ad text and resume text are sent to the backend, and on to Gemini, to build a prep card or score. The app says so before the first send.
- The backend does not log request bodies.
- The repo contains synthetic data only. `.gitignore` covers local databases, exports, keys and `local.properties`.
- CallReady reads the incoming number only. It does not read call audio, SMS or the contact list (unless verification item 1 shows a contacts permission is needed, in which case it is optional and explained).

## 9. Definition of done, v0.1

1. A call from a saved number on the real phone shows the right brief before answering.
2. A call from an unknown or private number shows the live-applications alert.
3. Prep cards generate from a real Seek ad and open offline afterwards.
4. After-call capture saves a CallLog.
5. Backend deployed on Cloud Run with tests passing in CI.
6. Demo mode works on a fresh install.
7. Commit tagged `v0.1`.
