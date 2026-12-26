"""The run record (gated_dev.run_record): the RunRecord reader, writer and CLI."""

import json
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.review_history import ReviewHistory
from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.run_record_cli import RunRecordCli
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.run_record_writer import RunRecordWriter
from gd_testkit import GD
from gd_testkit.entrypoints import Entrypoints
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.run_record_repo import RunRecordRepo


def valid() -> dict:
    data = valid_v1()
    data["version"] = 2
    stages = [
        {
            "stage": "dev",
            "round": 1,
            "startedAt": "2026-12-01T10:05:00Z",
            "finishedAt": "2026-12-01T11:00:00Z",
            "model": "sonnet",
            "tier": "workhorse",
            "tokens": {"input": 1200, "output": 340},
        },
        {
            "stage": "review",
            "round": 1,
            "startedAt": "2026-12-01T11:05:00Z",
            "finishedAt": "2026-12-01T11:20:00Z",
            "model": None,
            "tier": None,
            "tokens": None,
        },
    ]
    result = {}
    for key, value in data.items():
        if key == "guidance":
            result["stages"] = stages
            value = {**value, "applied": {"dev": ["G-dev-2"]}}
        result[key] = value
    return result


def valid_v1() -> dict:
    return {
        "version": 1,
        "ticket": "PROJ-1",
        "title": "Demo ticket",
        "baseBranch": "main",
        "startedAt": "2026-12-01T10:00:00Z",
        "completedAt": "2026-12-01T12:30:00Z",
        "mode": "heavy",
        "modeHistory": [{"from": "light", "to": "heavy", "by": "orchestrator", "stage": "plan", "reason": "risk path"}],
        "planAutoApproved": True,
        "design": {"ran": True, "concept": "B", "revisions": 1, "autoApproved": False},
        "delivery": "pr",
        "devTier": "workhorse",
        "tasks": [{"task": "T1", "tier": "pawn"}, {"task": "T2", "tier": "workhorse"}],
        "devTierHistory": [{"from": "pawn", "to": "workhorse", "stage": "dev", "task": "T1", "reason": "failed twice"}],
        "reviewRounds": 2,
        "findings": [
            {"round": 1, "critical": 1, "important": 2, "minor": 0, "verdict": "CHANGES_REQUIRED"},
            {"round": 2, "critical": 0, "important": 0, "minor": 3, "verdict": "PASS"},
        ],
        "decisions": {"count": 3, "byStage": {"plan": 2, "unknown": 1}},
        "preflight": {"seeded": 3, "provisional": 1, "reopened": 0},
        "warnings": [{"stage": "verify", "command": "pytest tests/test_x.py", "reason": "known issue", "file": "tests/test_x.py"}],
        "prFeedbackRounds": 1,
        "guidance": {"commit": "abc1234", "files": ["dev.md", "plan.md"]},
        "pluginVersion": "1.3.0",
    }


def text(data: dict) -> str:
    return json.dumps(data, indent=2) + "\n"


def mutated(path: list, value) -> dict:
    data = valid()
    target = data
    for part in path[:-1]:
        target = target[part]
    if value is KeyError:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return data


def test_a_valid_record_exposes_every_field():
    data = valid()
    record = RunRecord(text(data))
    assert record.version == 2
    assert record.ticket == "PROJ-1"
    assert record.title == "Demo ticket"
    assert record.base_branch == "main"
    assert record.started_at == "2026-12-01T10:00:00Z"
    assert record.completed_at == "2026-12-01T12:30:00Z"
    assert record.mode == "heavy"
    assert record.mode_history == data["modeHistory"]
    assert record.plan_auto_approved is True
    assert record.design == data["design"]
    assert record.delivery == "pr"
    assert record.dev_tier == "workhorse"
    assert record.tasks == data["tasks"]
    assert record.dev_tier_history == data["devTierHistory"]
    assert record.review_rounds == 2
    assert record.findings == data["findings"]
    assert record.decisions == data["decisions"]
    assert record.preflight == data["preflight"]
    assert record.warnings == data["warnings"]
    assert record.pr_feedback_rounds == 1
    assert record.stages == data["stages"]
    assert record.guidance == data["guidance"]
    assert record.plugin_version == "1.3.0"


def test_data_round_trips_in_key_order():
    shuffled = dict(reversed(list(valid().items())))
    record = RunRecord(text(shuffled))
    assert record.data() == valid()
    assert tuple(record.data()) == RunRecord.KEYS
    assert RunRecord.VERSION == 2
    assert RunRecord.VERSIONS == (1, 2)


def test_a_record_with_nulls_and_empty_lists_is_valid():
    data = valid()
    data.update(startedAt=None, devTier=None, tasks=[], modeHistory=[], devTierHistory=[], reviewRounds=0, findings=[], warnings=[])
    data["decisions"] = {"count": 0, "byStage": {}}
    data["guidance"] = {"commit": None, "files": [], "applied": {}}
    data["stages"] = []
    data["findings"] = [{"round": 1, "critical": 0, "important": 0, "minor": 0, "verdict": None}]
    record = RunRecord(text(data))
    assert record.started_at is None
    assert record.dev_tier is None
    assert record.guidance == {"commit": None, "files": [], "applied": {}}
    assert record.stages == []
    assert record.findings[0]["verdict"] is None


