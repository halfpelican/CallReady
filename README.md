# CallReady

> Job trackers help you apply. CallReady makes sure you're ready when they call back.

CallReady is an Android app plus a server. When a recruiter rings, the phone shows a
one-glance brief before you answer: the employer, the role, the date you applied and a
prep card. The server keeps every application with a frozen copy of what was sent,
generates the prep cards, and serves a desktop web app for managing applications.

**Status: in development, not yet usable.** The server keeps applications with their
contacts and phone numbers, links the documents sent with each one, signs a phone in
with a device token and serves one sync route. The web app has the applications list.
The Android foundations (Compose project, Room schema, phone-number matcher) are in
place. The caller alert, prep cards, the phone's sync and hosting are not built yet.
`docs/BACKLOG.md` shows what is done and what is next.

## How it works

```
Android app (Compose, Room cache, call screening)
        |  HTTPS, device token
        v
CallReady server (Django 5 + DRF, PostgreSQL 16 + pgvector)
        |                      \
        |                       React web app (session cookie, same origin)
        v
Claude Haiku 5.5 (generation)  +  Voyage voyage-4 (embeddings)
```

- The server is the source of truth. The phone holds a read cache and an outbox.
- The incoming-call path makes no network request. It is a local lookup, so the alert
  works with no signal once the phone has synced.
- The app never blocks, silences, rejects or records a call. It allows every call,
  then shows a notification.

## Privacy

- Job ads, resumes, cover letters and call notes are stored on your own server. They
  are sent to Anthropic for generation and to Voyage for embedding.
- The phone reads the incoming number only. It does not read call audio or SMS.
- Each deployment is for one person. Registration will be closed on a hosted server;
  that switch is not built yet.
- This repository is public and holds nothing real. Everything in `demo-data/` is
  synthetic, with obviously fake names and numbers.

## Repository layout

| Folder | What it holds |
|---|---|
| `android/` | The Android app: Kotlin, Jetpack Compose, Room, Hilt, Retrofit (Android 10 and later) |
| `backend/` | The server and the React web app. `backend/README.md` has its setup |
| `docs/` | `SPEC.md` (scope), `BACKLOG.md` (order), `decisions/` (dated decision notes) |
| `demo-data/` | The synthetic demo set |

## Building and testing

Windows 11 with PowerShell.

```powershell
cd android
.\gradlew.bat assembleDebug
.\gradlew.bat testDebugUnitTest
```

The server's setup and test commands are in `backend/README.md`. CI runs the Android
unit tests and lint, the server's `pytest` suite and the front-end suite.

## Credit

The server in `backend/` is a fork of the Organisational Knowledge Management
Platform, built by Benjamin Morovan as his team's project for the VU IT Capstone
(NIT3003 / NIT3004). A teammate contributed code that is still here: Sagarika
restyled several of the front-end pages.
The Android app and all CallReady work in this repository are by Benjamin Morovan.

## Licence

Copyright 2026 Benjamin Morovan, except the contributions credited above, which
remain their authors'. All rights reserved. No licence is granted. The repository
is public so the code can be read. Ask before reusing it.
