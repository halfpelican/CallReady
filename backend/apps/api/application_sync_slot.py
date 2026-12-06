"""The sync's two slots (CR-06, S3-2b): one sync in flight per user, and MAXIMUM_SYNCS_IN_FLIGHT, one,
on the whole server (Benjamin's ruling 1 on the measurement, C-12, "Addition, S3-2b"; C-21, ruling 5).
Named ``application_*.py``, as CallReady's modules in this package are, so that the scan of
CallReady's code for role names (``apps/applications/tests/test_links.py``) reads this one too.

**Why.** At the account limits one sync builds a reply of 108,814,001 bytes and raised the server
process's memory by about 1 GB while it did (measured at S3-2b). The ``sync`` rate counts requests
as they arrive, so before these slots ten could run at once. Two at once gained no speed, and
peaked at 1,919 MB together where one had peaked at 1,135 MB.

**The mechanism is the transcription slots'** (``apps/api/transcription_slot.py``): ``cache.add`` on
the default cache, a fresh token for each take, and a release that deletes a key only while it
still holds that token. The per-user key and the server's keys are their own, so a user's sync
never waits on their ask, ingestion or transcription.

**Why one process makes this sound.** ``cache.add`` writes only when the key is absent, and is
atomic because the default cache is a per-process ``LocMemCache`` (``CACHES``), which takes a lock
around it. The hosted server runs one Waitress process with 24 threads, and stays one until a shared
cache exists (C-21, "What S3-2a built and measured", "The worker count"; ``deploy/compose.yml``).
**A second process would break both limits**: each process would hold its own slots, so a user
could have one sync in flight per process, and the server one per process, which is the memory the
whole-server figure is there to bound. A restart empties the slots, as it empties the rate
counters.

**When the slots are released** is ``application_sync.SyncView``'s and ``SyncResponse``'s: once the
reply has been handed over, not when the view returns. That module's docstring says where and why.

**When the response that leaves is another one** (``ReleaseSyncSlotsMiddleware``, below). ``get``
also keeps its slots on the request. Code that runs after the view can put another response in the
sync's place: a later middleware that raises, so that Django answers for the exception instead (a
database failure while the session is read or saved, answered 500; Django's ``SessionInterrupted``,
raised from the session middleware's ``process_response`` when a live session's row is gone at the
save, answered 400), or one that returns a response of its own. The sync's response is then never
closed. So a
middleware second in ``MIDDLEWARE``, directly below ``NeverCacheApiMiddleware``, looks at the
response that comes back up, and releases the request's slots unless that response is the
``SyncResponse`` holding them, which releases them at its close.
``security-reviewer`` found the gap in S3-2b: a session cookie holding a NUL made the session
middleware fail after the view, and both slots stayed held for the timeout.

**What can still miss the release, and the timeout.** Every path the view, the response and that
middleware own releases. What can still miss it: the process being killed or dying before the
release runs; a server that never closes the response it was handed; the one middleware above this
one, ``config.middleware.NeverCacheApiMiddleware``, raising after the view, where its only work is
adding cache headers; and Django's WSGI handler failing after the middleware stack has returned the
sync's response and before the server has it (``BaseHandler.get_response`` and
``WSGIHandler.__call__`` build the status line and the headers and call ``start_response`` with
nothing around them, so the response is never handed over or closed). A restart empties the slots
in the first case, since they live in the process's own cache; the timeout
(``SYNC_SLOT_TIMEOUT_SECONDS``) covers the other three.
``ask_slot.py``'s note on the two-step release (read, then delete) holds here too.
"""

import uuid

from django.core.cache import cache

from apps.core.constants import (
    MAXIMUM_SYNCS_IN_FLIGHT,
    SYNC_BUSY_CODE,
    SYNC_IN_FLIGHT_CODE,
    SYNC_SLOT_TIMEOUT_SECONDS,
)


def sync_slot_key(user) -> str:
    """The cache key of this user's slot. Distinct from the ask's, the ingestion's, the
    transcription's and DRF's ``throttle_<scope>_<ident>``."""
    return f"sync_in_flight_{user.pk}"


def sync_server_slot_key(index: int) -> str:
    return f"sync_server_slot_{index}"


def take_user_slot(user) -> str | None:
    """Take this user's slot and return its token, or None if a sync of theirs holds it."""
    token = uuid.uuid4().hex
    if cache.add(sync_slot_key(user), token, timeout=SYNC_SLOT_TIMEOUT_SECONDS):
        return token
    return None


def take_server_slot() -> tuple[int, str] | None:
    """Take a free server slot and return it, or None when every one is held."""
    token = uuid.uuid4().hex
    for index in range(MAXIMUM_SYNCS_IN_FLIGHT):
        if cache.add(sync_server_slot_key(index), token, timeout=SYNC_SLOT_TIMEOUT_SECONDS):
            return index, token
    return None


def release_if_held(key: str, token: str) -> None:
    """Delete ``key``, but only while it still holds ``token``."""
    if cache.get(key) == token:
        cache.delete(key)


class SyncSlots:
    """The two slots one sync holds, released together, once. A second ``release()`` does nothing,
    so the paths that may each reach it (the response's close, a failed render, a failed build)
    cannot free a slot another sync has since taken."""

    def __init__(self, user, user_token: str, server_slot: tuple[int, str]):
        self.user = user
        self.user_token = user_token
        self.server_slot = server_slot
        self.released = False

    def release(self) -> None:
        if self.released:
            return
        self.released = True
        index, token = self.server_slot
        release_if_held(sync_server_slot_key(index), token)
        release_if_held(sync_slot_key(self.user), self.user_token)


def take_sync_slots(user) -> SyncSlots | str:
    """This user's slot, then a server slot. Returns the held ``SyncSlots``, or the code of the
    refusal: ``SYNC_IN_FLIGHT_CODE`` when a sync of this user's holds their slot, ``SYNC_BUSY_CODE``
    when every server slot is held, in which case this user's slot is given back at once."""
    user_token = take_user_slot(user)
    if user_token is None:
        return SYNC_IN_FLIGHT_CODE
    server_slot = take_server_slot()
    if server_slot is None:
        release_if_held(sync_slot_key(user), user_token)
        return SYNC_BUSY_CODE
    return SyncSlots(user, user_token, server_slot)


# The request attribute ``SyncView.get`` keeps its ``SyncSlots`` under, for the middleware below.
SYNC_SLOTS_ATTRIBUTE = "callready_sync_slots"


def keep_on_request(request, slots: SyncSlots) -> None:
    """Keep ``slots`` on ``request``, Django's own request object, which the middleware sees."""
    setattr(request, SYNC_SLOTS_ATTRIBUTE, slots)


class ReleaseSyncSlotsMiddleware:
    """Release a sync's slots when the response that comes back up the middleware stack is not the
    ``SyncResponse`` holding them (the module docstring's "When the response that leaves is another
    one"). In ``MIDDLEWARE`` directly below ``NeverCacheApiMiddleware``, so every other middleware
    runs inside it.

    Django turns an exception raised below it into a response before it gets here, so it sees a
    response either way; an exception that still reaches it releases too, and is raised again.
    Every other request carries no slots and passes through untouched.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            response = self.get_response(request)
        except BaseException:
            self.release_unless_held_by(request, None)
            raise
        self.release_unless_held_by(request, response)
        return response

    @staticmethod
    def release_unless_held_by(request, response) -> None:
        slots = getattr(request, SYNC_SLOTS_ATTRIBUTE, None)
        if slots is not None and getattr(response, "sync_slots", None) is not slots:
            slots.release()
