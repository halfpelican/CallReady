"""Rows for the applications tests (CR-01, S2-1).

Every name, employer and address here is invented, and every number is one ACMA reserves for
fiction, from the allow-list in android/app/src/test/java/au/com/callready/testing/
AcmaFictionNumbers.kt: the root CLAUDE.md allows no real personal data anywhere.
"""

from apps.applications.models import Application, Contact, PhoneNumber

ROLE_TITLE = "Graduate Data Analyst"
EMPLOYER = "Example Logistics Pty Ltd"

# Allow-listed fiction numbers, as typed and as stored.
MOBILE_TYPED = "0491 570 156"
MOBILE_E164 = "+61491570156"
LANDLINE_TYPED = "(03) 7010 2481"
LANDLINE_E164 = "+61370102481"


def make_application(owner, **fields) -> Application:
    values = {"role_title": ROLE_TITLE, "employer": EMPLOYER}
    values.update(fields)
    return Application.objects.create(owner=owner, **values)


def make_contact(application, **fields) -> Contact:
    values = {
        "name": "Pat Placeholder",
        "organisation": "Example Talent Partners",
        "role": "Recruiter",
        "email": "pat.placeholder@example.com",
    }
    values.update(fields)
    return Contact.objects.create(application=application, **values)


def make_phone_number(contact, e164=MOBILE_TYPED, **fields) -> PhoneNumber:
    return PhoneNumber.objects.create(contact=contact, e164=e164, **fields)
