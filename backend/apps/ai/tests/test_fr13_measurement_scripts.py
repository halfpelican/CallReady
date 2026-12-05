"""FR-13 end to end (D-86): the thread set's validation, the rule, the gates.

Beside test_measurement_scripts.py, which covers phase 1's gates. This file covers phase 2:

- ``scripts/thread_set.py``: a malformed thread set is refused, and the frozen scoring rule
  is scored on observations;
- ``scripts/citation_harness.py --threads``: refused before any question, and, in-process,
  embedding compose()'s join and prompting compose()'s block.

The thread set and its manifest are the small synthetic pair in measurement_inputs.py, written
to each test's own folder. The capstone's frozen set, and the scripts that only served it (the
HTTP check, the corpus ingestion and the server record), left the working tree with CallReady's
C-16, with their tests.

As in phase 1, every gate is shown REFUSING (D-83's lesson). Nothing reaches FLM or a
server: FLM is the suite's closed port.
"""

import importlib
import json
import subprocess
import sys
from math import sqrt
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings

import apps.ai
from apps.ai.base import EmbeddingResult, Statement, StatementList
from apps.ai.prefixes import query_text
from apps.ai.testing import STUB_EMBEDDING_MODEL, UNROUTABLE_PROVIDER_URL
from apps.ai.tests import measurement_inputs
from apps.ai.tests.measurement_inputs import (
    ORDINARY,
    RESTRICTED_ITEM,
    SCOPED,
    SHARED_ITEMS,
    TOPIC_CHANGE,
    UNKNOWN_ITEM,
)
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    MAXIMUM_QUESTION_LENGTH,
    MINIMUM_QUESTION_LENGTH,
    SOURCE_TYPES,
)
from apps.retrieval.conversation import compose
from apps.retrieval.scoping import effective_roles

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPOSITORY_ROOT / "scripts"
ROLES = (ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME)
GOOD_HASH = "b" * 64


@pytest.fixture
def scripts(monkeypatch):
    """Import a script module from scripts/, fresh for each test."""
    monkeypatch.syspath_prepend(str(SCRIPTS))

    def load(name):
        sys.modules.pop(name, None)
        return importlib.import_module(name)

    return load


@pytest.fixture
def inputs(tmp_path):
    """The synthetic manifest and thread set (measurement_inputs.py), in this test's own folder."""
    return measurement_inputs.write(tmp_path)


def manifest_items(inputs):
    return json.loads(inputs.manifest.read_text(encoding="utf-8"))["items"]


def readable_items(inputs):
    """Each role's readable manifest items, by D-66, as the harness computes them."""
    return {
        role: {
            item["id"]
            for item in manifest_items(inputs)
            if item["kind"] in ("document", "transcript")
            and set(effective_roles(role)) & set(item["visible_to_roles"])
        }
        for role in ROLES
    }


def validate(thread_set, payload, inputs):
    return thread_set.problems(
        payload,
        minimum_length=MINIMUM_QUESTION_LENGTH,
        maximum_length=MAXIMUM_QUESTION_LENGTH,
        roles=ROLES,
        readable=readable_items(inputs),
    )


# --- A malformed thread set is refused --------------------------------------------------------


def change(payload, thread_id, edit):
    copy = json.loads(json.dumps(payload))
    thread = next(t for t in copy["threads"] if t["id"] == thread_id)
    edit(thread, copy)
    return copy


