"""The item 6 measurement scripts' gates and records (D-83, D-84), tested without FLM or a database.

Stage 5 item 6 gates every measurement run: scripts/check_flm.py first, a dump hash or an
explicit --unrecorded, never the kmp database, a frozen question set, and results that are
never overwritten. D-83's lesson is that a gate which has only ever passed proves nothing,
so every gate here is shown REFUSING a bad input, not only accepting a good one.

The scripts are imported from scripts/ by path. All but the harness are standard library
only, and nothing here starts Django a second time. The harness itself calls django.setup()
at import, so it is run as a subprocess, and only on inputs it refuses before touching FLM or
the database. No test reaches a live FLM: the FLM address is the suite's closed loopback port
(apps/ai/testing.py), and the flm CLI is replaced where it would otherwise run.
"""

import ast
import hashlib
import importlib
import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.ai.testing import UNROUTABLE_PROVIDER_URL
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    MAXIMUM_QUESTION_LENGTH,
    MINIMUM_QUESTION_LENGTH,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPOSITORY_ROOT / "scripts"
# The question set the harness reads when it is given none. The capstone's thirty-question set
# and its manifest left the working tree with CallReady's C-16: the tests that read the set read
# this one instead, and the corpus gate's tests use invented titles (manifest_titles below).
PLACEHOLDER = SCRIPTS / "citation_questions.json"
ROLES = (ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME)
GOOD_HASH = "a" * 64


@pytest.fixture
def scripts(monkeypatch):
    """Import a script module from scripts/, fresh for each test."""
    monkeypatch.syspath_prepend(str(SCRIPTS))

    def load(name):
        sys.modules.pop(name, None)
        return importlib.import_module(name)

    return load


def fake_cli(monkeypatch, check_flm, *, stdout="", returncode=0):
    """Replace the `flm version` call with a canned reply."""
    monkeypatch.setattr(check_flm.shutil, "which", lambda name: "flm")
    monkeypatch.setattr(
        check_flm.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, returncode, stdout=stdout, stderr=""),
    )


# --- check_flm.py: the version is reported, and the exit code is unchanged ----------------