def test_the_properties_and_data_return_copies():
    record = RunRecord(text(valid()))
    record.findings.append({})
    record.guidance["files"].append("x.md")
    record.guidance["applied"]["dev"].append("G-dev-9")
    record.stages[0]["tokens"]["input"] = 0
    record.stages.append({})
    record.data()["decisions"]["count"] = 99
    assert len(record.findings) == 2
    assert len(record.stages) == 2
    assert record.stages[0]["tokens"] == {"input": 1200, "output": 340}
    assert record.guidance["applied"] == {"dev": ["G-dev-2"]}
    assert record.guidance["files"] == ["dev.md", "plan.md"]
    assert record.decisions["count"] == 3


def reject(raw: str, message: str) -> None:
    with pytest.raises(RunRecordError) as raised:
        RunRecord(raw)
    assert message in str(raised.value)


def test_invalid_json_is_rejected():
    reject("{not json", "invalid JSON")
    reject("", "invalid JSON")


@pytest.mark.parametrize("raw", ["[]", "null", '"text"', "1", "true"])
def test_a_non_object_is_rejected(raw):
    reject(raw, "not a JSON object")


def test_a_missing_version_is_rejected():
    data = valid()
    del data["version"]
    reject(text(data), "missing version")
    reject("{}", "missing version")


@pytest.mark.parametrize("version", [0, 3, "2", True, 2.0, None, [2], "1", 1.0])
def test_an_unknown_version_is_rejected(version):
    data = valid()
    data["version"] = version
    reject(text(data), "unknown version")
    reject(text(data), "this plugin reads versions 1 and 2")


def test_a_version_1_record_reads_with_no_stages_and_no_applied_guidance():
    data = valid_v1()
    record = RunRecord(text(data))
    assert record.version == 1
    assert record.stages == []
    assert record.guidance == {**data["guidance"], "applied": {}}
    assert record.data() == data
    assert "stages" not in record.data()
    assert "applied" not in record.data()["guidance"]


def test_a_version_1_record_without_design_reads_too():
    data = valid_v1()
    del data["design"]
    assert RunRecord(text(data)).data() == data


def test_a_version_1_record_with_stages_or_applied_guidance_is_rejected():
    with_stages = valid_v1()
    with_stages["stages"] = []
    reject(text(with_stages), "unknown key stages")
    with_applied = valid_v1()
    with_applied["guidance"]["applied"] = {}
    reject(text(with_applied), "guidance: unknown key applied")


def test_a_version_2_record_needs_stages_and_applied_guidance():
    reject(text(mutated(["stages"], KeyError)), "missing key stages")
    reject(text(mutated(["guidance", "applied"], KeyError)), "guidance: missing key applied")


@pytest.mark.parametrize("key", [k for k in RunRecord.KEYS if k != "version" and k not in RunRecord.OPTIONAL_KEYS])
def test_a_missing_key_is_rejected(key):
    reject(text(mutated([key], KeyError)), f"missing key {key}")


def test_design_and_preflight_are_the_only_optional_keys_and_have_their_places():
    assert RunRecord.OPTIONAL_KEYS == ("design", "preflight")
    assert RunRecord.KEYS[RunRecord.KEYS.index("planAutoApproved") + 1] == "design"
    assert RunRecord.KEYS[RunRecord.KEYS.index("decisions") + 1] == "preflight"
    assert RunRecord.KEYS[RunRecord.KEYS.index("prFeedbackRounds") + 1 :][:1] == ("stages",)
    assert RunRecord.KEYS_V1 == tuple(key for key in RunRecord.KEYS if key != "stages")
    assert RunRecord.VERSION == 2
    assert RunRecord.VERSIONS == (1, 2)


def test_a_record_without_design_is_valid_and_reads_as_the_default():
    data = mutated(["design"], KeyError)
    record = RunRecord(text(data))
    assert RunRecord.DESIGN_DEFAULT == {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}
    assert record.design == RunRecord.DESIGN_DEFAULT
    assert "design" not in record.data()
    assert record.data() == data


@pytest.mark.parametrize("record_of_version", [valid_v1, valid])
def test_a_record_without_preflight_is_valid_and_reads_as_zeros(record_of_version):
    data = record_of_version()
    del data["preflight"]
    record = RunRecord(text(data))
    assert RunRecord.PREFLIGHT_DEFAULT == {"seeded": 0, "provisional": 0, "reopened": 0}
    assert record.preflight == RunRecord.PREFLIGHT_DEFAULT
    assert "preflight" not in record.data()
    assert record.data() == data


def test_the_preflight_property_returns_copies():
    data = valid()
    del data["preflight"]
    record = RunRecord(text(data))
    record.preflight["seeded"] = 9
    assert record.preflight["seeded"] == 0
    assert RunRecord.PREFLIGHT_DEFAULT["seeded"] == 0
    full = RunRecord(text(valid()))
    full.preflight["seeded"] = 9
    assert full.preflight["seeded"] == 3


def test_the_design_property_returns_copies():
    record = RunRecord(text(mutated(["design"], KeyError)))
    record.design["ran"] = True
    assert record.design["ran"] is False
    assert RunRecord.DESIGN_DEFAULT["ran"] is False
    full = RunRecord(text(valid()))
    full.design["concept"] = "Z"
    assert full.design["concept"] == "B"


def test_a_design_concept_may_be_null_and_the_mode_history_may_name_design():
    data = valid()
    data["design"] = {"ran": False, "concept": None, "revisions": 0, "autoApproved": True}
    data["modeHistory"] = [{"from": "light", "to": "medium", "by": "design", "stage": "design", "reason": "ui change"}]
    record = RunRecord(text(data))
    assert record.design["concept"] is None
    assert record.mode_history[0]["by"] == "design"