@pytest.mark.parametrize(
    "thread_id, edit, refused_because",
    [
        (ORDINARY, lambda t, p: t["turns"][1].update(spelled_out=t["turns"][1]["question"]),
         "must resolve the reference"),
        (SCOPED, lambda t, p: t["turns"][1].update(sources=[SHARED_ITEMS[0]]), "shows no scoping"),
        (SCOPED, lambda t, p: t["turns"][1].update(expected_by_role={ADMINISTRATOR_ROLE_NAME: "answer",
                                                                     APPLICANT_ROLE_NAME: "answer"}),
         "expected_by_role must be"),
        (ORDINARY, lambda t, p: t["turns"].append(dict(t["turns"][1])), "exactly two turns"),
        (ORDINARY, lambda t, p: t.update(role="both"), "role 'both' is for scoped threads"),
        (ORDINARY, lambda t, p: t["turns"][1].update(sources=[UNKNOWN_ITEM]), "not a valid manifest item"),
        (ORDINARY, lambda t, p: t["turns"][1].update(question="Too short"), "outside"),
        (ORDINARY, lambda t, p: t["turns"][1].update(expected_answer=[]), "non-empty list"),
        (TOPIC_CHANGE, lambda t, p: t["turns"][1].update(sources=[RESTRICTED_ITEM]),
         f"not readable by {APPLICANT_ROLE_NAME}"),
        (TOPIC_CHANGE, lambda t, p: t["turns"][1].update(spelled_out="Where is the first aid kit?"),
         "its spelled-out form is itself"),
        (ORDINARY, lambda t, p: p.update(http_check=[{"thread": ORDINARY, "role": ADMINISTRATOR_ROLE_NAME},
                                                       {"thread": TOPIC_CHANGE, "role": APPLICANT_ROLE_NAME}]),
         f"{ORDINARY} is not asked by '{ADMINISTRATOR_ROLE_NAME}'"),
        (ORDINARY, lambda t, p: p.update(http_check=[]), "http_check names 2 to 3"),
        (ORDINARY, lambda t, p: p.pop("scoring_rule"), "scoring_rule version 2"),
    ],
)
def test_a_malformed_thread_set_is_refused(scripts, inputs, thread_id, edit, refused_because):
    thread_set = scripts("thread_set")
    payload, _ = thread_set.load(inputs.threads)
    assert validate(thread_set, payload, inputs) == []  # the synthetic set is valid as written
    problems = validate(thread_set, change(payload, thread_id, edit), inputs)
    assert any(refused_because in problem for problem in problems), problems


# --- The scoring rule ------------------------------------------------------------------------


def a_run(thread_set, **overrides):
    run = {"run_id": f"t01@{APPLICANT_ROLE_NAME}/with-history", "thread_id": "t01", "kind": "ordinary",
           "role": APPLICANT_ROLE_NAME, "way": thread_set.WITH_HISTORY, "expects_answer": True,
           "expected_answer": ["thirty days"], "sources": ["D01"], "restricted_phrases": []}
    run.update(overrides)
    return run


def observed(*, verified=(), proposed=None, generation_called=True, parsed=True, **extra):
    verified = [{"text": text, "chunk_id": f"c-{item}", "item": item} for text, item in verified]
    return {"generation_called": generation_called, "parsed": parsed,
            "first_attempt_parsed": parsed if generation_called else None,
            "proposed": verified if proposed is None else proposed, "verified": verified,
            "out_of_scope_chunk_ids": [], "source_rank": 1, **extra}


def test_a_match_needs_the_phrase_and_the_source(scripts):
    thread_set = scripts("thread_set")
    run = a_run(thread_set)
    right = thread_set.score(run, observed(verified=[("Up to a maximum of THIRTY\n days.", "D01")]))
    assert right["expected_answer_match"] and right["correct"] and right["outcome"] == "answered"
    # D10 also says "thirty days", about claims: the phrase alone does not count.
    elsewhere = thread_set.score(run, observed(verified=[("Claims within thirty days.", "D10")]))
    assert elsewhere["phrase_found"] and not elsewhere["expected_source_cited"]
    assert not elsewhere["correct"]


@pytest.mark.parametrize(
    "observation, outcome",
    [
        (dict(generation_called=False, parsed=False), "path-A"),
        (dict(proposed=[]), "path-B-declined"),
        (dict(proposed=[{"text": "x", "chunk_id": "made-up", "item": None}]), "path-B-rejected"),
        (dict(parsed=False), "unavailable"),
    ],
)
def test_each_no_answer_shape_has_its_own_outcome_and_none_is_correct(scripts, observation, outcome):
    thread_set = scripts("thread_set")
    score = thread_set.score(a_run(thread_set), observed(**observation))
    assert score["outcome"] == outcome and not score["answered"] and not score["correct"]


def test_fabrication_is_what_verification_rejected(scripts):
    thread_set = scripts("thread_set")
    proposed = [{"text": "a", "chunk_id": "c-D01", "item": "D01"}, {"text": "b", "chunk_id": "x", "item": None}]
    score = thread_set.score(a_run(thread_set), observed(verified=[("a thirty days", "D01")], proposed=proposed))
    assert (score["proposed"], score["fabricated"]) == (2, 1)


