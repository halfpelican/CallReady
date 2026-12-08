"""The client's copies of the in-flight codes must equal the server's (D-79, D-85).

``POST /api/ask`` can answer two kinds of 429, and so can the three ingestion routes and, since
D-139's further choices (21 November 2026), FR-10's classify, which holds the ingestion slot too:
the rate limit's, which carries no ``code`` and a ``Retry-After``, and the in-flight refusal's,
which carries ``ASK_IN_FLIGHT_CODE`` or ``INGESTION_IN_FLIGHT_CODE`` and no ``Retry-After``.
The client tells them apart by ``code`` alone and never parses ``detail``
(docs/api-contract.md). Each screen compares the reply's ``code`` with a copy of the server's
value, ``ASK_IN_FLIGHT_CODE`` in ``frontend/src/api/ask.js`` and ``INGESTION_IN_FLIGHT_CODE``
in ``frontend/src/api/ingestion.js``.

**A drifted copy fails quietly.** The in-flight 429 is then read as the rate limit's, and the
screen tells the user a limit was reached when it was not. The front-end suite cannot see the
server: its fixtures spell the code as the contract does, so they catch a client copy that
drifts from the contract and miss a server value that does. This test ties the copies to the
values the views send, as ``apps/accounts/tests/test_password_policy_agreement.py`` ties the
password policy. It reads each ``export const`` line as text and runs no JavaScript, so it
passes on a machine with nothing but Python.

**Where the server's constants are.** The platform's codes that the client copies are constants of
``apps/api/views.py``. CallReady's application routes (CR-01, S2-2) send theirs from
``apps/api/application_views.py``, which lives apart from ``views.py`` so that a later merge of
the platform's code does not meet CallReady's in the same file, and one from
``apps/applications/models.py``: ``JOB_AD_REQUIRED_CODE``, the code of the model's own refusal of
Applied (CR-02, S2-3), which ``application_views.py`` imports and sends. Since S7-1g a fourth,
``apps/core/constants.py``, holds ``REGISTRATION_CLOSED_CODE`` (below). ``SERVER_MODULES`` names
those four, and no other module is searched. A code is found in the module whose own source
assigns it at the top level, and in exactly one of them. None means the client copies a code the
server does not define, or one renamed under it; two would let a screen equal one value while a
route sends the other. A module that only imports a code does not hold it here, so to this test
``JOB_AD_REQUIRED_CODE`` is the model's and not the view's, and the models module has been listed
for it since the client first copied it (S7-1c, 2 December 2026). The value compared is the
imported module's, the one the views send, not the text of its source. Each module named must
define a code the client exports, so the list does not keep a module that holds none.

Beyond the copies listed in ``CLIENT_COPIES``, every ``*_CODE`` the client exports must be a
constant of one of those modules with the same value, so a new copy is held to the same rule from
the day it is added. A code exported from two files is checked in each.

**FR-03 (D-130) lists one code that is not an in-flight one.** ``ACCOUNT_LOCKED_CODE``, in
``frontend/src/api/auth.js``, is how the sign-in page tells login's 403 for a locked account,
which carries the countdown's ``retry_after``, from any other 403. A drifted copy reads the lock
as an ordinary refusal: no countdown, Sign in left enabled, and the message that names an
administrator never shown. The sweep held its value from the day it was exported. Listing it in
``CLIENT_COPIES`` also fails when it stops being exported, which the sweep alone does not notice.

**CR-08 (S7-1b, 1 December 2026) adds a 409.** ``TOO_MANY_APPLICATIONS_CODE``, in
``frontend/src/api/applications.js``, is how the Applications page tells the 409 that
``POST /api/applications`` answers an account already holding ``MAXIMUM_APPLICATIONS_PER_OWNER``
from any other 409. A drifted copy reads the cap as an ordinary refusal: the page asks the user to
check the form, which cannot help, and never says to delete an application to add another. Its
server constant is in ``apps/api/application_views.py``. It is listed in ``CLIENT_COPIES`` for the
reason ``ACCOUNT_LOCKED_CODE`` is.

**CR-08 (S7-1c, 2 December 2026) adds four, on the application detail page**, each in
``frontend/src/api/applications.js`` and each listed in ``CLIENT_COPIES`` for the reason
``ACCOUNT_LOCKED_CODE`` is.

- ``STATUS_ROUTE_CODE`` is how the details form tells the 400 that ``PATCH /api/applications/{id}``
  answers a body naming ``status`` from a 400 of field errors. The page's own edit never sends
  ``status``, so it meets the code only if that changes. A drifted copy reads the refusal as a
  field-error 400 naming no field, and the page says to check the form rather than that the status
  has its own control. Its server constant is in ``apps/api/application_views.py``.
- ``TOO_MANY_STATUS_CHANGES_CODE`` is how the status section tells the 409 that
  ``POST /api/applications/{id}/status`` answers an application whose history holds
  ``MAXIMUM_STATUS_EVENTS_PER_APPLICATION`` events from that route's other 409, the job ad's. A
  drifted copy says to try again, which cannot help, and never says that the status cannot change
  again while the details can still be edited. Its server constant is in
  ``apps/api/application_views.py``.
- ``JOB_AD_REQUIRED_CODE`` is how the status section tells the same route's 409 for Applied without
  a job ad's text from the history cap's. A drifted copy says to try again, for a refusal no retry
  clears, and never names the job ad. Its server constant is in ``apps/applications/models.py``
  (above). ``POST /api/applications`` sends the same code with a 400 for an application created as
  Applied; the Applications page's add form sends no status, and does not branch on it.
- ``TOO_MANY_CONTACTS_CODE`` is how the contact form tells the 409 that
  ``POST /api/applications/{id}/contacts`` answers an application holding
  ``MAXIMUM_CONTACTS_PER_APPLICATION`` contacts from any other 409. A drifted copy asks the user to
  check the form, which cannot help, and never says to delete a contact to add another. Its server
  constant is in ``apps/api/application_views.py``.

**CR-02 and CR-08 (S7-1d, 2 December 2026) add eight, on the same page**, for linking documents and
calls to an application. Each is in ``frontend/src/api/applications.js``, each is listed in
``CLIENT_COPIES`` for the reason ``ACCOUNT_LOCKED_CODE`` is, and each comes with a 409. Their server
constants are all in ``apps/api/application_views.py``.

- ``SNAPSHOT_LOCKED_CODE`` is how the Documents section tells the 409 that
  ``DELETE /api/applications/{id}/documents/{document_id}`` answers for a job ad, resume or cover
  letter link outside Draft from any other 409 of that route. The page offers Remove on such a link
  only in Draft, so it meets the code when its copy of the status is stale, changed from the phone
  or another tab. A drifted copy says the link could not be removed and to try again, for a refusal
  no retry clears, and never says to move the application back to Draft.
- ``JOB_AD_ALREADY_LINKED_CODE``, ``RESUME_ALREADY_LINKED_CODE`` and
  ``COVER_LETTER_ALREADY_LINKED_CODE``, one for each snapshot kind, are how
  ``utils/applications.js`` ``documentLinkFailure`` tells the 409 that
  ``POST /api/applications/{id}/documents`` answers a second link of a kind held once from that
  route's other 409s. The server named them one by one in S2-3c so that this tie could be made by
  name. The Documents section's link form reads them, and so does Mark as applied's link step. The
  Documents section checks a held kind itself before it uploads a file, so it meets these when it
  links an existing document, or when its list of links is stale. A drifted copy says the document
  could not be linked and to check the selection, which cannot help. It never says the application
  already holds one of that kind, that the link is removed only in Draft, or that nothing was
  changed.
- ``DOCUMENT_ALREADY_LINKED_CODE`` is how ``documentLinkFailure`` tells the same route's 409 for a
  document already on the application, whatever the kind sent. A drifted copy gives the same
  check-the-selection sentence and never says the document is already linked.
- ``TOO_MANY_DOCUMENTS_CODE`` is how ``documentLinkFailure`` tells the same route's 409 for an
  application already linking ``MAXIMUM_DOCUMENTS_PER_APPLICATION`` documents the caller reads. A
  drifted copy gives the check-the-selection sentence, which cannot help, and never says to remove a
  document to link another.
- ``MEETING_ALREADY_LINKED_CODE`` and ``TOO_MANY_MEETINGS_CODE`` are how the Calls and interviews
  section tells the two 409s of ``POST /api/applications/{id}/meetings`` apart, a meeting already
  linked and an application at ``MAXIMUM_MEETINGS_PER_APPLICATION``, and each from any other 409. A
  drifted copy says the call or interview could not be linked and to check the selection, and never
  says it is linked already, or to remove one to link another.

**CR-07 (S7-1g, 8 December 2026) adds a 403, and a fourth server module.** ``REGISTRATION_CLOSED_CODE``,
in ``frontend/src/constants.js``, is how the register page tells the 403 that ``POST /api/auth/register``
answers while registration is closed from any other 403, and only then replaces its form with its own
closed notice; it never reads the reply's ``detail``. A drifted copy reads the closed reply as an
ordinary refusal: the form stays, and its banner says the user lacks permission. The server's constant
is defined in ``apps/core/constants.py`` (S3-3), beside its sentence, and ``views.py`` only imports it,
so that module is in ``SERVER_MODULES`` for it. The copy lives in ``constants.js`` and not in
``api/auth.js`` because ``test_front_end_constants_agreement.py`` holds it there too, in its
``STRINGS``. It is listed in ``CLIENT_COPIES`` for the reason ``ACCOUNT_LOCKED_CODE`` is.

The slice's upload step reads ``INGESTION_IN_FLIGHT_CODE``, listed above, from ``api/ingestion.js``.
The Documents section's upload and Mark as applied's tell the upload's in-flight 429 from the rate
limit's by it (``utils/applications.js``, ``documentUploadFailure``), so it needed no new row.

**And the server's map of the three.** ``KIND_ALREADY_LINKED_CODES`` in ``application_views.py`` gives
each snapshot kind the code its 409 carries, and ``test_cr02_links.py`` holds its keys equal to
``SNAPSHOT_DOCUMENT_KINDS``. Every code in it must be a top-level constant of that module listed in
``CLIENT_COPIES``. Without that, a snapshot kind the server added, with a code of its own, would
pass the sweep and every row above while the page read its 409 as an ordinary refusal. The values
file's ``SNAPSHOT_DOCUMENT_KINDS`` tie would fail too, but it says nothing about codes.

**What this file does not hold: the status a code comes with.** Every screen branches on the status
first and on the code inside it (``use_status_route`` inside the 400 arm, every other code of the
application pages inside the 409 arm), so a route that kept its code and changed its status would be
read by the wrong arm while this test still passed. Each status is pinned on the server by the
route's own tests (``test_cr01_applications.py``, ``test_cr01_status.py``, ``test_cr01_contacts.py``,
``test_cr02_applied.py`` and, for S7-1d's eight, ``test_cr02_links.py``), and the front-end fixtures
pair each code with its status as ``docs/api-contract.md`` does; nothing ties the two sides'
pairings to each other.
"""

