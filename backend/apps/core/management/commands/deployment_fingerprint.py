"""``python manage.py deployment_fingerprint``: what a backup must match before it is restored (CallReady S3-4a).

A database keeps the AI provider it was set up with (D-131). No table names the provider. The
database records it in two places only: the width the first ``migrate`` gave the two vector
columns (``apps/core/vector_columns.py``), and the embedding model each chunk and knowledge-gap
entry was embedded with. The provider and the model themselves are settings, from the server's
environment. ``deploy/ops.py backup`` runs this command, with ``--skip-checks``, in a one-off server
container while the server is paused, and writes its output into the backup's ``manifest.json``,
once its database name matches the database container's and its count of tables matches the
dump's; ``deploy/ops.py restore`` runs it in a one-off container on the target server before
anything is written, and refuses a target whose provider, embedding model or width differ, or whose
code lacks a migration the backup has applied. It runs it again after the restore and compares the
row counts (``docs/deployment.md``, "Restore").

**What it prints: one line of JSON, and nothing else on standard output.** Names of settings, the
values of the four provider settings below, counts, version numbers and migration names. Never an
email address, a file name, a secret, or the content of any row. The fields:

- ``format``: 1.
- ``database``: the database's name, from ``DATABASES``.
- ``ai_provider``, ``embedding_model`` (``configured_embedding_model()``, the name the provider
  records on each row it embeds), ``embedding_dimension`` (``EMBEDDING_DIMENSION``) and, for
  information only, ``chat_model``.
- ``vector_columns``: each vector column's stored width, keyed by table. A table not created yet is
  left out; an unsized column is ``null``.
- ``row_models``: for each of those tables that exists, how many rows each embedding model wrote.
  Rows with no model are not counted, as the start-up check does not count them (ai.W003).
- ``migrations_applied``: every migration the database records as applied, ``app.name``, sorted.
  Empty before the first ``migrate``.
- ``migrations_available``: every migration this code holds, the same form.
- ``table_rows``: the number of rows in every table of the database.
- ``media_files``: how many stored files the database names (documents' originals and profile
  pictures, the two file fields), and how many of those are not in the media folder. Counts only.
- ``postgres_version`` and ``pgvector_version``: the server's and the extension's.

It keeps Django's system checks, as every project command does, so the hosted refusals and the
provider checks run first: a database set up for another provider stops it (ai.E005), and a warning
is written to standard error, never to standard output. ``backup`` passes ``--skip-checks``, because
with the provider's keys set the provider check calls the provider, and nothing calls it while the
server is paused (the reviews of S3-4a, round 2).
"""

import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import SuspiciousFileOperation
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import Count

from apps.core.vector_columns import NoSuchColumn, stored_width

FORMAT = 1


def _vector_models():
    from apps.documents.models import ContentChunk
    from apps.retrieval.models import KnowledgeGap

    return (ContentChunk, KnowledgeGap)


def _file_fields():
    """Every model field whose value names a file in the media folder: (model, field name)."""
    from apps.documents.models import Document

    return ((Document, "file_path"), (get_user_model(), "picture"))


def _table_rows(tables) -> dict:
    counts = {}
    with connection.cursor() as cursor:
        for table in sorted(tables):
            cursor.execute(f"SELECT count(*) FROM {connection.ops.quote_name(table)}")
            counts[table] = cursor.fetchone()[0]
    return counts


def _vector_columns(tables) -> tuple[dict, dict]:
    widths, row_models = {}, {}
    for model in _vector_models():
        table = model._meta.db_table
        if table not in tables:
            continue
        try:
            widths[table] = stored_width(model)
        except NoSuchColumn:
            continue
        rows = (
            model.objects.exclude(embedding_model="")
            .values("embedding_model")
            .annotate(rows=Count("pk"))
            .order_by("embedding_model")
        )
        row_models[table] = {row["embedding_model"]: row["rows"] for row in rows}
    return widths, row_models


def _media_files(tables) -> dict:
    referenced = missing = 0
    for model, field_name in _file_fields():
        if model._meta.db_table not in tables:
            continue
        storage = model._meta.get_field(field_name).storage
        for name in model.objects.exclude(**{field_name: ""}).values_list(field_name, flat=True).iterator():
            referenced += 1
            try:
                present = storage.exists(name)
            except SuspiciousFileOperation:
                # A name that would resolve outside the media folder is never served (D-05), so it
                # counts as missing, and is not named.
                present = False
            if not present:
                missing += 1
    return {"referenced": referenced, "missing": missing}


def _pgvector_version():
    with connection.cursor() as cursor:
        cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        row = cursor.fetchone()
    return row[0] if row else None


def _chat_model() -> str:
    if settings.AI_PROVIDER == "anthropic":
        return settings.ANTHROPIC_MODEL
    return settings.FLM_CHAT_MODEL


def fingerprint() -> dict:
    """The fields the module docstring lists, as a dictionary."""
    from apps.ai.prefixes import configured_embedding_model

    connection.ensure_connection()
    tables = set(connection.introspection.table_names())
    widths, row_models = _vector_columns(tables)
    applied = MigrationRecorder(connection).applied_migrations()
    available = MigrationLoader(None, ignore_no_migrations=True).disk_migrations
    return {
        "format": FORMAT,
        "database": connection.settings_dict["NAME"],
        "ai_provider": settings.AI_PROVIDER,
        "embedding_model": configured_embedding_model(),
        "embedding_dimension": settings.EMBEDDING_DIMENSION,
        "chat_model": _chat_model(),
        "vector_columns": widths,
        "row_models": row_models,
        "migrations_applied": sorted(f"{app}.{name}" for app, name in applied),
        "migrations_available": sorted(f"{app}.{name}" for app, name in available),
        "table_rows": _table_rows(tables),
        "media_files": _media_files(tables),
        "postgres_version": connection.pg_version,
        "pgvector_version": _pgvector_version(),
    }


class Command(BaseCommand):
    help = (
        "Print, as one line of JSON, the provider, embedding model and widths a backup must match, "
        "with migration names and row counts (CallReady S3-4a, D-131). Counts and setting names "
        "only: no address, file name, secret or row content."
    )

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(fingerprint(), sort_keys=True, separators=(",", ":")))