def test_flm_version_reads_the_cli_the_way_run_ps1_does(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    fake_cli(monkeypatch, check_flm, stdout="FLM v0.9.39\n")
    version = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm")
    assert version.cli == "v0.9.39"
    assert version.cli_output == "FLM v0.9.39"
    assert version.server == "unknown"  # nothing listens on the suite's closed port
    assert version.problems() == []  # a server that reports nothing is not a refusal


def test_flm_version_is_unknown_without_the_cli_and_a_recorded_run_refuses_it(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    monkeypatch.setattr(check_flm.shutil, "which", lambda name: None)
    version = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm")
    assert version.cli == "unknown"
    assert "the flm CLI is not on PATH" in version.notes
    assert version.problems() == ["`flm version` gave no version, so it cannot be recorded"]


def test_an_unreadable_cli_is_not_compared_with_the_server(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    monkeypatch.setattr(check_flm.shutil, "which", lambda name: None)
    monkeypatch.setattr(check_flm, "_server_version", lambda base_url, api_key: ("v0.9.39", None))
    problems = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm").problems()
    assert problems == ["`flm version` gave no version, so it cannot be recorded"]


def test_a_version_other_than_the_pin_is_a_problem(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    fake_cli(monkeypatch, check_flm, stdout="FLM v1.0.9")
    problems = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm").problems()
    assert problems == ["`flm version` says v1.0.9; D-83 requires v0.9.39"]


def test_a_failing_cli_gives_unknown_not_a_guess(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    fake_cli(monkeypatch, check_flm, stdout="FLM v0.9.39", returncode=3)
    version = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm")
    assert version.cli == "unknown"
    assert "`flm version` exited 3" in version.notes


def test_a_server_running_another_build_is_a_problem(scripts, monkeypatch):
    check_flm = scripts("check_flm")
    fake_cli(monkeypatch, check_flm, stdout="FLM v0.9.39")
    monkeypatch.setattr(check_flm, "_server_version", lambda base_url, api_key: ("v1.0.9", None))
    version = check_flm.flm_version(UNROUTABLE_PROVIDER_URL, "flm")
    assert any("restart `flm serve`" in problem for problem in version.problems())


def test_check_flm_still_exits_1_and_prints_the_version_on_its_own_line(scripts, monkeypatch, capsys):
    check_flm = scripts("check_flm")
    monkeypatch.setattr(check_flm.shutil, "which", lambda name: None)
    monkeypatch.setenv("FLM_BASE_URL", UNROUTABLE_PROVIDER_URL)
    assert check_flm.main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert "  flm version     = unknown  (required v0.9.39, D-83)" in lines
    # These two prefixes mark the verdict line (the runbook's step 2 reads it); the version
    # must never produce either.
    assert [line for line in lines if line.startswith("RESULT: FAIL")]
    assert not [line for line in lines if line.startswith("RESULT: PASS")]
    assert [line for line in lines if line.startswith("RESULT")] == [
        line for line in lines if line.startswith("RESULT: FAIL")
    ]


def test_checks_passed_needs_every_check_and_at_least_one(scripts):
    check_flm = scripts("check_flm")
    assert check_flm.checks_passed([("a", "PASS", ""), ("b", "PASS", "")])
    assert not check_flm.checks_passed([("a", "PASS", ""), ("b", "SKIP", "")])
    assert not check_flm.checks_passed([])


# --- measurement_record.py: the recording gate ---------------------------------------------


@pytest.mark.parametrize(
    "dump, unrecorded, out, refused_because",
    [
        (None, False, Path("x.json"), "needs --dump-sha256"),
        ("not-a-hash", False, Path("x.json"), "64 hex digits"),
        ("a" * 63, False, Path("x.json"), "64 hex digits"),
        (GOOD_HASH, False, None, "needs --out"),
        (GOOD_HASH, True, Path("x.json"), "contradict"),
    ],
)
def test_a_measured_run_without_its_record_is_refused(scripts, dump, unrecorded, out, refused_because):
    record = scripts("measurement_record")
    problems = record.recording_problems(dump_sha256=dump, unrecorded=unrecorded, out=out)
    assert problems and refused_because in " ".join(problems)


@pytest.mark.parametrize(
    "dump, unrecorded, out",
    [(GOOD_HASH, False, Path("x.json")), (GOOD_HASH.upper(), False, Path("x.json")), (None, True, None)],
)
def test_a_recorded_or_explicitly_unrecorded_run_may_start(scripts, dump, unrecorded, out):
    record = scripts("measurement_record")
    assert record.recording_problems(dump_sha256=dump, unrecorded=unrecorded, out=out) == []


def test_a_hash_is_normalised_to_lowercase_the_way_get_filehash_is_read(scripts):
    record = scripts("measurement_record")
    assert record.normalise_sha256("  " + "AB" * 32 + " ") == "ab" * 32
    with pytest.raises(ValueError):
        record.normalise_sha256("g" * 64)


@pytest.mark.parametrize("name", ["kmp", "KMP", "Kmp"])
def test_kmp_is_refused_whatever_its_case(scripts, name):
    record = scripts("measurement_record")
    with pytest.raises(record.RecordError, match="kmp stays as it is"):
        record.refuse_protected_database(name)


@pytest.mark.parametrize("name", ["callready", "CALLREADY", "CallReady"])
def test_callready_is_refused_whatever_its_case(scripts, name):
    """C-10: where port 5432 is another checkout's, the working database is callready, kept as kmp is."""
    record = scripts("measurement_record")
    with pytest.raises(record.RecordError, match=r"callready stays as it is \(D-84 decision 1, C-10\)"):
        record.refuse_protected_database(name)


def test_callready_is_refused_by_exact_name_as_kmp_is(scripts):
    """Not a prefix: pytest's own test_callready, and a measurement database named after it, pass,
    as test_kmp and kmp_obj02_20261027 do. Restore refuses callready too, since it drops its target."""
    record = scripts("measurement_record")
    for name in ("test_callready", "callready_obj02_20261129", "callready2"):
        record.refuse_protected_database(name)
    with pytest.raises(record.RecordError, match="callready stays as it is"):
        record.refuse_protected_database("callready", record.NEVER_RESTORED)


def test_a_measurement_database_is_not_refused_and_restore_also_refuses_system_databases(scripts):
    record = scripts("measurement_record")
    record.refuse_protected_database("kmp_obj02_20261027")
    for name in ("postgres", "template1"):
        with pytest.raises(record.RecordError, match="system database"):
            record.refuse_protected_database(name, record.NEVER_RESTORED)


def test_a_database_name_must_be_a_plain_identifier(scripts):
    record = scripts("measurement_record")
    record.check_database_name("kmp_obj02_20261027")
    with pytest.raises(record.RecordError):
        record.check_database_name("kmp; drop database kmp")


@pytest.mark.parametrize("name", ["kmp", "callready"])
def test_the_record_command_refuses_a_protected_database_before_asking_flm(
    scripts, monkeypatch, capsys, tmp_path, name
):
    """C-10: measurement_record.py run on its own is a caller of the guard too. It refuses the
    name, writes no record, and never imports check_flm, made unimportable here."""
    record = scripts("measurement_record")
    monkeypatch.setitem(sys.modules, "check_flm", None)  # an import of it would raise
    out = tmp_path / "record.json"
    monkeypatch.setattr(sys, "argv", ["measurement_record.py", "--dump-sha256", GOOD_HASH,
                                      "--database", name, "--out", str(out)])
    assert record.main() == 2
    assert f"REFUSED: refusing to use the database '{name}': {name} stays as it is" in capsys.readouterr().out
    assert not out.exists()


def manifest_titles():
    """A manifest's source titles, as the harness passes them: three invented ones (C-16)."""
    return ["Reading Room Hours", "Volunteer Roster Guide", "Branch Lease Renewal"]


def corpus_check(record, indexed, orphans=0, other_model_chunks=0):
    return record.corpus_problems(
        expected_titles=manifest_titles(), indexed_titles=indexed, orphans=orphans,
        other_model_chunks=other_model_chunks, query_model="embed-gemma",
    )


def test_the_corpus_gate_passes_exactly_the_manifest(scripts):
    record = scripts("measurement_record")
    assert corpus_check(record, manifest_titles()) == []


def test_the_corpus_gate_refuses_a_database_after_nfr09s_uploads(scripts):
    """D-84: a database holding sources its manifest does not list is refused until its snapshot
    is restored. NFR-09's load test left such sources, until CallReady's C-16 removed it."""
    record = scripts("measurement_record")
    problems = corpus_check(record, [*manifest_titles(), "Kitchen roster 1", "Kitchen roster 2"])
    assert problems == ["2 indexed source(s) not in the manifest, e.g. ['Kitchen roster 1', 'Kitchen roster 2']"]


def test_the_corpus_gate_refuses_a_missing_item_a_duplicate_an_orphan_and_another_model(scripts):
    record = scripts("measurement_record")
    titles = manifest_titles()
    assert "1 manifest item(s) with no chunks" in corpus_check(record, titles[1:])[0]
    assert "1 indexed source(s) not in the manifest" in corpus_check(record, [*titles, titles[0]])[0]
    assert "no Document or Meeting row" in corpus_check(record, titles, orphans=1)[0]
    assert "other than embed-gemma" in corpus_check(record, titles, other_model_chunks=3)[0]


def test_p90_is_nearest_rank(scripts):
    record = scripts("measurement_record")
    values = [float(n) for n in range(1, 51)]  # 50 attempts, as the 8.90 s baseline had
    assert record.nearest_rank_percentile(values, 90) == 45.0
    assert record.nearest_rank_percentile([7.0], 90) == 7.0
    assert record.nearest_rank_percentile([], 90) is None


# --- question_set.py: the placeholder set, and a malformed set is refused ------------------


def test_the_placeholder_set_still_expands_as_it_always_measured(scripts):
    question_set = scripts("question_set")
    _, questions = question_set.load(PLACEHOLDER)
    assert question_set.problems(
        questions,
        minimum_length=MINIMUM_QUESTION_LENGTH,
        maximum_length=MAXIMUM_QUESTION_LENGTH,
        roles=ROLES,
    ) == []
    runs = question_set.expand_runs(questions, ROLES)
    assert len(runs) == 64
    assert [run["expects_answer"] for run in runs if run["kind"] == "scoped"] == [False] * 8


@pytest.mark.parametrize(
    "change, refused_because",
    [
        ({"id": "q01", "kind": "ordinary", "role": "both"}, "role 'both' is for scoped questions only"),
        ({"id": "s01", "kind": "scoped", "role": "both", "expected_by_role": None},
         "needs expected_by_role"),
        ({"id": "s01", "kind": "scoped", "role": "both",
          "expected_by_role": {ADMINISTRATOR_ROLE_NAME: "yes", APPLICANT_ROLE_NAME: "no-answer"}},
         "values must be one of"),
        ({"id": "q02", "kind": "ordinary", "role": APPLICANT_ROLE_NAME, "expected_answer": None},
         "needs an expected_answer"),
        ({"id": "n01", "kind": "no-answer", "role": APPLICANT_ROLE_NAME, "source": "D01"}, "source null"),
        ({"id": "q03", "kind": "ordinary", "role": "Manager"}, "role must be one of"),
        ({"id": "q04", "question": "Too short"}, "question length"),
    ],
)
def test_a_malformed_question_is_refused(scripts, change, refused_because):
    question_set = scripts("question_set")
    _, questions = question_set.load(PLACEHOLDER)
    by_id = {q["id"]: dict(q) for q in questions}
    by_id[change["id"]].update(change)
    problems = question_set.problems(
        list(by_id.values()),
        minimum_length=MINIMUM_QUESTION_LENGTH,
        maximum_length=MAXIMUM_QUESTION_LENGTH,
        roles=ROLES,
    )
    assert any(refused_because in problem for problem in problems), problems


def test_a_repeated_id_is_refused(scripts):
    question_set = scripts("question_set")
    _, questions = question_set.load(PLACEHOLDER)
    problems = question_set.problems(
        [*questions, dict(questions[0])],
        minimum_length=MINIMUM_QUESTION_LENGTH,
        maximum_length=MAXIMUM_QUESTION_LENGTH,
        roles=ROLES,
    )
    assert "q01: the id is used twice" in problems


# --- citation_harness.py: refused before any question, run as it is run -------------------


def run_harness(*arguments):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "citation_harness.py"), *arguments],
        capture_output=True, text=True, timeout=300, cwd=REPOSITORY_ROOT,
    )


def test_the_harness_refuses_a_run_without_a_dump_hash_before_anything_else():
    completed = run_harness()  # the placeholder set, the harness's default
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "REFUSED: a measured run needs --dump-sha256" in completed.stdout
    assert "No question was asked." in completed.stdout
    assert "FLM gate" not in completed.stdout  # refused before check_flm ran


def test_the_harness_refuses_a_malformed_question_set(tmp_path):
    questions = json.loads(PLACEHOLDER.read_text(encoding="utf-8"))
    questions["questions"][0]["role"] = "both"  # an ordinary question asked by both roles
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(questions), encoding="utf-8")
    completed = run_harness("--questions", str(bad), "--unrecorded")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "q01: role 'both' is for scoped questions only" in completed.stdout
    assert "FLM gate" not in completed.stdout


# --- snapshot_measurement_db.py: refusals, before anything runs in the container ----------


@pytest.fixture
def snapshot_module(scripts, monkeypatch):
    module = scripts("snapshot_measurement_db")

    def no_docker():
        raise AssertionError("docker must not be reached when the request is refused")

    monkeypatch.setattr(module, "docker", no_docker)
    return module


def test_snapshot_refuses_kmp(snapshot_module, tmp_path, capsys):
    code = snapshot_module.main(["snapshot", "--database", "kmp", "--media-root", str(tmp_path),
                                 "--out-dir", str(tmp_path / "snap")])
    assert code == 2
    assert "kmp stays as it is" in capsys.readouterr().out
    assert not (tmp_path / "snap").exists()


@pytest.mark.parametrize("name", ["callready", "CALLREADY"])
def test_snapshot_refuses_callready(snapshot_module, tmp_path, monkeypatch, capsys, name):
    """C-10: callready is never dumped under the measurement rule. Refused on its name, before FLM
    is asked for its version and before docker is reached."""
    def no_flm():
        raise AssertionError("FLM must not be asked when the request is refused")

    monkeypatch.setattr(snapshot_module.check_flm, "flm_version", no_flm)
    code = snapshot_module.main(["snapshot", "--database", name, "--media-root", str(tmp_path),
                                 "--out-dir", str(tmp_path / "snap")])
    assert code == 2
    out = capsys.readouterr().out
    assert "callready stays as it is" in out and "Nothing was run in the container." in out
    assert not (tmp_path / "snap").exists()


def test_snapshot_refuses_an_output_folder_inside_a_checkout(snapshot_module, tmp_path, capsys):
    inside = REPOSITORY_ROOT / "never-created-by-this-test"
    code = snapshot_module.main(["snapshot", "--database", "kmp_obj02_test", "--media-root",
                                 str(tmp_path), "--out-dir", str(inside)])
    assert code == 2
    assert "inside the git checkout" in capsys.readouterr().out
    assert not inside.exists()


def make_snapshot(tmp_path, *, database="kmp_obj02_test", recorded_bytes=b"the dump"):
    folder = tmp_path / "snapshot"
    (folder / "media" / "documents").mkdir(parents=True)
    (folder / "media" / "documents" / "a.txt").write_bytes(b"an upload")
    (folder / f"{database}.dump").write_bytes(b"the dump")
    return folder, {
        "database": database,
        "dump_file": f"{database}.dump",
        "dump_sha256": hashlib.sha256(recorded_bytes).hexdigest(),
        "media_copy": "media",
    }


def write_record(module, folder, record):
    record["media"] = module.media_tree(folder / "media")
    (folder / "snapshot.json").write_text(json.dumps(record), encoding="utf-8")


def test_restore_refuses_a_dump_whose_hash_is_not_the_snapshots(snapshot_module, tmp_path, capsys):
    folder, record = make_snapshot(tmp_path, recorded_bytes=b"a different dump")
    write_record(snapshot_module, folder, record)
    media_root = tmp_path / "media-root"
    code = snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(media_root), "--from-dir", str(folder)])
    assert code == 2
    assert "it is not the snapshot" in capsys.readouterr().out
    assert not media_root.exists()


