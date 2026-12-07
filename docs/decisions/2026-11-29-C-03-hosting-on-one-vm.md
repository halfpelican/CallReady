# C-03: v0.1 is hosted on one small cloud VM with Docker Compose

Date: 2026-11-29
Decided by: Benjamin (proposed in SPEC v0.2)
Status: the design is settled on 5 December 2026 (Benjamin): one VM running Docker Compose, after S3-1 priced it against the managed alternative. The figures are in C-20. The provider, region and machine size are not chosen; see 'Addition, S3-1' below
Affects: CR-07, Stage 3

## Decision

v0.1 runs on one small cloud VM with Docker Compose: Django, PostgreSQL 16 + pgvector and an HTTPS reverse proxy. It is the nearest step from the platform's existing alpha runbook (`backend/docs/alpha-deployment.md`).

## Alternative considered

Cloud Run + Cloud SQL + object storage. Kept as a later upgrade (P-12).

## What settles it

S3-1: `docs-researcher` prices this choice against the managed alternative from current official pricing, and the outcome is recorded here or in a follow-up note. Nothing is deployed and no cloud resource is created before that. [5 December 2026: nor after it, until Benjamin's word. See "Addition, S3-1".]

## Constraints on the build

- The alpha ran on loopback only. An internet-facing deployment is new exposure, so `security-reviewer` signs off before real data is loaded (S3-5). [5 December 2026: before real data is loaded into the hosted instance. For the local instance see "Addition, S3-1" and S3-4d.]
- Registration is closed (C-06), HTTPS only, secrets outside the repository, and the database and uploaded files are backed up (CR-07).
- The hosted database is an `anthropic` database and stays one (C-07, D-131).

## Addition, S3-1: the design, and what is deferred (5 December 2026)

S3-1 priced this choice against the managed alternative. The figures, their sources and the dates they were read are in C-20 (`2026-12-05-C-20-hosting-priced.md`). Benjamin ruled on the result the same day.

**The design chosen, and why.** One VM running Docker Compose: Django behind a production WSGI server, PostgreSQL 16 with pgvector, and an HTTPS reverse proxy. It runs the code as it stands. The managed alternative does not, as C-20 found:

- Cloud Run's HTTP/1 limit is 32 MiB for a request, and for a response unless it is streamed. CallReady allows uploads of 50 MB, and a sync reply at the account limits is about 110 MB or more (C-12).
- Work that goes on after a response is sent, such as meeting summaries and reset emails, loses its CPU there on the cheaper billing mode.
- Its disk is not durable, so uploaded files, the logs and the email outbox would have to move.
- Like for like it costs about US$103 to US$121 a month. That is two to three times Google's 4 GB VM (US$39 to US$44), and four to five times a flat-rate 4 GB VM (US$24, before backups). This reason is C-20's; the three above are the ones Benjamin named.

**What is not chosen.** No provider, no region and no machine size. Benjamin runs the same Compose setup on his own machine until he goes live. He has already used Google Cloud's trial credit, so that credit is not a factor, and he ruled the Google VM that C-20 recommends, at about US$39 a month, too expensive for him.

**The priced options, as read on 5 December 2026 (C-20).** US dollars a month at list price, before GST:

- Google Cloud, 4 GB (e2-medium): about $39 in Melbourne and $44 in Sydney.
- Google Cloud, 2 GB (e2-small): about $24 to $27. C-20 judges 2 GB too small for the whole load with one sync reply at the account limits. That is an estimate from C-12's figures, not a measurement.
- A flat-rate 4 GB VM in Sydney from AWS Lightsail, with disk and address included: $24, before backups. This is the cheapest priced option that fits as the code stands. DigitalOcean lists a 4 GB VM at the same price; C-20 could not confirm that its Sydney price is the same. Lightsail's 2 GB plan is $12, and would be the cheapest if a smaller machine proves to be enough.

**Checked again before go-live, with current prices (S3-4b):**

1. Whether a VM smaller than 4 GB is enough once sync is capped at one in flight per user, and what it costs in Sydney or Melbourne.
2. The flat-rate VM's backup and firewall details.
3. Whether a private link between the phone and Benjamin's own machine could replace a public server for syncing, and what that would mean for CR-07.

**What CR-07's "internet-reachable over HTTPS" means until go-live.** Until go-live, CR-07 is not met and is not claimed. The server runs under the same Compose setup on Benjamin's own machine, reachable from that machine and, when he opens it, from his home network only.

Everything else CR-07 asks for is built and proved locally first: HTTPS at the proxy, registration closed (S3-3), secrets outside the repository, and a backup of the database and uploaded files with one restore (S3-4a). Go-live is then a deployment of something already proved, not new work.

[Orchestrator's note, not part of Benjamin's statement: a few things can be proved only at go-live. They are the first public certificate and its renewal, the backups kept off the server, and memory on the real machine (C-20, "Still to test on the real server").]

"Internet-reachable" is met only when S3-4c deploys it and S3-5 reports no must-fix item. Item 5 of the v0.1 definition of done (SPEC section 9) waits for the same two tickets. Real data is loaded into the hosted instance only after them (S3-6). Before go-live it may be loaded into the local instance, once `security-reviewer` has checked the local setup and the local backup and one restore are proved. Nothing real enters the repository in either case.

**How the phone reaches the server meanwhile.** Meanwhile the phone reaches the server from the emulator, over USB, or over home Wi-Fi (C-20). The three ways are set out with their sources in C-20, "While the server is local: how the phone reaches it":

- The emulator reaches the machine at `10.0.2.2`.
- A phone on a USB cable reaches it at `127.0.0.1` after `adb reverse`, with USB debugging on. C-20 expects that this opens nothing to the network [7 December 2026, S3-4a: by adb's source the phone's side listens on every interface while a reverse stands, so this holds for the computer and not for the phone (C-22, E5; C-20's dated note)], and says to check it once.
- A phone on home Wi-Fi reaches it at the machine's address on that network. The port must then be published beyond loopback and allowed through the Windows firewall, and anyone on the home network can reach it, so registration is closed first (C-06, S3-3).

On transport: Android blocks plain HTTP by default, so each way needs either a cleartext exception kept to debug builds, or HTTPS with a locally issued certificate that debug builds are told to trust. C-20 has the detail and the exceptions, and lists what it could not verify. Over home Wi-Fi on plain HTTP the password, the device token and the synced data would cross the network unencrypted, which is why `security-reviewer` looks at that in S3-4a. The app cannot reach any server yet: its manifest removes the INTERNET permission, and S4-2 restores it. The caller alert needs no server once the phone has synced.

**What would change the design.**

- Benjamin not wanting to patch an internet-facing server. The managed alternative is then the answer, after the code changes C-20 lists.
- The code being changed to fit Cloud Run: the account limits lowered or the sync reply streamed, uploads capped or sent to object storage, files moved behind the storage interface, and background work moved out of threads.
- The third check above finding that a private link is enough. There might then be no public server at all, and CR-07's wording would go back to Benjamin.

**Nothing is provisioned in any cloud until Benjamin says so.** S3-2, S3-3 and S3-4a are built against the Compose setup and tested on this machine. S3-4b and S3-4c (the cloud deploy), S3-5 and S3-6 wait for his word. S3-4d, the check of the local setup before real data goes into the local instance, does not wait for go-live.

**The order at go-live** (Benjamin, the same day). S3-4c deploys the server empty or with the synthetic demo set, and proves its own backups with one restore. S3-5 reviews it as it will run, open to the internet. Only then, at S3-6, is the local database and media restored onto it from the local backup, unless Benjamin chooses to start empty. The server must have the same AI provider and embedding model as the local instance the backup came from (D-131). The restore step checks that before it runs. If they differ, the choice is to re-ingest on the server instead, and that needs his word.

**What later tickets carry from this.** This list is the orchestrator's, from the S3-1 research and its audit. Benjamin has not ruled on it; each ticket's plan puts its item to him.

- S3-2 publishes the proxy's port only, never Django's own. Behind a proxy the server trusts one forwarded address (`NUM_PROXIES`), so a client that reached Django directly could choose its own rate-limit key. S3-2 also builds the cap of one sync in flight for each user and measures the sync reply: C-12 gave those to S3-2 and S3-5, and S3-5 now comes after go-live, while S3-4b's first check assumes the cap exists. [6 December 2026: S3-2 is now three tickets (C-21, "Benjamin's rulings"). S3-2a publishes the proxy's port only. The trust is not through `NUM_PROXIES`, which stays 0: Waitress takes the forwarded address from the proxy's fixed address alone, and removes it from any other peer (ruling 3). The sync cap and the measurement are S3-2b's.] [6 December 2026, S3-2b: done. One sync in flight for each user, one for the whole server, and the sync reply measured at the limits through the proxy (C-12, "Addition, S3-2b" and "What S3-2b built").]
- S3-4a decides where the local instance that will hold real data keeps its database volume, uploaded files, logs and email outbox, apart from the development database that the tests, the demo loader and the agents use (C-10). Today the uploaded files, the logs and the email outbox default to folders inside the working tree; the database is a Docker volume. S3-4d reviews the answer. [7 December 2026: decided in S3-4a; "Addition, S3-4a", below.]
- S3-4a's restore, and S3-6's: every device token is deleted after a database restore (C-02).
- Registration is closed before the port is opened to the home network, not only before the internet (C-06 speaks of the internet only).
- S6-5 tunes the prep-card prompt "on the hosted instance", and the v0.1 tag waits on definition-of-done item 5. Both now wait for go-live, or for Benjamin to say otherwise.

## Addition, S3-4a (7 December 2026): where the local instance keeps its data

"Addition, S3-1" left to S3-4a where the local instance's data lives. As built (C-22):

- **The database, the uploaded files, the logs, the email outbox and the proxy's data** are in six Docker volumes named `callready-hosted_...`, apart from the development database's volume `callready_kmp_pgdata`. That they sit inside Docker Desktop's WSL 2 disk image follows from the engine running in that VM and is not stated in Docker's words (C-22, B4); B4 gives the image's default location, and the runbook has Benjamin read the actual one from Docker Desktop's settings.
- **Backups** go to `%LOCALAPPDATA%\CallReady\backups\callready-hosted`, and the scheduled tasks' logs to `%LOCALAPPDATA%\CallReady\logs`: outside every checkout, not encrypted while they stay on this machine, and on the same disk as the database while Docker Desktop's disk image stays in its default place (Benjamin's ruling 4 in C-22). S3-4d reviews this before real data is loaded.
- **The secrets** are in `backend/deploy/.env`, which is not tracked. The provider keys are copied into it by Benjamin alone.
- **A restore deletes every device token,** as the list above requires, and every session. The proving run showed a token and a session cookie issued before the backup each answering 401 afterwards.
