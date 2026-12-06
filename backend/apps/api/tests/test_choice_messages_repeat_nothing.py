"""CallReady S3-2c (C-13, the S3-2 and S3-5 row): no choice field in the API repeats the value it
refuses.

DRF's ``ChoiceField`` (and its subclasses ``MultipleChoiceField`` and ``FilePathField``) refuses a
value outside its list with ``'"{input}" is not a valid choice.'``. A value holding a lone surrogate
then cannot be encoded into the reply, and Django answered 500: S2-2 on the applications routes,
S3-2c on eleven of the platform's own fields (``test_lone_surrogate_replies.py``). Each now answers
``NOT_A_CHOICE_MESSAGE``, which repeats nothing. A related field's ``does_not_exist`` message repeats
the value the same way (``Invalid pk "{pk_value}"``, ``{slug_name}={value}``), so a writable one is
held to the same rule; none exists today.

Two checks, because a field can be built in two ways:

- **Every field of every serializer** defined under ``apps/``, each serializer instantiated with no
  arguments, list children and nested serializers included. This is the only check that sees the fields a
  ``ModelSerializer`` builds from a model's ``choices``.
- **Every call that builds a choice field** in a production module under ``apps/``, wherever it is,
  inside a serializer class or not (``_TrimmedChoiceField(...)`` is one). Each must pass
  ``error_messages``, the way every one of them does today. The scan knows a choice field by the
  name called ending in ``ChoiceField``, as ``ChoiceField``, ``MultipleChoiceField`` and the project's
  ``_TrimmedChoiceField`` do. ``FilePathField``, which nothing under ``apps/`` uses, and a subclass
  named otherwise would be seen by the first check only, inside a serializer.

Each check is itself shown to fail on the shape it must catch before it is trusted (D-36).
"""

import ast
from pathlib import Path

import pytest
from rest_framework import serializers

from apps.api.serializers import NOT_A_CHOICE_MESSAGE

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
APPS_DIRECTORY = REPOSITORY_ROOT / "apps"

# The placeholders through which DRF's messages repeat what was sent.
ECHOING_PLACEHOLDERS = ("{input}", "{pk_value}", "{value}")


def _echoing_messages(field) -> list[str]:
    """The keys of ``field``'s error messages that would repeat the value it refuses."""
    if getattr(field, "read_only", False):
        return []
    keys = []
    if isinstance(field, serializers.ChoiceField):
        keys.append("invalid_choice")
    if isinstance(field, serializers.RelatedField):
        keys.append("does_not_exist")
    return [key for key in keys
            if any(placeholder in str(field.error_messages.get(key, "")) for placeholder in ECHOING_PLACEHOLDERS)]


def _walk(fields, prefix=""):
    for name, field in fields.items():
        path = f"{prefix}{name}"
        yield path, field
        if isinstance(field, (serializers.ListField, serializers.DictField)) and field.child is not None:
            yield from _walk({"[child]": field.child}, f"{path}.")
        if isinstance(field, serializers.ListSerializer):
            yield from _walk(field.child.fields, f"{path}[].")
        elif isinstance(field, serializers.Serializer):
            yield from _walk(field.fields, f"{path}.")
        if isinstance(field, serializers.ManyRelatedField):
            yield f"{path}[]", field.child_relation


def echoing_fields(serializer_class) -> list[str]:
    """``"Class.path: key"`` for each field of ``serializer_class`` whose refusal repeats its value."""
    found = []
    for path, field in _walk(serializer_class().fields):
        for key in _echoing_messages(field):
            found.append(f"{serializer_class.__qualname__}.{path}: {key}")
    return found


def project_serializers():
    """Every serializer class defined in a production module under ``apps/``. The URL conf imports
    every view module, and through them every serializer module."""
    from django.urls import get_resolver

    get_resolver().url_patterns  # noqa: B018 (imports the views)
    seen, stack = [], list(serializers.BaseSerializer.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        module = cls.__module__
        if module.startswith("apps.") and ".tests" not in module and cls not in seen:
            seen.append(cls)
    # A ModelSerializer without a Meta is a base for others and cannot build its fields; the classes
    # built on it are walked (ApplicationWriteSerializer, under ApplicationCreateSerializer and
    # ApplicationEditSerializer).
    seen = [cls for cls in seen if not (issubclass(cls, serializers.ModelSerializer) and not hasattr(cls, "Meta"))]
    return sorted(seen, key=lambda cls: (cls.__module__, cls.__qualname__))


def test_the_walk_finds_the_serializers_the_eleven_fields_live_in():
    names = {cls.__qualname__ for cls in project_serializers()}

    assert {"ClassificationConfirmSerializer", "ProposedTagSerializer", "ProposedTagRejectSerializer",
            "TagCreateSerializer", "TagApplySerializer", "MeetingIngestSerializer", "DocumentUploadSerializer",
            "DocumentBrowseQuerySerializer", "KnowledgeMapQuerySerializer", "EvidenceMapQuerySerializer",
            "KnowledgeGapStatusSerializer", "ApplicationCreateSerializer", "StatusChangeSerializer"} <= names


@pytest.mark.django_db
def test_no_serializer_field_repeats_the_value_it_refuses():
    found = [entry for cls in project_serializers() for entry in echoing_fields(cls)]

    assert found == []


def test_the_field_check_flags_drfs_own_messages():
    class Echoing(serializers.Serializer):
        bare = serializers.ChoiceField(choices=("a",))
        listed = serializers.ListField(child=serializers.MultipleChoiceField(choices=("a",)))
        fixed = serializers.ChoiceField(choices=("a",), error_messages={"invalid_choice": NOT_A_CHOICE_MESSAGE})
        shown_only = serializers.ChoiceField(choices=("a",), read_only=True)

    assert echoing_fields(Echoing) == [
        "test_the_field_check_flags_drfs_own_messages.<locals>.Echoing.bare: invalid_choice",
        "test_the_field_check_flags_drfs_own_messages.<locals>.Echoing.listed.[child]: invalid_choice",
    ]


# --- Every call that builds a choice field --------------------------------------------------------


def production_modules():
    """Every Python module under ``apps/`` that ships: tests and migrations excluded."""
    for path in sorted(APPS_DIRECTORY.rglob("*.py")):
        parts = path.relative_to(REPOSITORY_ROOT).parts
        if "tests" in parts or "migrations" in parts:
            continue
        yield path


def choice_fields_built_without_messages(source: str) -> list[int]:
    """The line of each call to a name ending in ``ChoiceField`` (``ChoiceField``,
    ``MultipleChoiceField``, ``_TrimmedChoiceField``) that passes no ``error_messages``."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if name.endswith("ChoiceField") and not any(keyword.arg == "error_messages" for keyword in node.keywords):
            lines.append(node.lineno)
    return lines


def test_every_choice_field_is_built_with_its_messages():
    found = []
    for path in production_modules():
        for line in choice_fields_built_without_messages(path.read_text(encoding="utf-8")):
            found.append(f"{path.relative_to(REPOSITORY_ROOT)}:{line}")

    assert found == []


def test_the_build_scan_flags_a_choice_field_without_messages_wherever_it_is():
    source = (
        "from rest_framework import serializers\n"
        "FIELD = serializers.ChoiceField(choices=('a',))\n"
        "class NarrowChoiceField(serializers.ChoiceField):\n"
        "    pass\n"
        "class S(serializers.Serializer):\n"
        "    one = NarrowChoiceField(choices=('a',))\n"
        "    two = serializers.MultipleChoiceField(choices=('a',), error_messages={})\n"
    )

    assert choice_fields_built_without_messages(source) == [2, 6]
