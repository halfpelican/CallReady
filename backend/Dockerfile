# CallReady backend image for Cloud Run (linux/amd64).
# Build from backend/:  docker build -t callready-backend .
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# Unprivileged account that runs the server. It has no home directory or
# login shell, and cannot write to the code installed below.
RUN groupadd --gid 10001 callready \
 && useradd --uid 10001 --gid callready --no-create-home \
        --shell /usr/sbin/nologin callready

# Runtime dependencies only. Copied before the code so this layer is cached
# until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

USER callready

EXPOSE 8080

# Cloud Run tells the container which port to listen on through $PORT
# (8080 unless configured otherwise). Exec-form CMD does not expand
# variables, so a shell expands it, then `exec` replaces the shell with
# uvicorn so uvicorn is PID 1 and receives SIGTERM for graceful shutdown.
# 0.0.0.0, not 127.0.0.1, so traffic from outside the container reaches it.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8080}\""]
