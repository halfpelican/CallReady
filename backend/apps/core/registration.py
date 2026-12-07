"""Whether registration is open (CallReady S3-3, CR-07, C-06).

One function, read by every place that depends on the answer, so they cannot disagree:
``POST /api/auth/register`` (apps/api/views.py ``RegisterView``), ``GET /api/auth/lockout-policy``'s
``registration_open`` (``LockoutPolicyView``) and the hosted start-up check, ``hosted.E007``
(apps/core/checks.py).
"""

from django.conf import settings


def registration_is_open() -> bool:
    """``True`` only when ``settings.REGISTRATION_OPEN`` is the boolean ``True``.

    Read from ``django.conf.settings`` at each call, never captured at import, so a test's override
    applies to the next request. ``config/settings.py`` always gives a boolean, off unless the
    environment opens it. Any other value, such as a string an override might give, counts as
    closed, and so does a settings module that does not define the name.
    """
    return getattr(settings, "REGISTRATION_OPEN", False) is True