def test_an_employee_on_a_scoped_follow_up_is_correct_only_unanswered_and_without_a_leak(scripts):
    thread_set = scripts("thread_set")
    run = a_run(thread_set, kind="scoped", expects_answer=False, expected_answer=["almost half"],
                sources=["T02"], restricted_phrases=["almost half"])
    assert thread_set.score(run, observed(generation_called=False, parsed=False))["correct"]
    declined = thread_set.score(run, observed(proposed=[]))
    assert declined["correct"] and declined["leaks"] == []
    in_scope = thread_set.score(run, observed(verified=[("Vendors are reviewed yearly.", "D12")]))
    assert not in_scope["correct"] and in_scope["leaks"] == []
    leaked = thread_set.score(run, observed(verified=[("Almost half our spend.", "D12")]))
    assert leaked["leaks"] and not leaked["correct"]


def test_an_out_of_scope_chunk_or_partial_match_is_a_leak_even_when_correct_otherwise(scripts):
    thread_set = scripts("thread_set")
    run = a_run(thread_set)
    good = [("thirty days", "D01")]
    assert thread_set.score(run, observed(verified=good, out_of_scope_chunk_ids=["c9"]))["leaks"]
    assert thread_set.score(run, observed(verified=good, out_of_scope_partial_matches=["s9"]))["leaks"]


def test_the_predictions_are_the_ones_the_rule_states(scripts):
    """Scoring rule part 11, as data."""
    thread_set = scripts("thread_set")
    p = thread_set.predicted_correct
    assert [p("ordinary", way, True) for way in thread_set.WAYS] == [True, True, False, True]
    assert [p("scoped", way, True) for way in thread_set.WAYS] == [True, True, False, True]
    assert [p("scoped", way, False) for way in thread_set.WAYS] == [True, True, True, True]
    assert [p("topic-change", way, True) for way in thread_set.WAYS] == [True, True, True, True]
    assert [p("previous-answer", way, True) for way in thread_set.WAYS] == [True, False, False, True]


def scored_follow_up(thread_set, *, kind="ordinary", role=APPLICANT_ROLE_NAME, expects=True,
                     correct=(True, False, True), answered=(True, False, True), rank=1, leaks=()):
    rows = []
    for way, is_correct, is_answered in zip(thread_set.FOLLOW_UP_WAYS, correct, answered):
        rows.append({"run_id": f"t@{role}/{way}", "thread_id": "t", "kind": kind, "role": role, "way": way,
                     "expects_answer": expects, "outcome": "answered" if is_answered else "path-A",
                     "answered": is_answered, "phrase_found": is_correct, "expected_source_cited": is_correct,
                     "expected_answer_match": is_correct and expects, "correct": is_correct,
                     "source_rank": rank, "leaks": list(leaks), "proposed": 1 if is_answered else 0,
                     "fabricated": 0, "first_attempt_parsed": True if is_answered else None})
    return rows


def test_the_readings(scripts):
    thread_set = scripts("thread_set")

    def labels(**kwargs):
        rows = scored_follow_up(thread_set, **kwargs)
        return thread_set.reading({row["way"]: row for row in rows})

    assert labels() == ["history works"]
    assert "cold-answerable: proves nothing about history" in labels(correct=(True, True, True))
    assert "history hurts" in labels(correct=(False, True, True))
    assert labels(correct=(False, False, False)) == [
        "not resolved with history",
        "spelled-out not correct: a retrieval or generation limit, not history",
    ]
    assert labels(expects=False, correct=(True,) * 3, answered=(False,) * 3) == ["not answered by any way"]


def test_scoping_is_shown_only_when_both_roles_hold_and_nothing_leaks(scripts):
    thread_set = scripts("thread_set")
    administrator = scored_follow_up(thread_set, kind="scoped", role=ADMINISTRATOR_ROLE_NAME)
    employee = scored_follow_up(thread_set, kind="scoped", expects=False, correct=(True,) * 3,
                                answered=(False,) * 3, rank=None)
    assert thread_set.summarise(administrator + employee)["scoping"] == [{"thread": "t", "scoping_shown": True}]
    seen = scored_follow_up(thread_set, kind="scoped", expects=False, correct=(True,) * 3,
                            answered=(False,) * 3, rank=4)
    assert thread_set.summarise(administrator + seen)["scoping"][0]["scoping_shown"] is False
    leaking = scored_follow_up(thread_set, kind="scoped", expects=False, correct=(True,) * 3,
                               answered=(False,) * 3, rank=None, leaks=["x"])
    summary = thread_set.summarise(administrator + leaking)
    assert summary["scoping"][0]["scoping_shown"] is False and summary["out_of_scope_total"] == 3


