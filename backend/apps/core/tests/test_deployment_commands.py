"""The two commands the backup and the restore run inside the server (CallReady S3-4a, CR-07).

``deployment_fingerprint`` prints what a backup must match before it is restored (D-131): the
provider, the embedding model, the stored width of each vector column, the models the rows were
embedded by, the migrations, and row counts. ``after_restore --confirm`` deletes every device token
and every session after a restore (C-02). ``deploy/ops.py`` runs both through ``docker compose``;
``apps/core/tests/test_hosted_operations.py`` tests that script.

They are management commands, not endpoints, so no session reaches them and no dual-role case is
owed (``backend/CLAUDE.md`` section 8 counts protected endpoints). Each prints counts and the names
and values of four provider settings only, never an address, a file name, a secret or the content
of a row; the tests below put a recognisable value in each of those places and look for it.

``call_command`` runs no system checks, as the commands would in a container; ``ops.py`` relies on
the checks only to stop a command early.
"""

import io
import json

import pytest
from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.utils import timezone

from apps.ai.prefixes import configured_embedding_model
from apps.applications.device_tokens import issue_device_token
from apps.applications.models import DeviceToken
from apps.core.constants import APPLICANT_ROLE_NAME, SOURCE_TYPES
from apps.core.management.commands import deployment_fingerprint as fingerprint_module
from apps.documents.models import ContentChunk, Document
from apps.retrieval.models import KnowledgeGap

DOCUMENT_SOURCE = SOURCE_TYPES[0]
# Values that must never appear in either command's output.
MARKED_TITLE = "Marked title 7Q3"
MARKED_FILE_NAME = "marked-file-name-7Q3.txt"
MARKED_CHUNK_TEXT = "Marked chunk text 7Q3."
MARKED_DEVICE_NAME = "Marked device 7Q3"
MARKED_DB_PASSWORD = "marked-db-password-7Q3"


def fingerprint_output() -> tuple[str, dict]:
    out = io.StringIO()
    call_command("deployment_fingerprint", stdout=out)
    text = out.getvalue()
    return text, json.loads(text)


def make_chunk(document, model, index=0, text="A passage."):
    return ContentChunk.objects.create(
        source_type=DOCUMENT_SOURCE,
        source_id=document.id,
        chunk_index=index,
        chunk_text=text,
        embedding=[0.0] * settings.EMBEDDING_DIMENSION,
        embedding_model=model,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        visible_to_roles=list(document.visible_to_roles),
    )


# ``media_root``, the folder the stored files go to, is backend/conftest.py's autouse fixture.


# --- deployment_fingerprint ------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_fingerprint_is_one_line_of_json_with_the_provider_settings():
    text, data = fingerprint_output()

    assert text.count("\n") == 1 and text.endswith("\n")
    assert data["format"] == 1
    assert data["database"] == connection.settings_dict["NAME"]
    assert data["ai_provider"] == settings.AI_PROVIDER
    assert data["embedding_model"] == configured_embedding_model()
    assert data["embedding_dimension"] == settings.EMBEDDING_DIMENSION
    assert data["postgres_version"] == connection.pg_version
    assert data["pgvector_version"]


@pytest.mark.django_db
def test_the_fingerprint_reads_each_vector_columns_width_from_the_database():
    _, data = fingerprint_output()

    assert data["vector_columns"] == {
        ContentChunk._meta.db_table: settings.EMBEDDING_DIMENSION,
        KnowledgeGap._meta.db_table: settings.EMBEDDING_DIMENSION,
    }


@pytest.mark.django_db
def test_the_fingerprint_counts_rows_by_the_model_that_embedded_them(document):
    make_chunk(document, "voyage-4", 0)
    make_chunk(document, "voyage-4", 1)
    make_chunk(document, "another-model", 2)
    now = timezone.now()
    KnowledgeGap.objects.create(subject="A subject", occurrence_count=1, first_seen_at=now, last_seen_at=now,
                                embedding_model="")

    _, data = fingerprint_output()

    assert data["row_models"] == {
        ContentChunk._meta.db_table: {"another-model": 1, "voyage-4": 2},
        KnowledgeGap._meta.db_table: {},  # a row with no model is not counted, as ai.W003 does not
    }


@pytest.mark.django_db
def test_a_table_not_created_yet_is_left_out_of_the_widths_and_the_models():
    tables = set(connection.introspection.table_names()) - {KnowledgeGap._meta.db_table}

    widths, row_models = fingerprint_module._vector_columns(tables)

    assert set(widths) == {ContentChunk._meta.db_table}
    assert set(row_models) == {ContentChunk._meta.db_table}


@pytest.mark.django_db
def test_the_fingerprint_lists_applied_and_available_migrations():
    _, data = fingerprint_output()
    on_disk = MigrationLoader(None, ignore_no_migrations=True).disk_migrations

    assert data["migrations_available"] == sorted(f"{app}.{name}" for app, name in on_disk)
    assert data["migrations_applied"] == sorted(data["migrations_applied"])
    assert set(data["migrations_applied"]) <= set(data["migrations_available"])
    assert "applications.0005_seed_delete_own_documents" in data["migrations_applied"]