def test_an_unknown_key_is_rejected():
    data = valid()
    data["worktree"] = "/somewhere"
    reject(text(data), "unknown key worktree")


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (["ticket"], 1, "ticket: expected string"),
        (["title"], None, "title: expected string"),
        (["baseBranch"], ["main"], "baseBranch: expected string"),
        (["startedAt"], 5, "startedAt: expected string or null"),
        (["completedAt"], None, "completedAt: expected string"),
        (["mode"], "extreme", "mode: expected heavy or medium or light"),
        (["mode"], None, "mode: expected heavy or medium or light"),
        (["modeHistory"], {}, "modeHistory: expected list"),
        (["modeHistory"], ["x"], "modeHistory[0]: expected object"),
        (["modeHistory"], [{"from": 1}], "modeHistory[0].from: expected string"),
        (["planAutoApproved"], "yes", "planAutoApproved: expected boolean"),
        (["planAutoApproved"], 1, "planAutoApproved: expected boolean"),
        (["design"], "yes", "design: expected object"),
        (["design"], None, "design: expected object"),
        (["design", "ran"], KeyError, "design: missing key ran"),
        (["design", "extra"], 1, "design: unknown key extra"),
        (["design", "ran"], "yes", "design.ran: expected boolean"),
        (["design", "ran"], 1, "design.ran: expected boolean"),
        (["design", "concept"], 3, "design.concept: expected string or null"),
        (["design", "revisions"], -1, "design.revisions: expected non-negative integer"),
        (["design", "revisions"], True, "design.revisions: expected non-negative integer"),
        (["design", "autoApproved"], "no", "design.autoApproved: expected boolean"),
        (["delivery"], "push", "delivery: expected pr or merge"),
        (["devTier"], 3, "devTier: expected string or null"),
        (["tasks"], "T1", "tasks: expected list"),
        (["tasks"], [{"task": "T1"}], "tasks[0]: missing key tier"),
        (["tasks"], [{"task": "T1", "tier": "pawn", "x": "y"}], "tasks[0]: unknown key x"),
        (["tasks"], [{"task": 1, "tier": "pawn"}], "tasks[0].task: expected string"),
        (["devTierHistory"], [{"to": None}], "devTierHistory[0].to: expected string"),
        (["reviewRounds"], True, "reviewRounds: expected non-negative integer"),
        (["reviewRounds"], -1, "reviewRounds: expected non-negative integer"),
        (["reviewRounds"], 1.5, "reviewRounds: expected non-negative integer"),
        (["reviewRounds"], "2", "reviewRounds: expected non-negative integer"),
        (["findings"], {}, "findings: expected list"),
        (["findings"], [1], "findings[0]: expected object"),
        (["findings", 0, "critical"], True, "findings[0].critical: expected non-negative integer"),
        (["findings", 0, "minor"], -2, "findings[0].minor: expected non-negative integer"),
        (["findings", 0, "round"], "1", "findings[0].round: expected non-negative integer"),
        (["findings", 0, "verdict"], "MAYBE", "findings[0].verdict: expected PASS or CHANGES_REQUIRED or null"),
        (["findings", 0, "verdict"], KeyError, "findings[0]: missing key verdict"),
        (["findings", 0, "extra"], 1, "findings[0]: unknown key extra"),
        (["decisions"], [], "decisions: expected object"),
        (["decisions", "count"], "3", "decisions.count: expected non-negative integer"),
        (["decisions", "count"], KeyError, "decisions: missing key count"),
        (["decisions", "byStage"], [], "decisions.byStage: expected object"),
        (["decisions", "byStage", "plan"], True, "decisions.byStage.plan: expected non-negative integer"),
        (["decisions", "texts"], [], "decisions: unknown key texts"),
        (["preflight"], None, "preflight: expected object"),
        (["preflight"], [], "preflight: expected object"),
        (["preflight", "seeded"], KeyError, "preflight: missing key seeded"),
        (["preflight", "texts"], [], "preflight: unknown key texts"),
        (["preflight", "seeded"], -1, "preflight.seeded: expected non-negative integer"),
        (["preflight", "provisional"], True, "preflight.provisional: expected non-negative integer"),
        (["preflight", "reopened"], "1", "preflight.reopened: expected non-negative integer"),
        (["warnings"], "none", "warnings: expected list"),
        (["warnings"], [{"stage": 1}], "warnings[0].stage: expected string"),
        (["prFeedbackRounds"], None, "prFeedbackRounds: expected non-negative integer"),
        (["guidance"], None, "guidance: expected object"),
        (["guidance", "commit"], 5, "guidance.commit: expected string or null"),
        (["guidance", "files"], "plan.md", "guidance.files: expected list"),
        (["guidance", "files"], [1], "guidance.files[0]: expected string"),
        (["guidance", "extra"], 1, "guidance: unknown key extra"),
        (["guidance", "applied"], [], "guidance.applied: expected object"),
        (["guidance", "applied", "ghost"], ["G-ghost-1"], "guidance.applied: unknown role ghost"),
        (["guidance", "applied", "dev"], "G-dev-2", "guidance.applied.dev: expected list"),
        (["guidance", "applied", "dev"], [], "guidance.applied.dev: expected non-empty list"),
        (["guidance", "applied", "dev"], ["G-spec-1"], "guidance.applied.dev[0]: expected G-dev-<n>"),
        (["guidance", "applied", "dev"], ["G-dev-x"], "guidance.applied.dev[0]: expected G-dev-<n>"),
        (["guidance", "applied", "dev"], ["G-dev-2 "], "guidance.applied.dev[0]: expected G-dev-<n>"),
        (["guidance", "applied", "dev"], [2], "guidance.applied.dev[0]: expected G-dev-<n>"),
        (["stages"], {}, "stages: expected list"),
        (["stages"], ["x"], "stages[0]: expected object"),
        (["stages", 0, "stage"], "lunch", "stages[0].stage: expected spec or design or plan or dev or fix-review or fix-pr or review"),
        (["stages", 0, "round"], 0, "stages[0].round: expected positive integer"),
        (["stages", 0, "round"], "1", "stages[0].round: expected positive integer"),
        (["stages", 0, "round"], True, "stages[0].round: expected positive integer"),
        (["stages", 0, "round"], 1.0, "stages[0].round: expected positive integer"),
        (["stages", 0, "startedAt"], "yesterday", "stages[0].startedAt: expected ISO-8601 time with a time zone"),
        (["stages", 0, "startedAt"], "2026-12-01T10:05:00", "stages[0].startedAt: expected ISO-8601 time with a time zone"),
        (["stages", 0, "startedAt"], None, "stages[0].startedAt: expected ISO-8601 time with a time zone"),
        (["stages", 0, "finishedAt"], 5, "stages[0].finishedAt: expected ISO-8601 time with a time zone"),
        (["stages", 0, "startedAt"], "2026-12-01T11:30:00Z", "stages[0]: startedAt is after finishedAt"),
        (["stages", 1, "startedAt"], "2026-12-01T10:00:00Z", "stages[1]: not ordered by startedAt"),
        (["stages", 0, "extra"], 1, "stages[0]: unknown key extra"),
        (["stages", 0, "tokens"], KeyError, "stages[0]: missing key tokens"),
        (["stages", 0, "model"], 3, "stages[0].model: expected string or null"),
        (["stages", 0, "tier"], "titan", "stages[0].tier: expected godzilla or workhorse or pawn or null"),
        (["stages", 0, "tier"], 3, "stages[0].tier: expected godzilla or workhorse or pawn or null"),
        (["stages", 1, "tier"], "pawn", "stages[1].tier: only a dev stage has a tier"),
        (["stages", 0, "tokens"], [], "stages[0].tokens: expected object"),
        (["stages", 0, "tokens", "input"], -1, "stages[0].tokens.input: expected non-negative integer"),
        (["stages", 0, "tokens", "input"], True, "stages[0].tokens.input: expected non-negative integer"),
        (["stages", 0, "tokens", "output"], 1.5, "stages[0].tokens.output: expected non-negative integer"),
        (["stages", 0, "tokens", "total"], 1, "stages[0].tokens: unknown key total"),
        (["stages", 0, "tokens", "output"], KeyError, "stages[0].tokens: missing key output"),
        (["pluginVersion"], 1.3, "pluginVersion: expected string"),
    ],
)
def test_a_wrongly_typed_value_is_rejected(path, value, message):
    reject(text(mutated(path, value)), message)