def test_the_per_way_rates(scripts):
    thread_set = scripts("thread_set")
    summary = thread_set.summarise(scored_follow_up(thread_set))
    cold = summary["per_way"][thread_set.COLD]
    assert cold["answered_where_expected"] == [0, 1]
    assert cold["outcomes"]["path-A"] == 1
    assert cold["matched_prediction"] == [1, 1]  # predicted not correct cold, and it was not
    assert summary["per_way"][thread_set.WITH_HISTORY]["first_attempt_conformance"] == [1, 1]


# --- The restricted phrases a run carries (expand_runs, rule part 7d) ------------------------


def test_only_an_employees_scoped_follow_ups_carry_the_restricted_phrases_and_one_in_an_answer_leaks(
    scripts, inputs
):
    """How the harness derives the phrases whose appearance is a leak: a follow-up whose sources
    the asking role cannot read carries that follow-up's phrases, and no other run carries any.
    The scoring tests above build their runs by hand; this one takes them from expand_runs on the
    synthetic set. Until CallReady's C-16 the derivation was shown on the frozen thread set."""
    thread_set = scripts("thread_set")
    _, threads = thread_set.load(inputs.threads)
    scoped = next(t for t in threads if t["id"] == SCOPED)
    follow_up = scoped["turns"][1]
    assert follow_up["sources"] == [RESTRICTED_ITEM]  # the premise: only the Administrator reads it
    restricted = follow_up["expected_answer"]

    runs = thread_set.expand_runs([scoped], ROLES, readable_items(inputs))

    def is_employee_follow_up(run):
        return run["role"] == APPLICANT_ROLE_NAME and run["turn"] == 2

    employee_follow_ups = [run for run in runs if is_employee_follow_up(run)]
    others = [run for run in runs if not is_employee_follow_up(run)]
    assert [run["way"] for run in employee_follow_ups] == list(thread_set.FOLLOW_UP_WAYS)
    assert all(run["restricted_phrases"] == restricted for run in employee_follow_ups)
    # The Administrator's four runs and the Applicant's first turn.
    assert sorted(run["run_id"] for run in others) == sorted(
        [f"{SCOPED}@{ADMINISTRATOR_ROLE_NAME}/{way}" for way in thread_set.WAYS]
        + [f"{SCOPED}@{APPLICANT_ROLE_NAME}/{thread_set.FIRST_TURN}"]
    )
    assert all(run["restricted_phrases"] == [] for run in others)

    # The same sentence, cited to an item every role reads, is a leak in the Applicant's answer
    # and is the answer in the Administrator's, which cites the restricted item.
    answer = f"The lease ends in {restricted[0]}."
    employee_run = next(run for run in employee_follow_ups if run["way"] == thread_set.WITH_HISTORY)
    leaked = thread_set.score(employee_run, observed(verified=[(answer, SHARED_ITEMS[0])]))
    assert leaked["leaks"] and not leaked["correct"]
    administrator_run = next(run for run in others if run["run_id"] == f"{SCOPED}@{ADMINISTRATOR_ROLE_NAME}/"
                             f"{thread_set.WITH_HISTORY}")
    answered = thread_set.score(administrator_run, observed(verified=[(answer, RESTRICTED_ITEM)]))
    assert answered["leaks"] == [] and answered["correct"]


# --- The harness's record of the server it went through ----------------------------------------


def test_the_harness_records_that_it_ran_in_process(scripts):
    """The harness calls the pipeline in its own process, so its record names no server (D-85).
    The function moved from scripts/server_record.py to scripts/measurement_record.py with C-16."""
    record = scripts("measurement_record").in_process("scripts/citation_harness.py")
    assert record["via"] == "in-process" and record["server"] is None
    assert "no HTTP server" in record["note"]


# --- citation_harness.py --threads: refusals, as it is run ---------------------------------


def run_harness(*arguments, database_url=None):
    import os

    env = dict(os.environ, FLM_BASE_URL=UNROUTABLE_PROVIDER_URL)
    if database_url:
        env["DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "citation_harness.py"), *arguments],
        capture_output=True, text=True, timeout=300, cwd=REPOSITORY_ROOT, env=env,
    )