@pytest.mark.django_db
def test_the_fingerprint_counts_the_rows_of_every_table(employee, administrator, document):
    _, data = fingerprint_output()

    assert set(data["table_rows"]) == set(connection.introspection.table_names())
    assert data["table_rows"]["users"] == 2
    assert data["table_rows"][Document._meta.db_table] == 1


@pytest.mark.django_db
def test_the_fingerprint_counts_named_files_and_those_missing_from_the_media_folder(employee, media_root):
    present = Document(title="Present", file_type="txt", uploaded_by=employee,
                       visible_to_roles=[APPLICANT_ROLE_NAME])
    present.file_path.save("present.txt", ContentFile(b"present"), save=True)
    Document.objects.create(title="Missing", file_type="txt", uploaded_by=employee,
                            visible_to_roles=[APPLICANT_ROLE_NAME], file_path="documents/gone/missing.txt")
    Document.objects.create(title="Outside", file_type="txt", uploaded_by=employee,
                            visible_to_roles=[APPLICANT_ROLE_NAME], file_path="../outside.txt")
    Document.objects.create(title="No file", file_type="txt", uploaded_by=employee,
                            visible_to_roles=[APPLICANT_ROLE_NAME])
    employee.picture.save("face.png", ContentFile(b"png"), save=True)

    _, data = fingerprint_output()

    # Two stored and present (the document and the picture), two named and absent, one with no file.
    assert data["media_files"] == {"referenced": 4, "missing": 2}


@pytest.mark.django_db
def test_the_fingerprint_shows_no_address_file_name_secret_or_row_content(employee, media_root, monkeypatch):
    document = Document(title=MARKED_TITLE, file_type="txt", uploaded_by=employee,
                        visible_to_roles=[APPLICANT_ROLE_NAME])
    document.file_path.save(MARKED_FILE_NAME, ContentFile(b"text"), save=True)
    make_chunk(document, "voyage-4", text=MARKED_CHUNK_TEXT)

    live_password = connection.settings_dict.get("PASSWORD")
    connection.ensure_connection()
    monkeypatch.setitem(settings.DATABASES["default"], "PASSWORD", MARKED_DB_PASSWORD)
    monkeypatch.setitem(connection.settings_dict, "PASSWORD", MARKED_DB_PASSWORD)

    text, data = fingerprint_output()

    for value in (
        employee.email,
        MARKED_TITLE,
        MARKED_FILE_NAME,
        MARKED_CHUNK_TEXT,
        settings.SECRET_KEY,
        MARKED_DB_PASSWORD,
    ):
        assert value not in text, value
    if live_password:
        without_database_name = json.dumps(
            {key: val for key, val in data.items() if key != "database"},
            sort_keys=True,
            separators=(",", ":"),
        )
        assert live_password not in without_database_name


# --- after_restore ------------------------------------------------------------------------------------


@pytest.fixture
def signed_in_everywhere(employee, administrator):
    """A device token for each account and two sessions."""
    now = timezone.now()
    issue_device_token(employee, MARKED_DEVICE_NAME, now=now)
    issue_device_token(administrator, "Another device", now=now)
    for user in (employee, administrator):
        session = SessionStore()
        session["_auth_user_id"] = str(user.pk)
        session.create()
    return employee, administrator


@pytest.mark.django_db
def test_after_restore_refuses_without_confirm_and_deletes_nothing(signed_in_everywhere):
    with pytest.raises(CommandError, match="--confirm"):
        call_command("after_restore", stdout=io.StringIO())

    assert DeviceToken.objects.count() == 2
    assert Session.objects.count() == 2


@pytest.mark.django_db
def test_after_restore_deletes_every_device_token_and_every_session(signed_in_everywhere, document):
    out = io.StringIO()

    call_command("after_restore", "--confirm", stdout=out)

    assert DeviceToken.objects.count() == 0
    assert Session.objects.count() == 0
    assert out.getvalue().splitlines() == [
        f"database: {connection.settings_dict['NAME']}",
        "device tokens deleted: 2",
        "sessions deleted: 2",
    ]
    # Nothing else is touched.
    assert Document.objects.filter(pk=document.pk).exists()
    assert set(signed_in_everywhere[0].__class__.objects.values_list("email", flat=True)) == {
        user.email for user in signed_in_everywhere
    }


@pytest.mark.django_db
def test_after_restore_names_no_account_device_or_session(signed_in_everywhere):
    out = io.StringIO()
    keys = list(Session.objects.values_list("session_key", flat=True))

    call_command("after_restore", "--confirm", stdout=out)

    for value in (*[user.email for user in signed_in_everywhere], MARKED_DEVICE_NAME, *keys):
        assert value not in out.getvalue(), value


@pytest.mark.django_db
def test_after_restore_on_an_empty_database_deletes_nothing_and_says_so():
    out = io.StringIO()

    call_command("after_restore", "--confirm", stdout=out)

    assert out.getvalue().splitlines()[1:] == ["device tokens deleted: 0", "sessions deleted: 0"]