def test_restore_refuses_a_media_copy_that_changed(snapshot_module, tmp_path, capsys):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    (folder / "media" / "documents" / "b.txt").write_bytes(b"added after the snapshot")
    code = snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(tmp_path / "media-root"), "--from-dir", str(folder)])
    assert code == 2
    assert "differs from the one snapshot.json records" in capsys.readouterr().out


def test_restore_refuses_a_snapshot_of_another_database(snapshot_module, tmp_path, capsys):
    folder, record = make_snapshot(tmp_path, database="kmp_obj02_other")
    write_record(snapshot_module, folder, record)
    code = snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(tmp_path / "media-root"), "--from-dir", str(folder)])
    assert code == 2
    assert "is a snapshot of 'kmp_obj02_other'" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["kmp", "postgres", "template1"])
def test_restore_refuses_kmp_and_the_system_databases(snapshot_module, tmp_path, name):
    code = snapshot_module.main(["restore", "--database", name, "--media-root",
                                 str(tmp_path / "m"), "--from-dir", str(tmp_path)])
    assert code == 2


@pytest.mark.parametrize(
    "name, reason", [("kmp", "kmp stays as it is"), ("callready", "callready stays as it is"),
                     ("CallReady", "callready stays as it is")],
)
def test_restore_refuses_a_protected_database_even_given_a_verified_snapshot_of_it(
    snapshot_module, tmp_path, capsys, name, reason
):
    """Restore drops the database it is given. A snapshot that verifies does not change that: the
    name is refused first, so nothing is dropped and MEDIA_ROOT is not replaced. (Without the name
    gate the run would reach docker, which this module's fixture turns into a failure.)"""
    folder, record = make_snapshot(tmp_path, database=name)
    write_record(snapshot_module, folder, record)
    media_root = tmp_path / "media-root"
    (media_root / "documents").mkdir(parents=True)
    (media_root / "documents" / "kept.txt").write_bytes(b"the working database's upload")

    code = snapshot_module.main(["restore", "--database", name, "--media-root", str(media_root),
                                 "--from-dir", str(folder)])

    assert code == 2
    out = capsys.readouterr().out
    assert reason in out and "Nothing was run in the container." in out
    assert (media_root / "documents" / "kept.txt").read_bytes() == b"the working database's upload"


@pytest.mark.parametrize("name", ["kmp", "KMP", "postgres", "bad-name"])
def test_create_refuses_kmp_the_system_databases_and_a_bad_name(snapshot_module, name, capsys):
    assert snapshot_module.main(["create", "--database", name]) == 2
    assert "Nothing was run in the container." in capsys.readouterr().out