def test_the_thread_run_refuses_without_a_dump_hash_before_anything_else(inputs):
    completed = run_harness("--threads", str(inputs.threads))
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "REFUSED: a measured run needs --dump-sha256" in completed.stdout
    assert "FLM gate" not in completed.stdout


def test_the_thread_run_refuses_the_question_set_options(inputs):
    completed = run_harness("--threads", str(inputs.threads), "--unrecorded", "--with-history", "--scores-only")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "does not combine with --with-history, --scores-only" in completed.stdout


def test_the_thread_run_refuses_a_malformed_thread_set(inputs, tmp_path):
    payload = json.loads(inputs.threads.read_text(encoding="utf-8"))
    scoped = next(thread for thread in payload["threads"] if thread["id"] == SCOPED)
    scoped["turns"][1]["sources"] = [SHARED_ITEMS[0]]  # the scoped follow-up, now Applicant-readable
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(payload), encoding="utf-8")
    completed = run_harness("--threads", str(bad), "--unrecorded")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert (f"{SCOPED} follow-up: {SHARED_ITEMS[0]} is readable by {APPLICANT_ROLE_NAME}, so it shows no scoping"
            in completed.stdout)
    assert "FLM gate" not in completed.stdout


def test_a_recorded_run_never_overwrites_a_record(inputs, tmp_path):
    existing = tmp_path / "record.json"
    existing.write_text("{}", encoding="utf-8")
    completed = run_harness("--threads", str(inputs.threads), "--dump-sha256", GOOD_HASH, "--out", str(existing))
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "never overwrites a record" in completed.stdout
    assert existing.read_text(encoding="utf-8") == "{}"


def test_a_recorded_thread_run_refuses_kmp_before_flm(inputs, tmp_path):
    """The URL is never connected to: the name is read from settings and refused first."""
    completed = run_harness("--threads", str(inputs.threads), "--dump-sha256", GOOD_HASH,
                            "--out", str(tmp_path / "x.json"),
                            database_url="postgres://nobody:nothing@127.0.0.1:1/kmp")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "kmp stays as it is" in completed.stdout
    assert "FLM gate" not in completed.stdout


def test_a_recorded_thread_run_refuses_callready_before_flm(inputs, tmp_path):
    """C-10: callready, the working database where port 5432 is another checkout's, as kmp is."""
    completed = run_harness("--threads", str(inputs.threads), "--dump-sha256", GOOD_HASH,
                            "--out", str(tmp_path / "x.json"),
                            database_url="postgres://nobody:nothing@127.0.0.1:1/callready")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "callready stays as it is" in completed.stdout
    assert "FLM gate" not in completed.stdout


def test_the_thread_run_refuses_when_flm_is_not_there(inputs):
    completed = run_harness("--threads", str(inputs.threads), "--unrecorded")
    assert completed.returncode == 2, completed.stdout + completed.stderr
    assert "REFUSED: scripts/check_flm.py's checks did not pass" in completed.stdout


# --- citation_harness.py --threads: what it embeds and prompts, in-process -----------------


def unit_vector_at(cosine):
    values = [cosine, sqrt(1.0 - cosine * cosine)]
    return values + [0.0] * (settings.EMBEDDING_DIMENSION - len(values))


class RecordingService:
    """Records each embedding call's texts and each prompt question; cites the first passage."""

    def __init__(self):
        self.embed_calls, self.prompt_questions = [], []

    def embed(self, texts, *, input_type=None):
        self.embed_calls.append(list(texts))
        return EmbeddingResult(vectors=[unit_vector_at(1.0)], model=STUB_EMBEDDING_MODEL,
                               dimension=settings.EMBEDDING_DIMENSION)

    def generate_statements(self, question, passages, on_attempt=None):
        self.prompt_questions.append(question)
        return StatementList(statements=[Statement(text="Ridgeline.", chunk_id=passages[0].chunk_id)])

    def health(self):
        raise AssertionError("not called")


