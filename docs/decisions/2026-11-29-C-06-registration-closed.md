# C-06: registration is closed in every deployment reachable from the internet

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: CR-07, S3-3, every hosted deployment

## Decision

Registration is disabled by a setting in every deployment reachable from the internet. The single account is created from the command line (`manage.py createsuperuser`, as `backend/README.md` describes).

[5 December 2026, C-19: there are two accounts, both Benjamin's, and both are created from the command line. The second one's role is then set to Applicant on the role-management page by the first. `docs/SPEC.md`'s row for this decision now says "Both accounts". Registration stays closed; nothing else in this decision changes.]

## Why

CallReady is a single-user product (SPEC section 3). The platform's `/api/auth/register` is open by design (FR-01) and gives every registration the Employee role. On an internet-facing server that would let anyone who finds it create an account and read whatever Employees can see.

## Constraints on the build

- The switch is built and tested in S3-3: tests prove `/api/auth/register` refuses when closed.
- [Stage 2 audit, 2 December 2026, for S3-3.] Registration is open in code today, and every registration becomes an Employee. Since Stage 2 such an account can own applications, sign a phone in and sync. S3-3 decides what the setting does when it is unset, closed or open; this note says only that there is a setting. The switch also changes the open-route lists in `backend/apps/api/tests/test_rbac.py` and the web app's register page.
- FR-01's code and tests stay. The server remains multi-role in code; the setting closes the route, it does not remove it.
- Anything that could reopen registration goes to `security-reviewer`.