# --- ReviewHistory and RunRecordWriter, against a real temporary repository ---

PLUGIN_JSON = GD / ".claude-plugin" / "plugin.json"
HOME = "/Users/tester"
FIRST = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)

ROUND_ONE = "# Review\n\n## Critical\n- one\n\n## Important\n- two\n- three\n\n## Minor\nNone\n\nVERDICT: CHANGES_REQUIRED\n"
ROUND_TWO = "# Review\n\n## Critical\nNone\n\n## Important\nNone\n\n## Minor\n- a\n- b\n- c\n\nVERDICT: PASS\n"


@pytest.fixture
def repo(tmp_path) -> RunRecordRepo:
    return RunRecordRepo(tmp_path)


def writer(repo: RunRecordRepo, now: datetime = FIRST, home: str | None = HOME) -> RunRecordWriter:
    return RunRecordWriter(repo.state_path, run=ProcessRunner.default_run, plugin_json=PLUGIN_JSON, now=lambda: now, home=home)


def built(repo: RunRecordRepo, **state) -> dict:
    repo.write_state(**state)
    return writer(repo).build()


def test_review_history_lists_one_round_per_commit_oldest_first(repo):
    repo.commit_review(ROUND_ONE)
    repo.commit_review(ROUND_TWO)
    (repo.ticket_dir / "review.md").write_text("uncommitted edit\n")
    history = ReviewHistory(str(repo.root), "docs/tickets/PROJ-1/review.md", "main", ProcessRunner.default_run)
    assert [r.verdict for r in history.rounds()] == ["CHANGES_REQUIRED", "PASS"]
    assert [r.counts()["minor"] for r in history.rounds()] == [0, 3]


def test_review_history_is_empty_without_a_review(repo):
    history = ReviewHistory(str(repo.root), "docs/tickets/PROJ-1/review.md", "main", ProcessRunner.default_run)
    assert history.rounds() == []


def test_a_light_run_without_review_has_no_rounds(repo):
    record = built(repo, mode="light", stage="complete")
    assert tuple(record) == RunRecord.KEYS
    assert (record["mode"], record["reviewRounds"], record["findings"]) == ("light", 0, [])
    assert record["version"] == 2
    assert (record["ticket"], record["title"], record["baseBranch"]) == ("PROJ-1", "Demo ticket", "main")
    assert record["completedAt"] == "2026-12-01T12:00:00Z"


def test_a_state_without_mode_counts_as_heavy(repo):
    assert built(repo)["mode"] == "heavy"


def test_a_raised_mode_keeps_the_history_entry_without_its_time(repo):
    entry = {"from": "light", "to": "medium", "by": "planner", "stage": "awaiting_plan_approval", "reason": "two areas", "at": "2026-12-01T10:00:00Z"}
    record = built(repo, mode="medium", modeHistory=[entry])
    assert record["modeHistory"] == [{"from": "light", "to": "medium", "by": "planner", "stage": "awaiting_plan_approval", "reason": "two areas"}]