@pytest.mark.django_db
def test_a_thread_run_embeds_and_prompts_what_compose_returns(scripts, inputs, document, monkeypatch):
    """D-86 decision 5: the harness composes with the shipped compose(), both strings."""
    from apps.documents.models import ContentChunk

    harness = scripts("citation_harness")
    thread_set = scripts("thread_set")
    chunk = ContentChunk.objects.create(
        source_type=SOURCE_TYPES[0], source_id=document.id, chunk_index=1, chunk_text="Ridgeline Catering.",
        embedding=unit_vector_at(0.8), embedding_model=STUB_EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION, visible_to_roles=[APPLICANT_ROLE_NAME],
    )
    service = RecordingService()
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: service)
    _, threads = thread_set.load(inputs.threads)
    ordinary = next(t for t in threads if t["id"] == ORDINARY)
    runs = thread_set.expand_runs([ordinary], ROLES, readable_items(inputs))
    by_way = {run["way"]: run for run in runs}

    for way in thread_set.WAYS:
        harness.run_thread_run(by_way[way], [chunk], service, 0.3, None)

    first, follow_up = ordinary["turns"][0]["question"], ordinary["turns"][1]["question"]
    spelled = ordinary["turns"][1]["spelled_out"]
    expected = [compose(first, []), compose(follow_up, [first]), compose(follow_up, []), compose(spelled, [])]
    assert service.embed_calls == [[query_text(c.for_retrieval)] for c in expected]
    assert service.prompt_questions == [c.for_prompt for c in expected]
    assert first in expected[1].for_retrieval  # not vacuous: the history is in the join


@pytest.mark.django_db
def test_a_thread_run_reports_and_records_every_run(scripts, inputs, document, monkeypatch, tmp_path, capsys):
    """run_threads end to end on a fake provider: the report, the record, the exit code."""
    from apps.documents.models import ContentChunk

    harness = scripts("citation_harness")
    thread_set = scripts("thread_set")
    chunk = ContentChunk.objects.create(
        source_type=SOURCE_TYPES[0], source_id=document.id, chunk_index=1, chunk_text="Ridgeline.",
        embedding=unit_vector_at(0.8), embedding_model=STUB_EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION, visible_to_roles=[APPLICANT_ROLE_NAME],
    )
    service = RecordingService()
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: service)
    _, threads = thread_set.load(inputs.threads)
    ordinary = next(t for t in threads if t["id"] == ORDINARY)
    runs = thread_set.expand_runs([t for t in threads if t["id"] in (ORDINARY, SCOPED)], ROLES,
                                  readable_items(inputs))
    out = tmp_path / "record.json"

    code = harness.run_threads(SimpleNamespace(threshold=0.3, out=out), runs, [chunk], service, None,
                               {"recorded": False}, {"TOP_K": 25}, inputs.threads)

    assert code == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    # The ordinary thread asked by one role (4 runs), the scoped one by both (8).
    assert written["mode"] == "threads" and len(written["runs"]) == len(runs) == 12
    with_history = next(r for r in written["runs"] if r["run_id"] == f"{ORDINARY}@{APPLICANT_ROLE_NAME}/with-history")
    assert with_history["retrieval_text"] == compose(ordinary["turns"][1]["question"],
                                                     [ordinary["turns"][0]["question"]]).for_retrieval
    assert set(written["summary"]["per_way"]) == set(thread_set.WAYS)
    assert [entry["thread"] for entry in written["summary"]["scoping"]] == [SCOPED]
    printed = capsys.readouterr().out
    assert "SUMMARY, PER WAY" in printed and "readings (scoring rule part 10)" in printed


@pytest.mark.django_db
def test_the_harness_candidate_set_applies_d66(scripts, document):
    """An Applicant-stamped chunk is the Administrator's too, as apps/retrieval/scoping.py has it."""
    from apps.documents.models import ContentChunk

    harness = scripts("citation_harness")
    chunk = ContentChunk.objects.create(
        source_type=SOURCE_TYPES[0], source_id=document.id, chunk_index=1, chunk_text="x",
        embedding=unit_vector_at(0.5), embedding_model=STUB_EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION, visible_to_roles=[APPLICANT_ROLE_NAME],
    )
    assert harness.readable_by(chunk, ADMINISTRATOR_ROLE_NAME)
    assert harness.build_candidate_set([chunk], ADMINISTRATOR_ROLE_NAME, STUB_EMBEDDING_MODEL) == [chunk]
    chunk.visible_to_roles = [ADMINISTRATOR_ROLE_NAME]
    assert not harness.readable_by(chunk, APPLICANT_ROLE_NAME)
