"""The run record (gated_dev.run_record): the RunRecord reader, writer and CLI."""

import json

import pytest

from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.run_record_error import RunRecordError


def valid() -> dict:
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
    assert record.version == 1
    assert record.ticket == "PROJ-1"
    assert record.title == "Demo ticket"
    assert record.base_branch == "main"
    assert record.started_at == "2026-12-01T10:00:00Z"
    assert record.completed_at == "2026-12-01T12:30:00Z"
    assert record.mode == "heavy"
    assert record.mode_history == data["modeHistory"]
    assert record.plan_auto_approved is True
    assert record.delivery == "pr"
    assert record.dev_tier == "workhorse"
    assert record.tasks == data["tasks"]
    assert record.dev_tier_history == data["devTierHistory"]
    assert record.review_rounds == 2
    assert record.findings == data["findings"]
    assert record.decisions == data["decisions"]
    assert record.warnings == data["warnings"]
    assert record.pr_feedback_rounds == 1
    assert record.guidance == data["guidance"]
    assert record.plugin_version == "1.3.0"


def test_data_round_trips_in_key_order():
    shuffled = dict(reversed(list(valid().items())))
    record = RunRecord(text(shuffled))
    assert record.data() == valid()
    assert tuple(record.data()) == RunRecord.KEYS
    assert RunRecord.VERSION == 1


def test_a_record_with_nulls_and_empty_lists_is_valid():
    data = valid()
    data.update(startedAt=None, devTier=None, tasks=[], modeHistory=[], devTierHistory=[], reviewRounds=0, findings=[], warnings=[])
    data["decisions"] = {"count": 0, "byStage": {}}
    data["guidance"] = {"commit": None, "files": []}
    data["findings"] = [{"round": 1, "critical": 0, "important": 0, "minor": 0, "verdict": None}]
    record = RunRecord(text(data))
    assert record.started_at is None
    assert record.dev_tier is None
    assert record.guidance == {"commit": None, "files": []}
    assert record.findings[0]["verdict"] is None


def test_the_properties_and_data_return_copies():
    record = RunRecord(text(valid()))
    record.findings.append({})
    record.guidance["files"].append("x.md")
    record.data()["decisions"]["count"] = 99
    assert len(record.findings) == 2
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


@pytest.mark.parametrize("version", [2, 0, "1", True, 1.0, None, [1]])
def test_an_unknown_version_is_rejected(version):
    data = valid()
    data["version"] = version
    reject(text(data), "unknown version")
    reject(text(data), "this plugin reads version 1")


@pytest.mark.parametrize("key", [k for k in RunRecord.KEYS if k != "version"])
def test_a_missing_key_is_rejected(key):
    reject(text(mutated([key], KeyError)), f"missing key {key}")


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
        (["warnings"], "none", "warnings: expected list"),
        (["warnings"], [{"stage": 1}], "warnings[0].stage: expected string"),
        (["prFeedbackRounds"], None, "prFeedbackRounds: expected non-negative integer"),
        (["guidance"], None, "guidance: expected object"),
        (["guidance", "commit"], 5, "guidance.commit: expected string or null"),
        (["guidance", "files"], "plan.md", "guidance.files: expected list"),
        (["guidance", "files"], [1], "guidance.files[0]: expected string"),
        (["guidance", "extra"], 1, "guidance: unknown key extra"),
        (["pluginVersion"], 1.3, "pluginVersion: expected string"),
    ],
)
def test_a_wrongly_typed_value_is_rejected(path, value, message):
    reject(text(mutated(path, value)), message)