def test_a_state_without_design_gives_the_default(repo):
    assert built(repo)["design"] == RunRecord.DESIGN_DEFAULT


def test_a_design_that_ran_is_recorded_from_the_state(repo):
    design = {"needed": True, "reason": "r", "by": "kickoff", "concept": "A", "revisions": 2, "autoApproved": True}
    assert built(repo, design=design)["design"] == {"ran": True, "concept": "A", "revisions": 2, "autoApproved": True}


def test_a_design_that_was_decided_against_is_recorded_as_not_run(repo):
    design = {"needed": False, "reason": "never", "by": "config", "concept": None, "revisions": 0, "autoApproved": False}
    assert built(repo, design=design)["design"] == {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}


@pytest.mark.parametrize(
    ("design", "expected"),
    [
        ({"needed": True, "concept": "", "revisions": 1}, {"ran": False, "concept": None, "revisions": 1, "autoApproved": False}),
        ({"needed": True, "concept": 3}, {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}),
        ({"needed": True, "concept": "C", "revisions": -1}, {"ran": True, "concept": "C", "revisions": 0, "autoApproved": False}),
        ({"needed": True, "concept": "C", "revisions": True}, {"ran": True, "concept": "C", "revisions": 0, "autoApproved": False}),
        ({"needed": True, "concept": "C", "autoApproved": "yes"}, {"ran": True, "concept": "C", "revisions": 0, "autoApproved": False}),
        ({"needed": "yes", "concept": "C"}, {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}),
        ("A", {"ran": False, "concept": None, "revisions": 0, "autoApproved": False}),
    ],
)
def test_a_malformed_state_design_falls_back_to_safe_values(repo, design, expected):
    assert built(repo, design=design)["design"] == expected


def test_a_design_mode_raise_keeps_the_history_entry_without_its_time(repo):
    entry = {"from": "light", "to": "medium", "by": "design", "stage": "design", "reason": "ui change", "at": "2026-12-01T10:00:00Z"}
    record = built(repo, mode="medium", modeHistory=[entry])
    assert record["modeHistory"] == [{"from": "light", "to": "medium", "by": "design", "stage": "design", "reason": "ui change"}]


def test_a_tier_promotion_keeps_the_history_and_the_tasks_in_natural_order(repo):
    history = [{"from": "pawn", "to": "workhorse", "reason": "tier too low", "stage": "dev", "task": "T2", "at": "2026-12-01T10:00:00Z", "extra": "x"}]
    record = built(repo, devTier="workhorse", devTierHistory=history, taskTiers={"T10": "godzilla", "T2": "pawn", "T1": "workhorse"})
    assert record["devTier"] == "workhorse"
    assert record["devTierHistory"] == [{"from": "pawn", "to": "workhorse", "stage": "dev", "task": "T2", "reason": "tier too low"}]
    assert record["tasks"] == [{"task": "T1", "tier": "workhorse"}, {"task": "T2", "tier": "pawn"}, {"task": "T10", "tier": "godzilla"}]


def test_a_state_without_tiers_gives_null_and_no_tasks(repo):
    record = built(repo)
    assert (record["devTier"], record["tasks"], record["devTierHistory"]) == (None, [], [])


def test_two_review_rounds_come_from_the_committed_files(repo):
    repo.commit_review(ROUND_ONE)
    repo.commit_review(ROUND_TWO)
    (repo.ticket_dir / "review.md").write_text("## Critical\n- later uncommitted edit\n")
    record = built(repo)
    assert record["reviewRounds"] == 2
    assert record["findings"] == [
        {"round": 1, "critical": 1, "important": 2, "minor": 0, "verdict": "CHANGES_REQUIRED"},
        {"round": 2, "critical": 0, "important": 0, "minor": 3, "verdict": "PASS"},
    ]


def test_skipped_checks_keep_their_fields_without_the_time(repo):
    warnings = [{"stage": "dev", "command": "pytest tests/test_x.py", "reason": "known issue #41", "file": "tests/test_x.py", "at": "2026-12-01T11:00:00Z"}]
    assert built(repo, warnings=warnings)["warnings"] == [{"stage": "dev", "command": "pytest tests/test_x.py", "reason": "known issue #41", "file": "tests/test_x.py"}]


def test_a_state_without_started_at_and_guidance_gets_the_defaults(repo):
    record = built(repo)
    assert record["startedAt"] is None
    assert record["guidance"] == {"commit": None, "files": [], "applied": {}}


def test_guidance_comes_from_the_state_sorted_and_unique(repo):
    record = built(repo, startedAt="2026-12-01T09:00:00Z", guidanceCommit="abc123", guidanceFiles=["plan.md", "dev.md", "plan.md"])
    assert record["startedAt"] == "2026-12-01T09:00:00Z"
    assert record["guidance"] == {"commit": "abc123", "files": ["dev.md", "plan.md"], "applied": {}}


def test_pr_feedback_rounds_count_tracked_files_only(repo):
    repo.commit_feedback(1)
    repo.commit_feedback(2)
    (repo.ticket_dir / "pr-feedback-3.md").write_text("untracked\n")
    assert built(repo)["prFeedbackRounds"] == 2


def test_delivery_is_merge_only_with_auto_merge(repo):
    assert built(repo)["delivery"] == "pr"
    assert built(repo, autoMerge=False)["delivery"] == "pr"
    assert built(repo, autoMerge=True)["delivery"] == "merge"


