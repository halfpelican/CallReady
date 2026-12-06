"""WSGI entry point."""

import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

# CallReady S3-2a (CR-07, C-21): the hosted configuration does not serve on an unsafe value.
# Waitress runs no Django system check, so a server started without the container's entrypoint
# check, such as `python -m waitress`, or any command run with `--entrypoint` set to skip the
# entrypoint, would otherwise serve whatever the environment says. With CALLREADY_HOSTED on, the `hosted` checks run here, and an Error raises
# ImproperlyConfigured: importing this module fails and no application is handed to the server.
# With the flag off, the default in development and in the test suite, nothing more happens.
if settings.CALLREADY_HOSTED:
    from apps.core.checks import refuse_to_serve_an_unsafe_hosted_configuration

    refuse_to_serve_an_unsafe_hosted_configuration()
