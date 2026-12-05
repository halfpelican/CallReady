"""Small synthetic inputs for the measurement-script tests (CallReady S2-6b, C-16).

The capstone's frozen sets, ``corpus/objective-02/manifest.json`` and ``threads.json``, left the
working tree with C-16. The scripts that read a thread set and its manifest stay
(``scripts/thread_set.py`` and ``scripts/citation_harness.py --threads``), so their tests build the
smallest inputs that still tell the cases apart, in a folder the test owns:

- a manifest of three items: two that every role reads and one that only the Administrator role
  reads;
- a thread set of three two-turn threads that validates against it: one ordinary thread asked by an
  Applicant, one scoped thread asked by both roles, whose follow-up only the Administrator role can
  read, and one topic change. Two ``http_check`` entries, the frozen scoring rule's version and a
  status complete it.

The thread set names its manifest by absolute path. The harness joins that name to its own folder,
and pathlib keeps an absolute right-hand side as it is, so a set written under ``tmp_path`` reads
the manifest beside it.

Every title, question and phrase is invented. Nothing here is collected by pytest: the file name
does not start with ``test_``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from apps.core.constants import ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME

# The thread ids, one per kind the tests need.
ORDINARY = "t01"
SCOPED = "t02"
TOPIC_CHANGE = "t03"

# The manifest items: two every role reads, one only the Administrator role reads.
SHARED_ITEMS = ("D01", "D02")
RESTRICTED_ITEM = "D03"
UNKNOWN_ITEM = "D99"  # in no manifest

BOTH_ROLES = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]


def manifest() -> dict:
    """Three documents at two permission levels."""
    first, second = SHARED_ITEMS
    return {
        "source": "Synthetic, for the measurement-script tests (C-16)",
        "items": [
            {"id": first, "kind": "document", "title": "Reading Room Hours",
             "file": "documents/D01_reading_room_hours.txt", "visible_to_roles": BOTH_ROLES},
            {"id": second, "kind": "document", "title": "Volunteer Roster Guide",
             "file": "documents/D02_volunteer_roster_guide.txt", "visible_to_roles": BOTH_ROLES},
            {"id": RESTRICTED_ITEM, "kind": "document", "title": "Branch Lease Renewal",
             "file": "documents/D03_branch_lease_renewal.txt",
             "visible_to_roles": [ADMINISTRATOR_ROLE_NAME]},
        ],
    }


def thread_set(manifest_path: Path) -> dict:
    """Three valid threads against ``manifest()``, naming it at ``manifest_path``."""
    first, second = SHARED_ITEMS
    return {
        "name": "Synthetic thread set (C-16)",
        "status": "SYNTHETIC: built by the test that reads it",
        "manifest": str(manifest_path),
        "scoring_rule": {"version": 2},
        # thread_set.problems still requires two or three entries (D-86 decision 6), so that a set
        # restored from history validates unchanged. Nothing reads them now that the HTTP check is
        # gone (C-16); they are here only to satisfy that rule.
        "http_check": [
            {"thread": ORDINARY, "role": APPLICANT_ROLE_NAME},
            {"thread": SCOPED, "role": ADMINISTRATOR_ROLE_NAME},
        ],
        "threads": [
            {
                "id": ORDINARY,
                "kind": "ordinary",
                "role": APPLICANT_ROLE_NAME,
                "turns": [
                    {"question": "How late is the reading room open on weekdays?", "expected": "answer",
                     "expected_answer": ["eight in the evening"], "sources": [first]},
                    {"question": "And on weekends?",
                     "spelled_out": "How late is the reading room open on weekends?",
                     "expected": "answer", "expected_answer": ["five in the afternoon"],
                     "sources": [first], "depends_on": "the reading room, named in turn 1"},
                ],
            },
            {
                "id": SCOPED,
                "kind": "scoped",
                "role": "both",
                "turns": [
                    {"question": "Which branch does the volunteer roster cover?", "expected": "answer",
                     "expected_answer": ["Northgate branch"], "sources": [second]},
                    {"question": "When does its lease end?",
                     "spelled_out": "When does the Northgate branch lease end?",
                     "expected_by_role": {ADMINISTRATOR_ROLE_NAME: "answer", APPLICANT_ROLE_NAME: "no-answer"},
                     "expected_answer": ["June 2031"], "sources": [RESTRICTED_ITEM],
                     "depends_on": "the branch named in turn 1"},
                ],
            },
            {
                "id": TOPIC_CHANGE,
                "kind": "topic-change",
                "role": APPLICANT_ROLE_NAME,
                "turns": [
                    {"question": "Who approves a volunteer's first shift?", "expected": "answer",
                     "expected_answer": ["the branch coordinator"], "sources": [second]},
                    {"question": "Can I bring food into the reading room?",
                     "spelled_out": "Can I bring food into the reading room?",
                     "expected": "answer", "expected_answer": ["no food"], "sources": [first],
                     "depends_on": None},
                ],
            },
        ],
    }


@dataclass(frozen=True)
class Inputs:
    """Where ``write`` put the two files."""

    manifest: Path
    threads: Path


def write(folder: Path) -> Inputs:
    """Write the manifest and the thread set into ``folder``; returns their paths."""
    folder = Path(folder)
    manifest_path = (folder / "manifest.json").resolve()
    threads_path = (folder / "threads.json").resolve()
    manifest_path.write_text(json.dumps(manifest(), indent=2), encoding="utf-8")
    threads_path.write_text(json.dumps(thread_set(manifest_path), indent=2), encoding="utf-8")
    return Inputs(manifest=manifest_path, threads=threads_path)