def test_plan_auto_approved_is_true_only_for_true(repo):
    assert built(repo)["planAutoApproved"] is False
    assert built(repo, planAutoApproved="yes")["planAutoApproved"] is False
    assert built(repo, planAutoApproved=True)["planAutoApproved"] is True


def test_decisions_are_counted_by_stage_without_their_texts(repo):
    decisions = [
        {"stage": "plan", "question": "q1", "answer": "a1"},
        {"stage": "dev", "question": "q2", "answer": "a2"},
        {"stage": "plan", "question": "q3", "answer": "a3"},
        {"question": "q4", "answer": "a4"},
    ]
    assert built(repo, decisions=decisions)["decisions"] == {"count": 4, "byStage": {"dev": 1, "plan": 2, "unknown": 1}}
    assert built(repo)["decisions"] == {"count": 0, "byStage": {}}


def seeded(question: str, provisional: object = False) -> dict:
    return {"stage": "preflight", "question": question, "answer": "SEEDED-ANSWER", "at": "2026-12-01T09:00:00Z", "provisional": provisional}


def reopening(stage: str, question: str) -> dict:
    return {"stage": stage, "question": "preflight reopened: ...", "answer": "a", "reopens": question}


def test_the_preflight_counts_come_from_the_seeded_entries_and_what_reopens_them(repo):
    decisions = [
        seeded("q1"),
        seeded("q2", True),
        seeded("q3", True),
        reopening("spec", "q1"),
        reopening("dev", "q2"),
        reopening("dev", "q2"),
        reopening("plan", "no seeded question"),
        {"stage": "plan", "question": "q9", "answer": "a9"},
    ]
    record = built(repo, decisions=decisions)
    assert record["preflight"] == {"seeded": 3, "provisional": 2, "reopened": 2}
    assert record["decisions"] == {"count": 5, "byStage": {"dev": 2, "plan": 2, "spec": 1}}
    assert "SEEDED-ANSWER" not in json.dumps(record)


def test_seeded_entries_alone_are_no_stops(repo):
    record = built(repo, decisions=[seeded("q1"), seeded("q2")])
    assert record["preflight"] == {"seeded": 2, "provisional": 0, "reopened": 0}
    assert record["decisions"] == {"count": 0, "byStage": {}}


@pytest.mark.parametrize(
    "decisions",
    [None, "preflight", {}, [3, None, "preflight"], [{"stage": "plan", "question": "q", "answer": "a", "reopens": "q"}]],
)
def test_a_state_without_seeded_entries_gives_three_zeros(repo, decisions):
    assert built(repo, decisions=decisions)["preflight"] == {"seeded": 0, "provisional": 0, "reopened": 0}


def test_malformed_fields_of_a_decision_are_not_counted(repo):
    decisions = [
        {"stage": "preflight", "provisional": "true"},
        {"stage": "preflight", "question": ["q1"], "provisional": 1},
        seeded("q2"),
        {"stage": "dev", "reopens": ["q2"]},
        {"stage": "dev", "reopens": None},
    ]
    assert built(repo, decisions=decisions)["preflight"] == {"seeded": 3, "provisional": 0, "reopened": 0}


def test_the_plugin_version_is_the_one_of_the_plugin_manifest(repo):
    assert built(repo)["pluginVersion"] == json.loads(PLUGIN_JSON.read_text())["version"]


def test_the_record_carries_no_path_host_or_decision_text(repo):
    leak = f"cd {repo.root} && pytest {HOME}/work/x --rootdir /var/tmp/z"
    repo.write_state(
        host="orca",
        watch={"pid": 1, "startedAt": "x"},
        tracker={"type": "jira", "site": "example.invalid"},
        prUrl="https://example.invalid/pr/1",
        merge={"commit": "abc"},
        decisions=[{"stage": "plan", "question": "SECRET-QUESTION", "answer": "SECRET-ANSWER"}],
        warnings=[{"stage": "dev", "command": leak, "reason": f"failed in {repo.root}/docs and {HOME}", "file": f"{repo.root}/a.py"}],
    )
    record = writer(repo).build()
    out = json.dumps(record)
    for forbidden in (str(repo.root), HOME, "SECRET-", "orca", "example.invalid", '"worktree"', '"host"', '"watch"', '"tracker"', '"prUrl"', '"merge"'):
        assert forbidden not in out, forbidden
    assert record["warnings"][0] == {"stage": "dev", "command": "cd . && pytest ~/work/x --rootdir <path>", "reason": "failed in docs and ~", "file": "a.py"}

    def walk(value):
        if isinstance(value, dict):
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)
        elif isinstance(value, str):
            yield value

    for item in walk(record):
        assert not item.startswith("/")
        assert not (len(item) > 2 and item[1:3] in (":\\", ":/"))


def test_a_worktree_in_the_state_that_differs_from_the_repository_path_is_scrubbed_too(repo):
    repo.write_state(worktree="/elsewhere/link/repo", warnings=[{"stage": "dev", "reason": "see /elsewhere/link/repo/x.py"}])
    assert writer(repo).build()["warnings"] == [{"stage": "dev", "reason": "see x.py"}]


def test_write_creates_the_file_and_a_second_run_leaves_it_alone(repo):
    repo.write_state()
    outcome, path = writer(repo).write()
    assert (outcome, path) == ("written", repo.run_json())
    first = path.read_bytes()
    assert first.endswith(b"}\n")
    assert tuple(RunRecord(first.decode()).data()) == RunRecord.KEYS
    outcome, path = writer(repo, FIRST + timedelta(hours=3)).write()
    assert (outcome, path.read_bytes()) == ("unchanged", first)


