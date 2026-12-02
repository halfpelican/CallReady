---
trigger: always_on
description: "What the future hiring-panel feature means for work done now: build none of it, and keep three cheap constraints so it can be added later."
---

# The hiring-panel boundary

## Today

One person uses each deployment, and registration will be closed on any server reachable from the internet. Everything CallReady creates (applications, contacts, phone numbers, status history, call records, prep cards) is visible to its owner only. Sharing, when it exists, will always be an explicit act by the owner.

## Later, and not designed yet

A later version may let a hiring panel read a published part of the owner's repository and ask questions that are answered from that part only. It has no design, no routes and no data model, and it needs a security design pass before anyone builds it.

## Build none of it

No panel role, invitation, publish or share control, panel view, question log, placeholder route, disabled button or "coming soon" text. If a task seems to need one, stop and ask Benjamin.

## Three constraints that keep the door open

1. **New CallReady screens never branch on a role name.** They show what the server returns and handle its `401`, `403` and `404`. The platform's existing role checks, such as the Administrator links in `src/App.jsx`, stay exactly as they are.
2. **Shared pages describe the material, not who owns it.** On the document repository, document detail, search and ask pages, write "Documents" and "Ask a question about these documents", not "My documents" or "your resume". A panel reader may see those pages one day. The applications pages are the owner's private area and may speak to the owner directly.
3. **Nothing discloses that hidden material exists.** A `404` from an applications route is shown as "not found", with the same words whether the thing never existed or belongs to someone else. No counts, hints or different wording.
