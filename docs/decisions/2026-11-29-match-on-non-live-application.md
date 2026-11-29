# Caller alert: saved contact whose application is no longer live

Date: 2026-11-29
Decided by: Benjamin
Affects: S1-3 (number matcher), S4-3 (call screening service), SPEC section 5

## Question

SPEC section 5 says a call from a saved contact's number shows that application's brief, and that no notification is shown when there are no live applications. It does not say what happens when the number matches a saved contact whose application is Rejected, Withdrawn, Closed, Offer or Draft.

## Decision

Show the brief anyway. A match on a saved contact always produces the contact alert, whatever the status of that contact's application and whether or not any other application is live.

## Why

A saved recruiter number is the strongest signal the app has. The recruiter may be calling about a different role, reopening a closed one, or following up after a rejection, and being unprepared for that call is the failure the app exists to prevent.

## Consequences

- The matcher's outcomes are: saved contact (any status) → contact alert; no saved contact and at least one live application → "possible recruiter" alert; no saved contact and no live applications → silent.
- "No live applications → silent" in the spec table applies only to unknown and withheld numbers.
- When one number matches contacts on several applications, the match on a live application wins, then the most recent. The S1-2 lookup query already returns matches in that order.
- The notification text should not imply the application is still open when it is not. S4-3 decides the wording.
- SPEC section 5's table could add this row. Not changed yet; Benjamin to approve any spec edit.