@pytest.mark.parametrize("name", ["callready", "CALLREADY"])
def test_create_refuses_callready(snapshot_module, name, capsys):
    assert snapshot_module.main(["create", "--database", name]) == 2
    out = capsys.readouterr().out
    assert "callready stays as it is" in out and "Nothing was run in the container." in out


def test_a_verified_snapshot_passes_verification(snapshot_module, tmp_path):
    """The other side of the three refusals above: an untouched snapshot verifies."""
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    assert snapshot_module.verify_snapshot("kmp_obj02_test", folder)["dump_file"] == "kmp_obj02_test.dump"


def test_postgres_errors_have_role_and_user_names_redacted(snapshot_module):
    redacted = snapshot_module.redact('FATAL:  password authentication failed for user "kmp"')
    assert '"kmp"' not in redacted and '"<redacted>"' in redacted
    assert '"<redacted>"' in snapshot_module.redact('FATAL:  role "kmp" does not exist')


# --- restore --into: a copy under a new name (D-117) -------------------------------------------
#
# The Voyage re-index of 10 November needed a copy of the FLM measurement database, made from its
# snapshot, that left the database itself untouched. Since D-131 a copy keeps its provider. Plain
# restore can only drop and recreate the database the snapshot names, here the FLM baseline.


def restore_into(module, folder, *, media_root, copy="kmp_voyage_test"):
    return module.main(["restore", "--database", "kmp_obj02_test", "--into", copy,
                        "--media-root", str(media_root), "--from-dir", str(folder)])


@pytest.mark.parametrize(
    "copy", ["kmp_obj02_test", "KMP_OBJ02_TEST", "kmp", "callready", "CALLREADY", "postgres", "bad-name"]
)
def test_restore_into_refuses_the_snapshots_own_database_and_protected_names(
    snapshot_module, tmp_path, copy, capsys
):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)

    assert restore_into(snapshot_module, folder, copy=copy, media_root=tmp_path / "copy-media") == 2
    assert "Nothing was run in the container." in capsys.readouterr().out
    assert not (tmp_path / "copy-media").exists()


def test_restore_into_refuses_a_media_root_that_already_holds_files(snapshot_module, tmp_path, capsys):
    """Another database's media, such as the snapshot's own MEDIA_ROOT, are never replaced."""
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    occupied = tmp_path / "baseline-media"
    (occupied / "documents").mkdir(parents=True)
    (occupied / "documents" / "kept.txt").write_bytes(b"the baseline's upload")

    assert restore_into(snapshot_module, folder, media_root=occupied) == 2
    assert "already holds files" in capsys.readouterr().out
    assert (occupied / "documents" / "kept.txt").read_bytes() == b"the baseline's upload"


def test_restore_into_still_verifies_the_snapshot(snapshot_module, tmp_path, capsys):
    folder, record = make_snapshot(tmp_path, recorded_bytes=b"a different dump")
    write_record(snapshot_module, folder, record)

    assert restore_into(snapshot_module, folder, media_root=tmp_path / "copy-media") == 2
    assert "it is not the snapshot" in capsys.readouterr().out


@pytest.fixture
def container(snapshot_module, monkeypatch):
    """Records each container command, as (command, database), instead of running it.

    Add a command to ``failing`` to make it fail the way in_container fails.
    """
    from types import SimpleNamespace

    state = SimpleNamespace(calls=[], failing=set())

    def fake_in_container(container_name, script, database, **kwargs):
        state.calls.append((script, database))
        if script in state.failing:
            raise snapshot_module.Failed(f"`{script.split()[1]}` exited 1: scripted")
        return subprocess.CompletedProcess([], 0, b"", b"")

    monkeypatch.setattr(snapshot_module, "check_container", lambda container_name: None)
    monkeypatch.setattr(snapshot_module, "in_container", fake_in_container)
    return state


def test_restore_into_creates_the_copy_and_never_names_the_snapshots_database(
    snapshot_module, container, tmp_path, capsys
):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    media_root = tmp_path / "copy-media"
    media_root.mkdir()  # an empty folder is accepted, as a new one is

    assert restore_into(snapshot_module, folder, media_root=media_root) == 0

    # No dropdb at all, and every command names the copy: the snapshot's database is untouched.
    assert container.calls == [
        (snapshot_module.CREATEDB, "kmp_voyage_test"),
        (snapshot_module.PG_RESTORE, "kmp_voyage_test"),
    ]
    assert snapshot_module.media_tree(media_root) == record["media"]
    assert "kmp_obj02_test was not touched" in capsys.readouterr().out


def test_a_failed_restore_into_removes_only_the_copy_it_created(
    snapshot_module, container, tmp_path, capsys
):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    container.failing.add(snapshot_module.PG_RESTORE)

    assert restore_into(snapshot_module, folder, media_root=tmp_path / "copy-media") == 1

    assert container.calls == [
        (snapshot_module.CREATEDB, "kmp_voyage_test"),
        (snapshot_module.PG_RESTORE, "kmp_voyage_test"),
        (snapshot_module.DROPDB, "kmp_voyage_test"),
    ]
    assert "FAILED" in capsys.readouterr().out
    assert not (tmp_path / "copy-media").exists()


# --- snapshot_measurement_db.py: which container it runs in (S1-8c, C-10's known hazard) -------
#
# The script used to default to a fixed container name, which on Benjamin's machine is another
# checkout's live database server. With no --container it now asks Docker Compose for this
# checkout's own `db` container, from the folder that holds docker-compose.yml, and refuses when
# Compose cannot name exactly one. A shell's COMPOSE_PROJECT_NAME or COMPOSE_FILE overrides the
# folder's .env, so Compose can name another checkout's container; the script then also checks
# the folder Compose recorded on the container, and refuses one made elsewhere. Every docker
# command below is a double: no test reaches docker.

CONTAINER_ID = "c0ffee" + "0" * 58  # 64 hex digits, as `docker compose ps --quiet` prints one
COMPOSE_PS = ["docker", "compose", "ps", "--quiet", "db"]
# The label Compose sets on every container it creates: the folder it was run from. Seen on
# callready-db-1 on 30 November 2026 as the plain Windows path of backend/, with no trailing \.
LABEL_FORMAT = '{{index .Config.Labels "com.docker.compose.project.working_dir"}}'
LABEL_INSPECT = ["docker", "inspect", "--format", LABEL_FORMAT, CONTAINER_ID]
RUNNING_FORMAT = "{{.State.Running}}"
# A Compose container name: <project>-<service>-<n>, or <project>_<service>_<n> before Compose v2.
CONTAINER_NAME = re.compile(r"[A-Za-z0-9][\w.-]*[-_]db[-_]\d+")


