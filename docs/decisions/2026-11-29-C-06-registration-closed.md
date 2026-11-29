# C-06: registration is closed in every deployment reachable from the internet

Date: 2026-11-29
Decided by: Benjamin
Status: Settled
Affects: CR-07, S3-3, every hosted deployment

## Decision

Registration is disabled by a setting in every deployment reachable from the internet. The single account is created from the command line (`manage.py createsuperuser`, as `backend/README.md` describes).

## Why

CallReady is a single-user product (SPEC section 3). The platform's `/api/auth/register` is open by design (FR-01) and gives every registration the Employee role. On an internet-facing server that would let anyone who finds it create an account and read whatever Employees can see.

## Constraints on the build

- The switch is built and tested in S3-3: tests prove `/api/auth/register` refuses when closed.
- FR-01's code and tests stay. The server remains multi-role in code; the setting closes the route, it does not remove it.
- Anything that could reopen registration goes to `security-reviewer`.