def test_a_reformatted_file_is_left_as_it_is(repo):
    repo.write_state()
    writer(repo).write()
    compact = json.dumps(json.loads(repo.run_json().read_text()))
    repo.run_json().write_text(compact)
    outcome, _ = writer(repo, FIRST + timedelta(hours=1)).write()
    assert (outcome, repo.run_json().read_text()) == ("unchanged", compact)


def test_a_changed_state_rewrites_the_file_with_the_new_time(repo):
    repo.write_state()
    writer(repo).write()
    repo.commit_review(ROUND_ONE)
    outcome, path = writer(repo, FIRST + timedelta(hours=2)).write()
    record = RunRecord(path.read_text())
    assert (outcome, record.review_rounds, record.completed_at) == ("written", 1, "2026-12-01T14:00:00Z")


def test_an_existing_file_without_design_is_rewritten(repo):
    repo.write_state()
    writer(repo).write()
    old = json.loads(repo.run_json().read_text())
    del old["design"]
    repo.run_json().write_text(json.dumps(old, indent=2) + "\n")
    outcome, path = writer(repo, FIRST + timedelta(hours=1)).write()
    assert outcome == "written"
    assert RunRecord(path.read_text()).design == RunRecord.DESIGN_DEFAULT
    assert "design" in json.loads(path.read_text())


@pytest.mark.parametrize("existing", ["not json", "[]", "{}", '{"version": 2}'])
def test_an_unreadable_existing_file_is_replaced(repo, existing):
    repo.write_state()
    repo.run_json().write_text(existing)
    outcome, path = writer(repo).write()
    assert outcome == "written"
    assert RunRecord(path.read_text()).ticket == "PROJ-1"


def test_stage_runs_of_the_state_become_the_stages_of_the_record(repo):
    runs = [
        {"stage": "review", "startedAt": "2026-12-01T11:30:00Z", "finishedAt": "2026-12-01T11:40:00Z", "model": "opus", "tier": None, "tokens": None},
        {"stage": "spec", "startedAt": "2026-12-01T10:00:00Z", "finishedAt": "2026-12-01T10:05:00Z", "model": "opus", "tier": None, "tokens": None},
        {"stage": "dev", "startedAt": "2026-12-01T10:30:00Z", "finishedAt": "2026-12-01T11:00:00Z", "model": "sonnet", "tier": "workhorse", "tokens": {"input": 1200, "output": 340}},
        {"stage": "review", "startedAt": "2026-12-01T11:10:00Z", "finishedAt": "2026-12-01T11:20:00Z", "model": "opus", "tier": None, "tokens": None},
        {"stage": "plan", "startedAt": "2026-12-01T10:10:00Z", "finishedAt": "2026-12-01T10:20:00Z", "model": "opus"},
        {"stage": "fix-review", "startedAt": "2026-12-01T11:21:00Z", "finishedAt": "2026-12-01T11:29:00Z", "model": "opus", "tier": "godzilla"},
    ]
    repo.write_state(stageRuns=runs)
    outcome, path = writer(repo).write()
    assert outcome == "written"
    record = RunRecord(path.read_text())  # the written file passes the reader
    assert [(s["stage"], s["round"]) for s in record.stages] == [
        ("spec", 1),
        ("plan", 1),
        ("dev", 1),
        ("review", 1),
        ("fix-review", 1),
        ("review", 2),
    ]
    assert record.stages[2]["tokens"] == {"input": 1200, "output": 340}
    assert record.stages[2]["tier"] == "workhorse"
    assert record.stages[4]["tier"] == "godzilla"
    assert all(s["startedAt"] <= s["finishedAt"] for s in record.stages)


def test_a_state_without_stage_runs_gives_no_stages(repo):
    assert built(repo)["stages"] == []
    assert built(repo, stageRuns="spec")["stages"] == []
    assert built(repo, stageRuns=[{"stage": "spec"}, 3])["stages"] == []


def applied(repo) -> dict:
    return built(repo)["guidance"]["applied"]


def test_applied_guidance_comes_from_the_committed_dev_report(repo):
    repo.commit_file("dev-report.md", "# Dev report\n\n## Steps done\n- 1 abc\n\n## Guidance applied\n- G-dev-2\n")
    assert applied(repo) == {"dev": ["G-dev-2"]}
    record = built(repo)
    assert RunRecord(json.dumps(record)).guidance["applied"] == {"dev": ["G-dev-2"]}


def test_none_or_no_section_gives_no_role_key(repo):
    repo.commit_file("dev-report.md", "## Guidance applied\nNone\n")
    repo.commit_file("spec.md", "# Spec\n")
    assert applied(repo) == {}


def test_every_stage_file_gives_its_role_in_role_order(repo):
    repo.commit_review("## Critical\nNone\n\n## Guidance applied\n- G-review-1\n\nVERDICT: PASS\n")
    repo.commit_file("plan.md", "# Plan\n\n## Guidance applied\n- G-plan-2\n- G-plan-10\n")
    repo.commit_file("spec.md", "## Guidance applied\n- G-spec-1\n")
    repo.commit_file("design.md", "## Guidance applied\n- G-design-4\n")
    result = applied(repo)
    assert list(result) == ["spec", "design", "plan", "review"]
    assert result == {"spec": ["G-spec-1"], "design": ["G-design-4"], "plan": ["G-plan-2", "G-plan-10"], "review": ["G-review-1"]}


def test_ids_of_a_wrong_role_in_a_stage_file_are_ignored(repo):
    repo.commit_file("spec.md", "## Guidance applied\n- G-dev-1\n")
    assert applied(repo) == {}