def fake_docker(module, monkeypatch, *, compose_stdout=f"{CONTAINER_ID}\n", compose_exit=0,
                compose_stderr="", compose_raises=None, label=None, label_exit=0, running="true"):
    """Answers every docker command the script runs, and records each as (command, cwd).

    ``docker compose ps --quiet db`` prints ``compose_stdout`` and exits ``compose_exit``, or
    raises ``compose_raises``. The working-folder inspect prints ``label``, by default this
    checkout's backend/, and exits ``label_exit``. The running inspect prints ``running``, and
    ``docker exec`` succeeds. git, which the folder checks run, says no folder is in a checkout.
    """
    state = SimpleNamespace(commands=[])
    folder = str(REPOSITORY_ROOT) if label is None else label

    def run(command, **kwargs):
        command = list(command)
        if command[0] == "git":
            return subprocess.CompletedProcess(command, 128, stdout="", stderr="not a git repository")
        state.commands.append((command, kwargs.get("cwd")))
        if command[1:3] == ["compose", "ps"]:
            if compose_raises is not None:
                raise compose_raises
            return subprocess.CompletedProcess(command, compose_exit, stdout=compose_stdout,
                                               stderr=compose_stderr)
        if command[1] == "inspect" and command[3] == LABEL_FORMAT:
            return subprocess.CompletedProcess(command, label_exit, stdout=f"{folder}\n",
                                               stderr="Error: No such object" if label_exit else "")
        if command[1] == "inspect" and command[3] == RUNNING_FORMAT:
            return subprocess.CompletedProcess(command, 0, stdout=f"{running}\n", stderr="")
        if command[1] == "exec":
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
        raise AssertionError(f"an unexpected docker command: {command}")

    monkeypatch.setattr(module, "docker", lambda: "docker")
    monkeypatch.setattr(module.subprocess, "run", run)
    return state


def ran_in(command):
    """The container a `docker inspect` or `docker exec` command names."""
    if command[1] == "inspect":
        return command[-1]
    rest = command[2:]
    return rest[1] if rest[0] == "-i" else rest[0]


def kind(command):
    """compose, label (the working-folder inspect), running (the running inspect), or exec."""
    if command[1:3] == ["compose", "ps"]:
        return "compose"
    if command[1] == "inspect":
        return "label" if command[3] == LABEL_FORMAT else "running"
    return command[1]


def script_of(command):
    return command[command.index("-c") + 1]


def test_with_no_container_create_asks_compose_and_runs_in_the_container_it_names(
    snapshot_module, monkeypatch, capsys
):
    docker = fake_docker(snapshot_module, monkeypatch)

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 0

    # Compose is asked from the folder that holds this checkout's docker-compose.yml, so the
    # project is the one `docker compose up -d` there makes: COMPOSE_PROJECT_NAME in its .env,
    # unless the shell overrides it. Then the container's recorded folder is checked.
    compose, *rest = docker.commands
    assert compose == (COMPOSE_PS, REPOSITORY_ROOT)
    assert (REPOSITORY_ROOT / "docker-compose.yml").is_file()
    assert [(kind(command), ran_in(command)) for command, _ in rest] == [
        ("label", CONTAINER_ID), ("running", CONTAINER_ID), ("exec", CONTAINER_ID),
    ]
    assert script_of(rest[-1][0]) == snapshot_module.CREATEDB


def test_with_no_container_restore_drops_and_restores_only_in_the_container_compose_names(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    """restore is the destructive one: its dropdb must reach this checkout's database only."""
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    docker = fake_docker(snapshot_module, monkeypatch)
    media_root = tmp_path / "media-root"

    assert snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(media_root), "--from-dir", str(folder)]) == 0

    assert docker.commands[0] == (COMPOSE_PS, REPOSITORY_ROOT)
    assert {ran_in(command) for command, _ in docker.commands[1:]} == {CONTAINER_ID}
    assert [(script_of(command), command[-1]) for command, _ in docker.commands
            if command[1] == "exec"] == [
        (snapshot_module.DROPDB, "kmp_obj02_test"),
        (snapshot_module.CREATEDB, "kmp_obj02_test"),
        (snapshot_module.PG_RESTORE, "kmp_obj02_test"),
    ]
    assert snapshot_module.media_tree(media_root) == record["media"]


@pytest.mark.parametrize(
    "compose, reason",
    [
        ({"compose_stdout": ""}, "Compose has no running container for the db service"),
        ({"compose_stdout": f"{CONTAINER_ID}\n{'b' * 64}\n"}, "Compose lists 2 containers"),
        ({"compose_exit": 1, "compose_stdout": "",
          "compose_stderr": "error during connect: the docker daemon is not running\n"},
         "`docker compose ps` exited 1: error during connect"),
        ({"compose_raises": OSError("cannot start docker")}, "`docker compose ps` could not be run"),
        ({"compose_raises": subprocess.TimeoutExpired(COMPOSE_PS, 60)},
         "`docker compose ps` could not be run"),
        ({"compose_stdout": "not-a-container-id\n"}, "which is not a container ID"),
    ],
    ids=["none-running", "two", "compose-fails", "cannot-run", "timeout", "not-an-id"],
)
def test_when_compose_cannot_name_exactly_one_container_it_refuses_and_runs_nothing(
    snapshot_module, monkeypatch, capsys, compose, reason
):
    docker = fake_docker(snapshot_module, monkeypatch, **compose)

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert "REFUSED: cannot tell which container is this checkout's database" in out
    assert reason in out
    assert f"`docker compose up -d` from {REPOSITORY_ROOT}" in out and "--container" in out
    assert "Nothing was run in the container." in out
    assert [command for command, _ in docker.commands] == [COMPOSE_PS]  # asked, and ran nothing


def test_a_restore_compose_cannot_place_drops_nothing_and_keeps_media_root(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    docker = fake_docker(snapshot_module, monkeypatch, compose_stdout="")
    media_root = tmp_path / "media-root"
    (media_root / "documents").mkdir(parents=True)
    (media_root / "documents" / "kept.txt").write_bytes(b"the measurement's upload")

    assert snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(media_root), "--from-dir", str(folder)]) == 2

    assert [command for command, _ in docker.commands] == [COMPOSE_PS]
    assert (media_root / "documents" / "kept.txt").read_bytes() == b"the measurement's upload"
    assert "Nothing was run in the container." in capsys.readouterr().out


def test_without_docker_the_default_is_refused_with_what_to_do(snapshot_module, monkeypatch, capsys):
    def missing():
        raise snapshot_module.Refused("docker is not on PATH")

    monkeypatch.setattr(snapshot_module, "docker", missing)

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert "cannot tell which container is this checkout's database: docker is not on PATH" in out
    assert "docker compose up -d" in out and "--container" in out