from __future__ import annotations

import ast
import functools
import re
from pathlib import Path

import pytest
from django.conf import settings

from apps.api import application_views, views
from apps.applications import models as application_models
from apps.core import constants as core_constants

FRONTEND_SOURCE = Path(settings.BASE_DIR) / "frontend" / "src"

# The modules a code's server constant may be defined in, and the only ones searched. A code
# resolves in the one whose own source assigns it, never in one that imports it.
SERVER_MODULES = [
    views,  # the platform's routes
    application_views,  # CallReady's application routes (CR-01, CR-02)
    application_models,  # CR-02's rule for Applied: JOB_AD_REQUIRED_CODE, which application_views imports
    core_constants,  # CR-07's REGISTRATION_CLOSED_CODE (S3-3), which views.py imports
]

# The client's copies the screens branch on, and the file each one is exported from. The server
# module is not listed: `_server_constant` finds the one in SERVER_MODULES that defines the code.
CLIENT_COPIES = [
    ("ASK_IN_FLIGHT_CODE", FRONTEND_SOURCE / "api" / "ask.js"),
    ("INGESTION_IN_FLIGHT_CODE", FRONTEND_SOURCE / "api" / "ingestion.js"),
    # D-123: the recording screen tells the in-flight 429 from the rate's, and the
    # disabled 503 from the unavailable one, by these.
    ("TRANSCRIPTION_IN_FLIGHT_CODE", FRONTEND_SOURCE / "api" / "transcriptions.js"),
    ("TRANSCRIPTION_DISABLED_CODE", FRONTEND_SOURCE / "api" / "transcriptions.js"),
    ("TRANSCRIPTION_UNAVAILABLE_CODE", FRONTEND_SOURCE / "api" / "transcriptions.js"),
    ("TRANSCRIPTION_BUSY_CODE", FRONTEND_SOURCE / "api" / "transcriptions.js"),
    # FR-02 and FR-03 (D-130): the sign-in page tells the locked account's 403 from any other
    # 403 by this, and only then runs the countdown from its `retry_after`.
    ("ACCOUNT_LOCKED_CODE", FRONTEND_SOURCE / "api" / "auth.js"),
    # CR-08 (S7-1b): the Applications page tells the create's 409 for an account at its cap from
    # any other 409 by this, and only then says to delete an application to add another.
    ("TOO_MANY_APPLICATIONS_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    # CR-08 (S7-1c): the application detail page tells the edit's 400 for a body naming `status`,
    # the status route's two 409s (its history cap, and Applied without the job ad's text) and the
    # contact cap's 409 each from any other refusal of its status by these.
    ("STATUS_ROUTE_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("TOO_MANY_STATUS_CHANGES_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("JOB_AD_REQUIRED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("TOO_MANY_CONTACTS_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    # CR-02 and CR-08 (S7-1d): the same page tells each 409 of the link routes from any other by
    # these: the snapshot lock on a removal, a second link of a snapshot kind (one code a kind), a
    # document or meeting linked already, and the two link caps.
    ("SNAPSHOT_LOCKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("JOB_AD_ALREADY_LINKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("RESUME_ALREADY_LINKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("COVER_LETTER_ALREADY_LINKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("DOCUMENT_ALREADY_LINKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("MEETING_ALREADY_LINKED_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("TOO_MANY_DOCUMENTS_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    ("TOO_MANY_MEETINGS_CODE", FRONTEND_SOURCE / "api" / "applications.js"),
    # CR-07 (S7-1g): the register page tells the register route's 403 while registration is closed
    # from any other 403 by this, and only then shows its closed notice in place of the form.
    ("REGISTRATION_CLOSED_CODE", FRONTEND_SOURCE / "constants.js"),
]

# `export const NAME_CODE = '...'`, a single-quoted string on one line, as both files write it.
EXPORTED_CODE = re.compile(r"^export const ([A-Z][A-Z0-9_]*_CODE) = ('(?:[^'\\]|\\.)*')\s*$", re.MULTILINE)


def _exported_codes(path: Path) -> dict[str, str]:
    """Every `*_CODE` string constant `path` exports, decoded. JS and Python agree on the
    escapes a single-quoted literal can hold, so Python's parser reads it safely."""
    source = path.read_text(encoding="utf-8")
    return {name: ast.literal_eval(literal) for name, literal in EXPORTED_CODE.findall(source)}


def _module_path(module) -> str:
    """`apps.api.views` as `apps/api/views.py`, for the failure messages."""
    return module.__name__.replace(".", "/") + ".py"


@functools.cache
def _names_assigned_in(module) -> frozenset[str]:
    """Every name `module`'s own source assigns at its top level. A name it imports is not one,
    so a code is found where it is written and not wherever it is borrowed."""
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = set()
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = statement.targets
        elif isinstance(statement, ast.AnnAssign):
            targets = [statement.target]
        else:
            continue
        names.update(target.id for target in targets if isinstance(target, ast.Name))
    return frozenset(names)


def _server_constant(name: str, client: str) -> tuple[str, str]:
    """The module of SERVER_MODULES that defines `name`, and the string the server sends for it.

    Exactly one module must assign it: none, and the client copies a code the server does not
    define; two, and a screen could equal one while a route sends the other. `client` says which
    copy asked, for the messages. The value is read from the imported module, as the views send it.
    """
    looked_in = ", ".join(_module_path(module) for module in SERVER_MODULES)
    defined_in = [module for module in SERVER_MODULES if name in _names_assigned_in(module)]
    if not defined_in:
        borrowed_by = [_module_path(module) for module in SERVER_MODULES if hasattr(module, name)]
        pytest.fail(
            f"{client}, and no server module defines {name}. Looked in {looked_in}."
            + (
                f" {', '.join(borrowed_by)} has it without assigning it at its top level (an import?): "
                "add the module that defines it to SERVER_MODULES."
                if borrowed_by
                else ""
            )
        )
    assert len(defined_in) == 1, (
        f"{client}, and {name} is defined in more than one server module: "
        f"{', '.join(_module_path(module) for module in defined_in)}. One defines it; the rest import it."
    )
    (module,) = defined_in
    server = getattr(module, name, None)
    assert isinstance(server, str), f"{_module_path(module)} defines {name} as {server!r}, not a string"
    return _module_path(module), server


@pytest.mark.parametrize(("name", "path"), CLIENT_COPIES, ids=[name for name, _ in CLIENT_COPIES])
def test_the_clients_copy_of_each_in_flight_code_equals_the_one_the_server_sends(name, path):
    if not path.exists():
        pytest.fail(
            f"{path} is missing. The screens read {name} from it; if it moved, point this "
            "test at the new file rather than deleting it."
        )
    client = _exported_codes(path)
    assert name in client, f"{name} is not exported from {path.name}; did it move or get renamed?"
    module, server = _server_constant(name, f"{path.name} exports {name}")
    assert client[name] == server, (
        f"{path.name} has {name} = {client[name]!r}, and {module} sends {server!r}. The screen "
        "would not tell the reply that carries it from another of the same status: an in-flight "
        "429 from the rate limit's, or a coded 400, 403 or 409 (the locked account, a cap, the "
        "status route, the job ad rule, a link already made, the snapshot lock) from any other."
    )


def test_every_kind_already_linked_code_the_server_sends_has_a_client_copy():
    """S2-3c named each snapshot kind's code so that the page's copy could be tied by name. The
    server's map is where a new kind would get its code, so each code in it must be a constant
    `application_views.py` assigns at its top level and that CLIENT_COPIES lists. The rows then hold
    the client's export of it to the same value."""
    sent = dict(application_views.KIND_ALREADY_LINKED_CODES)
    # Not vacuous: the map was read and gives a code to at least one kind.
    assert sent, f"application_views.KIND_ALREADY_LINKED_CODES was read as {sent}"
    listed = {name for name, _ in CLIENT_COPIES}
    for kind, code in sent.items():
        named = sorted(
            name
            for name in _names_assigned_in(application_views)
            if name.endswith("_CODE") and getattr(application_views, name, None) == code
        )
        assert named, (
            f"application_views.KIND_ALREADY_LINKED_CODES sends {code!r} for {kind!r}, and no top-level "
            "*_CODE constant of apps/api/application_views.py holds it. Assign it by name, as S2-3c "
            "did for the three, so that the page's copy can be tied to it."
        )
        assert set(named) & listed, (
            f"application_views.KIND_ALREADY_LINKED_CODES sends {code!r} for {kind!r} ({', '.join(named)}), "
            "and CLIENT_COPIES lists no copy of it. The application detail page would read that 409 as "
            "an ordinary refusal: export the code from frontend/src/api/applications.js, give it a "
            "sentence, and list it here."
        )


def test_every_code_the_client_exports_is_a_server_constant_with_the_same_value():
    # A list, not a dict by name, so a code exported from two files is checked in both.
    exported = []
    for path in sorted(FRONTEND_SOURCE.rglob("*.js")) + sorted(FRONTEND_SOURCE.rglob("*.jsx")):
        for name, value in _exported_codes(path).items():
            exported.append((name, value, path.relative_to(FRONTEND_SOURCE).as_posix()))

    # Not vacuous: the sweep finds every copy the screens branch on.
    assert {name for name, _ in CLIENT_COPIES} <= {name for name, _, _ in exported}

    defining_modules = set()
    for name, value, where in exported:
        module, server = _server_constant(name, f"frontend/src/{where} exports {name} = {value!r}")
        assert server == value, f"frontend/src/{where} exports {name} = {value!r}; {module} has {server!r}"
        defining_modules.add(module)

    # Nor is SERVER_MODULES: each module named defines a code the client exports, so no module is
    # searched that holds none.
    unused = {_module_path(module) for module in SERVER_MODULES} - defining_modules
    assert not unused, f"SERVER_MODULES names {sorted(unused)}, and no code the client exports is defined there"
