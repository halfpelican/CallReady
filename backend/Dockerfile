# The server's image (CallReady S3-2a, CR-07; C-03, C-21). Build context: backend/.
#
# Two stages. The first builds the single-page app from frontend/ with Node. The second is the
# server: Python 3.12, the pinned requirements, the server code and the built app, run as a user
# that is not root. deploy/compose.yml builds it and gives it its command; deploy/README.md has
# the commands.
#
# What the image does not hold (.dockerignore): no .env, no media, no logs, no email outbox, no
# demo-data/, no .venv, no node_modules, no tests. The demo set is mounted read-only by a one-off
# command when it is wanted (deploy/README.md).
#
# Tags pinned as C-21 finding 8 gives them, each checked on Docker Hub on 5 December 2026.

FROM node:24.23.0-trixie-slim AS spa
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


FROM python:3.12.16-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

# The user the server runs as. A fixed number, so a rebuilt image owns the same volumes.
RUN groupadd --gid 10001 callready \
    && useradd --no-log-init --uid 10001 --gid callready \
       --create-home --home-dir /home/callready --shell /usr/sbin/nologin callready

WORKDIR /app/backend

COPY requirements.txt ./
RUN pip install -r requirements.txt

# The server code, owned by root and read-only to the server's user. BASE_DIR is /app/backend,
# so demo-data/ would be /app/demo-data, where the one-off load mounts it.
COPY manage.py ./
COPY config/ config/
COPY apps/ apps/
# One file of scripts/: classify_documents, summarise_documents and summarise_meetings import
# scripts.measurement_record at module level, for C-10's protected-database guard. Without it the
# three commands fail to import (checked at S3-2a, C-21). Nothing else in scripts/ is needed.
COPY scripts/measurement_record.py scripts/measurement_record.py
COPY deploy/server-entrypoint.sh deploy/server-entrypoint.sh
# The built app, where SPA_DIST_DIR's default (BASE_DIR / "frontend" / "dist") finds it.
COPY --from=spa /build/frontend/dist frontend/dist

# The folders the named volumes are mounted on: uploaded originals, the four log files and the
# reset emails' file outbox (deploy/compose.yml points MEDIA_ROOT, the log paths and
# EMAIL_FILE_PATH here). Made here and given to the server's user, so a new volume starts with
# that owner.
RUN chmod 0755 deploy/server-entrypoint.sh \
    && mkdir -p /srv/callready/media /srv/callready/logs /srv/callready/outbox \
    && chown -R callready:callready /srv/callready

USER callready

# No EXPOSE: nothing about the server's own port is advertised, so `docker run -P` publishes
# nothing. Only the proxy publishes a port (C-03).

# Exec form, so the stop signal reaches the process. The entrypoint runs Django's checks before
# Waitress and then replaces itself with the command (deploy/server-entrypoint.sh).
ENTRYPOINT ["/app/backend/deploy/server-entrypoint.sh"]
# The command, Waitress with its flags, is deploy/compose.yml's: it names the proxy's fixed address.
CMD ["python", "manage.py", "check"]