def test_without_this_checkouts_compose_file_compose_is_never_asked(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    """With no compose file in its folder, Compose looks in the parent folders, and the first it
    found there would be another project's. So the script refuses instead of asking."""
    docker = fake_docker(snapshot_module, monkeypatch)
    monkeypatch.setattr(snapshot_module, "COMPOSE_FILE", tmp_path / "docker-compose.yml")

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert f"{tmp_path / 'docker-compose.yml'} does not exist" in out and "--container" in out
    assert docker.commands == []


@pytest.mark.parametrize("subcommand", ["create", "restore"])
def test_an_explicit_container_is_used_as_given_and_compose_is_not_asked(
    snapshot_module, monkeypatch, tmp_path, capsys, subcommand
):
    if subcommand == "create":
        argv = ["create", "--database", "kmp_obj02_test"]
    else:
        folder, record = make_snapshot(tmp_path)
        write_record(snapshot_module, folder, record)
        argv = ["restore", "--database", "kmp_obj02_test", "--media-root",
                str(tmp_path / "media-root"), "--from-dir", str(folder)]
    docker = fake_docker(snapshot_module, monkeypatch)

    assert snapshot_module.main([*argv, "--container", "a-named-container"]) == 0

    assert docker.commands and all(command[1] != "compose" for command, _ in docker.commands)
    assert {ran_in(command) for command, _ in docker.commands} == {"a-named-container"}
    assert docker.commands[0][0] == ["docker", "inspect", "--format", "{{.State.Running}}",
                                     "a-named-container"]
    # A container named on the command line is the operator's choice: no working-folder check.
    assert all(kind(command) != "label" for command, _ in docker.commands)


@pytest.mark.parametrize(
    "argv, function",
    [
        (["create", "--database", "kmp_obj02_test"], "create"),
        (["snapshot", "--database", "kmp_obj02_test", "--media-root", "m", "--out-dir", "o"],
         "snapshot"),
        (["restore", "--database", "kmp_obj02_test", "--media-root", "m", "--from-dir", "f"],
         "restore"),
        (["restore", "--database", "kmp_obj02_test", "--into", "kmp_copy_test", "--media-root", "m",
          "--from-dir", "f"], "restore_into"),
    ],
)
def test_no_subcommand_has_a_default_container(snapshot_module, monkeypatch, argv, function):
    """With no --container, every subcommand is handed no container at all, so the only way to
    one is Compose's answer for this checkout: no default can name another checkout's."""
    handed = []

    def capture(*arguments):
        handed.append(arguments[-1])  # the container is every subcommand's last argument
        raise snapshot_module.Refused("stopped by the test")

    monkeypatch.setattr(snapshot_module, function, capture)

    assert snapshot_module.main(argv) == 2
    assert handed == [None]


def test_the_script_hard_codes_no_container_name(snapshot_module):
    """No string in the script, its docstring and messages included, is a Compose container name."""
    tree = ast.parse(Path(snapshot_module.__file__).read_text(encoding="utf-8"))
    named = [node.value for node in ast.walk(tree)
             if isinstance(node, ast.Constant) and isinstance(node.value, str)
             and CONTAINER_NAME.search(node.value)]
    assert named == []


# A shell's COMPOSE_PROJECT_NAME or COMPOSE_FILE wins over backend/.env, and two clones without a
# .env share the project name `backend`. Either way Compose can name one valid, running container
# that another checkout made. The folder Compose recorded on it must be this checkout's.

ANOTHER_CHECKOUT = "another checkout's backend"
WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="only Windows ignores case and takes /")


def other_folders(tmp_path):
    return {
        ANOTHER_CHECKOUT: str(tmp_path / "another-checkout" / "backend"),
        "a sibling sharing the prefix": str(REPOSITORY_ROOT) + "-alpha",
        "the parent folder": str(REPOSITORY_ROOT.parent),
    }


@pytest.mark.parametrize("which", [ANOTHER_CHECKOUT, "a sibling sharing the prefix",
                                   "the parent folder"])
def test_a_container_compose_names_from_another_folder_is_refused_and_nothing_runs(
    snapshot_module, monkeypatch, tmp_path, capsys, which
):
    folder = other_folders(tmp_path)[which]
    docker = fake_docker(snapshot_module, monkeypatch, label=folder)

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert "REFUSED: cannot tell which container is this checkout's database" in out
    assert f"which was created from {folder}, not from this checkout's folder {REPOSITORY_ROOT}" in out
    assert "COMPOSE_PROJECT_NAME or COMPOSE_FILE" in out and "--container NAME" in out
    assert "Nothing was run in the container." in out
    assert [command for command, _ in docker.commands] == [COMPOSE_PS, LABEL_INSPECT]