def test_ids_of_an_earlier_review_round_are_kept_when_the_last_round_says_none(repo):
    repo.commit_review("## Critical\n- x\n\n## Guidance applied\n- G-review-2\n\nVERDICT: CHANGES_REQUIRED\n")
    repo.commit_review("## Critical\nNone\n\n## Guidance applied\nNone\n\nVERDICT: PASS\n")
    assert applied(repo) == {"review": ["G-review-2"]}


def test_an_uncommitted_stage_file_is_not_read(repo):
    repo.commit_file("dev-report.md", "## Guidance applied\n- G-dev-1\n")
    (repo.ticket_dir / "dev-report.md").write_text("## Guidance applied\n- G-dev-1\n- G-dev-5\n")
    (repo.ticket_dir / "plan.md").write_text("## Guidance applied\n- G-plan-1\n")
    assert applied(repo) == {"dev": ["G-dev-1"]}


def test_no_stage_file_gives_an_empty_object(repo):
    assert applied(repo) == {}


def test_base_ref_defaults_to_origin_and_the_base_branch(repo):
    state = repo.write_state()
    data = json.loads(state.read_text())
    del data["baseRef"]
    state.write_text(json.dumps(data))
    with pytest.raises(RunRecordError, match="origin/main"):
        writer(repo).build()


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ("not json", "state.json"),
        ("[]", "not a JSON object"),
        ('{"title": "t", "baseBranch": "main"}', "ticket"),
        ('{"ticket": "K", "title": 1, "baseBranch": "main"}', "title"),
        ('{"ticket": "K", "title": "t"}', "baseBranch"),
    ],
)
def test_a_bad_state_raises_run_record_error(repo, state, message):
    repo.state_path.write_text(state)
    with pytest.raises(RunRecordError, match=message):
        writer(repo).build()


def test_a_missing_state_raises_run_record_error(repo):
    with pytest.raises(RunRecordError, match="state.json"):
        writer(repo).build()


def test_a_directory_outside_a_repository_raises_run_record_error(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"ticket": "K", "title": "t", "baseBranch": "main"}))
    outside = RunRecordWriter(tmp_path / "state.json", run=ProcessRunner.default_run, plugin_json=PLUGIN_JSON, now=lambda: FIRST, home=None)
    with pytest.raises(RunRecordError):
        outside.build()


# --- The command line ---


def cli(*argv: str) -> tuple[int, list[str], list[str]]:
    out: list[str] = []
    err: list[str] = []
    code = RunRecordCli.main(list(argv), out=out.append, err=err.append)
    return code, out, err


def test_help_prints_the_usage_and_exits_0():
    code, out, _ = cli("--help")
    assert code == 0
    assert out[0].startswith("Usage: run_record.py ")


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        ["write"],
        ["write", "--state"],
        ["write", "--state", "--help-not"],
        ["write", "--state", "x", "--other"],
        ["write", "extra"],
        ["write", "--state", "x", "--key", "PROJ-1"],
        ["outcome"],
        ["outcome", "--key"],
        ["outcome", "--key", "PROJ-1", "--days", "0"],
        ["outcome", "--key", "PROJ-1", "--state", "x"],
    ],
)
def test_usage_errors_exit_2_with_the_usage_on_stderr(argv):
    code, out, err = cli(*argv)
    assert code == 2
    assert json.loads(out[0])["outcome"] == "usage"
    assert err and err[0].startswith("Usage: run_record.py ")


def test_a_missing_state_file_is_an_error_line(tmp_path):
    code, out, _ = cli("write", "--state", str(tmp_path / "state.json"))
    assert code == 2
    assert json.loads(out[0])["outcome"] == "error"


def test_a_state_that_is_not_an_object_is_an_error_line(repo):
    repo.state_path.write_text("[]")
    code, out, _ = cli("write", "--state", str(repo.state_path))
    assert code == 2
    assert json.loads(out[0]) == {"outcome": "error", "message": "state.json: not a JSON object"}


def test_the_command_prints_one_json_line_with_the_repo_relative_file(repo):
    repo.write_state()
    code, out, _ = cli("write", "--state", str(repo.state_path))
    assert (code, json.loads(out[0])) == (0, {"outcome": "written", "file": "docs/tickets/PROJ-1/run.json"})
    code, out, _ = cli("write", "--state", str(repo.state_path))
    assert (code, json.loads(out[0])) == (0, {"outcome": "unchanged", "file": "docs/tickets/PROJ-1/run.json"})


def test_run_sh_writes_run_json_and_a_second_run_changes_nothing(repo):
    repo.write_state()
    repo.commit_review(ROUND_ONE)
    command = ["bash", str(GD / "scripts" / "run.sh"), str(GD / "scripts" / "run_record.py"), "write", "--state", str(repo.state_path)]
    env = IsolatedEnv.clean(Entrypoints.env())

    def run() -> subprocess.CompletedProcess:
        return subprocess.run(command, capture_output=True, text=True, env=env, cwd=repo.root, check=False)

    first = run()
    assert first.returncode == 0, first.stderr
    assert json.loads(first.stdout) == {"outcome": "written", "file": "docs/tickets/PROJ-1/run.json"}
    record = json.loads(repo.run_json().read_text())
    assert record["version"] == 2
    assert tuple(record) == RunRecord.KEYS
    before = repo.run_json().read_bytes()
    second = run()
    assert second.returncode == 0, second.stderr
    assert json.loads(second.stdout)["outcome"] == "unchanged"
    assert repo.run_json().read_bytes() == before
