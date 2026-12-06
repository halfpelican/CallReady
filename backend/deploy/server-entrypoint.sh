#!/bin/sh
# The server container's entrypoint (CallReady S3-2a, C-21).
#
# Waitress runs no Django system checks. When the command is Waitress's, by name or by a path
# ending in it, this first runs `manage.py check`, which runs every registered check and prints
# each warning and error. An Error makes it exit with status 1, and `set -e` then ends this script,
# and the container, before Waitress is started.
#
# This is the readable first stop, not the only one: config/wsgi.py runs the hosted configuration's
# checks itself when CALLREADY_HOSTED is on, so `python -m waitress` or any other way of serving
# config.wsgi:application refuses too (apps/core/checks.py).
#
# Any other command, such as migrate or load_demo_data, is run as given. Django runs its checks
# before most management commands; shell and dbshell are among those it does not.
#
# `exec` replaces this shell with the command, so Waitress is the container's first process and
# receives the stop signal itself (stop_signal: SIGINT in deploy/compose.yml; C-21 finding 7).
set -eu

case "${1:-}" in
    waitress-serve | */waitress-serve)
        python manage.py check
        ;;
esac

exec "$@"