def test_a_restore_compose_points_at_another_checkout_drops_nothing_and_keeps_media_root(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    """The auditor's case: the shell names the other checkout's project, Compose answers with its
    container, and restore would have run dropdb --force on that server."""
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    docker = fake_docker(snapshot_module, monkeypatch, label=other_folders(tmp_path)[ANOTHER_CHECKOUT])
    media_root = tmp_path / "media-root"
    (media_root / "documents").mkdir(parents=True)
    (media_root / "documents" / "kept.txt").write_bytes(b"the measurement's upload")

    assert snapshot_module.main(["restore", "--database", "kmp_obj02_test", "--media-root",
                                 str(media_root), "--from-dir", str(folder)]) == 2

    assert [command for command, _ in docker.commands] == [COMPOSE_PS, LABEL_INSPECT]
    assert not any(kind(command) == "exec" for command, _ in docker.commands)
    assert (media_root / "documents" / "kept.txt").read_bytes() == b"the measurement's upload"
    out = capsys.readouterr().out
    assert "COMPOSE_PROJECT_NAME or COMPOSE_FILE" in out and "Nothing was run in the container." in out


@pytest.mark.parametrize(
    "answer, reason",
    [
        ({"label": ""}, "carries no com.docker.compose.project.working_dir label"),
        ({"label": "<no value>"}, "carries no com.docker.compose.project.working_dir label"),
        ({"label_exit": 1}, "`docker inspect` exited 1"),
    ],
    ids=["empty", "no-value", "inspect-fails"],
)
def test_a_container_without_its_working_folder_label_is_refused_and_nothing_runs(
    snapshot_module, monkeypatch, capsys, answer, reason
):
    docker = fake_docker(snapshot_module, monkeypatch, **answer)

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert "REFUSED: cannot tell which container is this checkout's database" in out
    assert reason in out and "--container NAME" in out
    assert "Nothing was run in the container." in out
    assert [command for command, _ in docker.commands] == [COMPOSE_PS, LABEL_INSPECT]


@pytest.mark.parametrize(
    "spelling",
    [
        pytest.param(lambda root: root + os.sep, id="trailing-separator"),
        pytest.param(lambda root: root.swapcase(), id="other-case", marks=WINDOWS_ONLY),
        pytest.param(lambda root: root.replace("\\", "/"), id="forward-slashes", marks=WINDOWS_ONLY),
        pytest.param(lambda root: root.replace("\\", "/").upper() + "/",
                     id="forward-slashes-upper-trailing", marks=WINDOWS_ONLY),
    ],
)
def test_this_checkouts_folder_is_accepted_however_the_label_spells_it(
    snapshot_module, monkeypatch, capsys, spelling
):
    docker = fake_docker(snapshot_module, monkeypatch, label=spelling(str(REPOSITORY_ROOT)))

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 0

    assert [(kind(command), ran_in(command)) for command, _ in docker.commands[1:]] == [
        ("label", CONTAINER_ID), ("running", CONTAINER_ID), ("exec", CONTAINER_ID),
    ]


def test_the_folder_comparison_follows_windows_rules_on_any_host(snapshot_module):
    """Windows's rules, run on CI's Linux too: case, / against \\ and a trailing separator do not
    count. A sibling sharing the prefix, the parent, and an empty label do."""
    same = snapshot_module.same_folder
    root = r"C:\Users\someone\Documents\GitHub\CallReady\backend"
    for label in (root, root + "\\", root.lower(), root.upper(), root.replace("\\", "/"),
                  root.replace("\\", "/") + "/", "c:/users/SOMEONE/documents/github/callready/backend"):
        assert same(label, root, paths=ntpath), label
    for label in (root + "-alpha", r"C:\Users\someone\Documents\GitHub\CallReady",
                  r"D:\Users\someone\Documents\GitHub\CallReady\backend",
                  r"C:\Users\someone\Documents\IT_Capstone\KMP\backend", "", "   "):
        assert not same(label, root, paths=ntpath), label


def test_the_folder_comparison_follows_posix_rules_on_any_host(snapshot_module):
    """On Linux and macOS's case-sensitive disks a path is its exact text, less a trailing /."""
    same = snapshot_module.same_folder
    root = "/home/someone/CallReady/backend"
    for label in (root, root + "/", "/home/someone//CallReady/backend"):
        assert same(label, root, paths=posixpath), label
    for label in (root.upper(), root + "-alpha", "/home/someone/CallReady", "\\home\\someone\\CallReady\\backend", ""):
        assert not same(label, root, paths=posixpath), label


def test_a_container_compose_names_that_is_not_running_is_refused(snapshot_module, monkeypatch, capsys):
    """Compose lists running containers only, but one can stop between the two calls. This refusal
    predates S1-8c and had no test."""
    docker = fake_docker(snapshot_module, monkeypatch, running="false")

    assert snapshot_module.main(["create", "--database", "kmp_obj02_test"]) == 2

    out = capsys.readouterr().out
    assert f"REFUSED: the container {CONTAINER_ID} is not running (docker compose up -d)" in out
    assert "Nothing was run in the container." in out
    assert [kind(command) for command, _ in docker.commands] == ["compose", "label", "running"]


def test_with_no_container_snapshot_dumps_from_the_container_compose_names_and_records_it(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    media_root = tmp_path / "media"
    (media_root / "documents").mkdir(parents=True)
    (media_root / "documents" / "a.txt").write_bytes(b"an upload")
    out_dir = tmp_path / "snapshot"
    monkeypatch.setattr(snapshot_module.check_flm, "flm_version",
                        lambda: SimpleNamespace(as_record=lambda: {"cli": "v0.9.39", "server": "v0.9.39"}))
    monkeypatch.setattr(snapshot_module.measurement_record, "run_record",
                        lambda **fields: {"commit_sha": "c" * 40, "uncommitted_tracked_changes": False,
                                          "database": fields["database"], "flm_version": fields["flm"]})
    docker = fake_docker(snapshot_module, monkeypatch)

    assert snapshot_module.main(["snapshot", "--database", "kmp_obj02_test", "--media-root",
                                 str(media_root), "--out-dir", str(out_dir)]) == 0

    assert docker.commands[0] == (COMPOSE_PS, REPOSITORY_ROOT)
    assert {ran_in(command) for command, _ in docker.commands[1:]} == {CONTAINER_ID}
    assert [script_of(command) for command, _ in docker.commands if kind(command) == "exec"] == [
        snapshot_module.PG_DUMP, snapshot_module.PG_DUMP_VERSION,
    ]
    record = json.loads((out_dir / "snapshot.json").read_text(encoding="utf-8"))
    assert record["container"] == CONTAINER_ID


def test_with_no_container_restore_into_creates_the_copy_in_the_container_compose_names(
    snapshot_module, monkeypatch, tmp_path, capsys
):
    folder, record = make_snapshot(tmp_path)
    write_record(snapshot_module, folder, record)
    docker = fake_docker(snapshot_module, monkeypatch)

    assert restore_into(snapshot_module, folder, media_root=tmp_path / "copy-media") == 0

    assert docker.commands[0] == (COMPOSE_PS, REPOSITORY_ROOT)
    assert {ran_in(command) for command, _ in docker.commands[1:]} == {CONTAINER_ID}
    assert [(script_of(command), command[-1]) for command, _ in docker.commands
            if kind(command) == "exec"] == [
        (snapshot_module.CREATEDB, "kmp_voyage_test"),
        (snapshot_module.PG_RESTORE, "kmp_voyage_test"),
    ]


# --- accepted alternatives (1 November 2026, frozen with both sets) ---------------------------


@pytest.mark.parametrize("answer", [
    "Full-time staff need at least 12 characters.",
    "Passwords must be 12-character minimum.",
    "Use twelve or more characters.",
    "At least twelve characters.",
])
def test_a_correct_answer_in_any_accepted_form_is_found(scripts, answer):
    question_set = scripts("question_set")
    accepted = ["12 characters", "12-character", "twelve or more characters"]
    assert question_set.matching_form("twelve characters", accepted, answer) is not None


@pytest.mark.parametrize("expected, accepted, answer", [
    ("five years", ["5 years"], "Records are kept for 15 years."),
    ("twenty-three", ["23"], "In 2023 the test ran again."),
    ("seventy-five dollars", ["$75"], "Meals are reimbursed up to $750 per day."),
    ("ten percent", ["10%"], "A 110% contingency is held."),
    ("fifty kilometres", ["50 km"], "Backups are kept 150 km away."),
    ("thirty days", ["30 days"], "Requests are answered within 300 days."),
])
def test_a_wrong_number_never_matches_an_accepted_alternative(scripts, expected, accepted, answer):
    assert scripts("question_set").matching_form(expected, accepted, answer) is None


def test_the_expected_phrase_still_matches_as_a_substring_and_its_form_is_recorded(scripts):
    question_set = scripts("question_set")
    assert question_set.matching_form("reconnect", [], "They will be reconnected.") == "reconnect"
    assert question_set.matching_form("ten percent", ["10%"], "It is 10% of the budget.") == "10%"
    assert question_set.matching_form("ten percent", ["10%"], "Ten   PERCENT of it.") == "ten percent"


def test_currency_and_percent_forms_match_at_a_sentence_end(scripts):
    question_set = scripts("question_set")
    assert question_set.matching_form("seventy-five dollars", ["$75"], "Up to $75.") == "$75"
    assert question_set.matching_form("seventy-five dollars", ["$75"], "Up to $75.00 a day") == "$75"
    assert question_set.matching_form("ten percent", ["10%"], "(10%)") == "10%"


def test_accepted_must_be_a_list_of_alternatives_beside_an_expected_answer(scripts):
    question_set = scripts("question_set")
    base = {"id": "x1", "kind": "ordinary", "role": APPLICANT_ROLE_NAME, "source": "D01",
            "question": "How much annual leave do I earn?", "expected_answer": "1.67 days"}
    bounds = {"minimum_length": 10, "maximum_length": 500,
              "roles": (APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME)}
    assert not question_set.problems([{**base, "accepted": ["1.67"]}], **bounds)
    assert question_set.problems([{**base, "accepted": "1.67"}], **bounds)
    assert question_set.problems([{**base, "accepted": [""]}], **bounds)
    no_answer = {"id": "n1", "kind": "no-answer", "role": APPLICANT_ROLE_NAME, "source": None,
                 "question": "What is the dress code for staff?", "expected_answer": None,
                 "accepted": ["anything"]}
    assert question_set.problems([no_answer], **bounds)


def test_a_scoped_runs_alternatives_go_only_to_the_role_that_expects_the_answer(scripts):
    """A role-"both" question is valid as written, and expands to one run per role: the
    Administrator's expects the answer and carries it with its alternatives, the Applicant's
    expects none and carries neither. Since CallReady's C-16 this is the one test of the expansion;
    the frozen thirty-question set showed it on four questions until then."""
    question_set = scripts("question_set")
    roles = (APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME)
    scoped = {"id": "s9", "kind": "scoped", "role": "both", "source": "D15",
              "question": "How much of each budget is held back?", "expected_answer": "ten percent",
              "accepted": ["10%"],
              "expected_by_role": {ADMINISTRATOR_ROLE_NAME: "answer", APPLICANT_ROLE_NAME: "no-answer"}}
    assert question_set.problems([scoped], minimum_length=10, maximum_length=500, roles=roles) == []

    runs = {run["role"]: run for run in question_set.expand_runs([scoped], roles)}
    administrator, employee = runs[ADMINISTRATOR_ROLE_NAME], runs[APPLICANT_ROLE_NAME]
    assert (administrator["run_id"], administrator["expects_answer"], administrator["expected_answer"]) == (
        f"s9@{ADMINISTRATOR_ROLE_NAME}", True, "ten percent")
    assert administrator["accepted"] == ["10%"]
    assert (employee["run_id"], employee["expects_answer"], employee["expected_answer"]) == (
        f"s9@{APPLICANT_ROLE_NAME}", False, None)
    assert employee["accepted"] == []


def test_a_thread_turns_alternatives_count_and_a_wrong_number_does_not(scripts):
    thread_set = scripts("thread_set")
    assert thread_set.phrase_found(["eighty-six percent"], ["Satisfaction was 86%."], ["86%"])
    assert not thread_set.phrase_found(["eighty-six percent"], ["Satisfaction was 186%."], ["86%"])
    assert thread_set.phrase_found(["thirty days"], ["Up to thirty days carries over."])


def test_a_miss_says_where_the_source_stood_and_where_the_run_ended(scripts):
    harness = scripts("citation_harness")
    QuestionResult = harness.QuestionResult

    def result(**overrides):
        fields = {"question_id": "q01", "kind": "ordinary", "role": APPLICANT_ROLE_NAME,
                  "question": "How much leave?", "expects_answer": True, "base_id": "q01",
                  "source": "D01", "expected_answer": "1.67 days"}
        fields.update(overrides)
        return QuestionResult(**fields)

    path_a = result(source_rank=4, source_score=0.21)
    path_b = result(question_id="q02", source_rank=1, source_score=0.55, generation_called=True)
    not_candidate = result(question_id="q03", source_rank=None, source_score=None)
    found = result(question_id="q04", expected_answer_found=True, expected_answer_form="1.67 days")
    rows = {row["id"]: row for row in harness.miss_rows([path_a, path_b, not_candidate, found], 0.30)}
    assert set(rows) == {"q01", "q02", "q03"}
    assert rows["q01"]["ended"] == "path A" and rows["q01"]["above_threshold"] is False
    assert rows["q02"]["ended"] == "path B" and rows["q02"]["above_threshold"] is True
    assert rows["q03"]["source_rank"] is None and rows["q03"]["above_threshold"] is None


def test_a_miss_row_is_judged_against_the_threshold_its_own_run_applied(scripts):
    """D-120: with no --threshold, each row reads the floor its run applied, not None.

    The CLI's --threshold has defaulted to None since D-120, meaning the embedding model's own
    value. miss_rows compared each score with that None, which raised TypeError at the end of a
    full run: after every question had been asked, and before the record was written.
    """
    harness = scripts("citation_harness")
    voyage = harness.QuestionResult(question_id="q01", kind="ordinary", role=APPLICANT_ROLE_NAME,
                                    question="How much leave?", source="D01",
                                    expected_answer="1.67 days", source_rank=1,
                                    source_score=0.28, threshold=0.2687)

    (row,) = harness.miss_rows([voyage], None)  # what main() passes with no --threshold
    assert row["threshold"] == 0.2687 and row["above_threshold"] is True

    (row,) = harness.miss_rows([voyage], 0.30)  # an explicit override still governs
    assert row["threshold"] == 0.30 and row["above_threshold"] is False


class FixedVectorService:
    """Embeds every question as the first axis, under STUB_EMBEDDING_MODEL; cites the first passage."""

    def __init__(self, dimension):
        self.dimension = dimension

    def embed(self, texts, *, input_type=None):
        from apps.ai.base import EmbeddingResult
        from apps.ai.testing import STUB_EMBEDDING_MODEL

        vector = [1.0] + [0.0] * (self.dimension - 1)
        return EmbeddingResult(vectors=[vector for _ in texts], model=STUB_EMBEDDING_MODEL,
                               dimension=self.dimension)

    def generate_statements(self, question, passages, on_attempt=None):
        from apps.ai.base import Statement, StatementList

        return StatementList(statements=[Statement(text="Ridgeline.", chunk_id=passages[0].chunk_id)])


def test_a_run_records_the_threshold_its_embedding_model_gets(scripts, monkeypatch):
    """D-120: measure() records the floor it applied: the model's own, unless overridden."""
    from uuid import uuid4

    from django.conf import settings

    import apps.ai
    from apps.ai.testing import STUB_EMBEDDING_MODEL
    from apps.core.constants import RELEVANCE_THRESHOLD, RELEVANCE_THRESHOLD_BY_MODEL
    from apps.documents.models import ContentChunk

    harness = scripts("citation_harness")
    dimension = settings.EMBEDDING_DIMENSION
    cosine = 0.25  # under the unlisted model's 0.30, over the value listed below
    chunk = ContentChunk(
        id=uuid4(), source_type="document", source_id=uuid4(), chunk_index=0,
        chunk_text="Ridgeline.", embedding=[cosine, (1 - cosine * cosine) ** 0.5] + [0.0] * (dimension - 2),
        embedding_model=STUB_EMBEDDING_MODEL, embedding_dimension=dimension,
        visible_to_roles=[APPLICANT_ROLE_NAME],
    )
    service = FixedVectorService(dimension)
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: service)
    question = {"id": "q01", "kind": "ordinary", "role": APPLICANT_ROLE_NAME,
                "question": "Who caters the offsite?"}

    unlisted = harness.run_question(question, [chunk], service)
    assert unlisted.threshold == RELEVANCE_THRESHOLD and not unlisted.generation_called

    monkeypatch.setitem(RELEVANCE_THRESHOLD_BY_MODEL, STUB_EMBEDDING_MODEL, 0.2)
    listed = harness.run_question(question, [chunk], service)
    assert listed.threshold == 0.2 and listed.generation_called

    overridden = harness.run_question(question, [chunk], service, 0.24)
    assert overridden.threshold == 0.24 and overridden.generation_called
