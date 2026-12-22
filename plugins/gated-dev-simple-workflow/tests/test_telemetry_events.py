"""The allow-list of the telemetry events (gated_dev.telemetry): the event base, the value rules and the finished-run event."""

import json
from datetime import UTC, datetime
from typing import ClassVar

import pytest

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.run_record.run_record import RunRecord
from gated_dev.telemetry.run_event import RunEvent
from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_event import TelemetryEvent
from gated_dev.telemetry.telemetry_values import TelemetryValues
from gd_testkit import GD

RULES = {"spec": 1, "design": 0, "plan": 3, "dev": 7, "review": 2}
INSTALL_ID = "3f0c7a52-6d0e-4b8e-9d1a-2f4b6c8e0a11"

# Text that identifies a person, a machine or a project, and the parts of it that must not appear in any case or escaping.
SECRETS = {
    "repository": ("acme-widgets", ["acme", "widgets"]),
    "url": ("https://git.example.com/acme/widgets.git", ["example.com", "acme", "https:"]),
    "posix-path": ("/Users/jdoe/work/secret-app/src/login.py", ["jdoe", "secret-app", "login.py", "/users"]),
    "windows-path": ("C:\\Users\\jdoe\\secret-app", ["jdoe", "secret-app", "c:"]),
    "ticket-key": ("PROJ-417", ["proj-417", "417"]),
    "title": ("Export salaries as CSV", ["salaries", "csv"]),
    "rule-text": ("Never log the customer email (manual)", ["customer", "email"]),
    "rule-id": ("G-dev-4177", ["g-dev", "4177"]),
    "finding": ("SQL injection in the search form", ["injection", "search"]),
    "commit": ("fix(PROJ-417): escape the query 9fceb02d0ae598e95dc970b74767f19372d61af8", ["escape", "9fceb02d"]),
    "user": ("jdoe", ["jdoe"]),
    "host": ("jdoes-macbook.local", ["jdoe", "macbook", ".local"]),
    "model-like": ("claude-opus-acme", ["acme"]),
    "enum-like": ("heavy jdoe", ["jdoe"]),
}


class RogueEvent(TelemetryEvent):
    """An event whose properties are given by the test, with a few allowed fields."""

    NAME = "rogue"
    FIELDS: ClassVar[tuple[str, ...]] = ("mode", "raises.from", "raises.to", "stages.tokens.input")

    def __init__(self, properties: dict) -> None:
        self._properties = properties

    def properties(self) -> dict:
        return self._properties


def full() -> dict:
    """A version 2 record with every field set."""
    return {
        "version": 2,
        "ticket": "PROJ-1",
        "title": "Demo ticket",
        "baseBranch": "main",
        "startedAt": "2026-12-01T10:00:00Z",
        "completedAt": "2026-12-01T12:30:00Z",
        "mode": "heavy",
        "modeHistory": [
            {"from": "light", "to": "medium", "by": "riskPaths", "stage": "awaiting_plan_approval", "reason": "risk path"},
            {"from": "medium", "to": "heavy", "by": "planner", "stage": "spec", "reason": "schema"},
        ],
        "planAutoApproved": True,
        "design": {"ran": True, "concept": "B", "revisions": 1, "autoApproved": False},
        "delivery": "pr",
        "devTier": "workhorse",
        "tasks": [{"task": "T1", "tier": "pawn"}, {"task": "T2", "tier": "workhorse"}, {"task": "T3", "tier": "workhorse"}],
        "devTierHistory": [{"from": "pawn", "to": "workhorse", "stage": "dev", "task": "T1", "reason": "failed twice"}],
        "reviewRounds": 2,
        "findings": [
            {"round": 1, "critical": 1, "important": 2, "minor": 0, "verdict": "CHANGES_REQUIRED"},
            {"round": 2, "critical": 0, "important": 0, "minor": 3, "verdict": None},
        ],
        "decisions": {"count": 7, "byStage": {"mode": 1, "plan": 2, "unknown": 1, "verify": 3}},
        "warnings": [{"stage": "verify", "command": "pytest tests/test_x.py", "reason": "known issue", "file": "tests/test_x.py"}],
        "prFeedbackRounds": 1,
        "stages": [
            {
                "stage": "dev",
                "round": 1,
                "startedAt": "2026-12-01T10:05:00Z",
                "finishedAt": "2026-12-01T11:00:01Z",
                "model": "sonnet",
                "tier": "workhorse",
                "tokens": {"input": 1200, "output": 340},
            },
            {
                "stage": "review",
                "round": 1,
                "startedAt": "2026-12-01T11:05:00Z",
                "finishedAt": "2026-12-01T11:05:00Z",
                "model": None,
                "tier": None,
                "tokens": None,
            },
        ],
        "guidance": {"commit": "abc1234", "files": ["dev.md", "plan.md"], "applied": {"dev": ["G-dev-2", "G-dev-5"], "plan": ["G-plan-1"]}},
        "pluginVersion": "1.3.0",
    }


def event(data: dict, rules: dict | None = None) -> RunEvent:
    return RunEvent(RunRecord(json.dumps(data)), RULES if rules is None else rules)


def properties(**changes) -> dict:
    return event({**full(), **changes}).body(None, None)["properties"]


def strings(value: object) -> set[str]:
    """Every key and every string value below `value`."""
    if isinstance(value, dict):
        return set(value).union(*(strings(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(strings(item) for item in value))
    return {value} if isinstance(value, str) else set()


# --- the finished-run event ---------------------------------------------------


def test_the_properties_of_a_full_record():
    assert properties() == {
        "pluginVersion": "1.3.0",
        "mode": "heavy",
        "raises": [
            {"from": "light", "to": "medium", "by": "riskPaths", "stage": "awaiting_plan_approval"},
            {"from": "medium", "to": "heavy", "by": "planner", "stage": "spec"},
        ],
        "devTier": "workhorse",
        "taskTiers": {"godzilla": 0, "workhorse": 2, "pawn": 1},
        "promotions": [{"from": "pawn", "to": "workhorse", "stage": "dev"}],
        "stages": [
            {"stage": "dev", "round": 1, "seconds": 3301, "model": "sonnet", "tier": "workhorse", "tokens": {"input": 1200, "output": 340}},
            {"stage": "review", "round": 1, "seconds": 0, "model": None, "tier": None, "tokens": None},
        ],
        "reviewRounds": 2,
        "findings": [
            {"round": 1, "critical": 1, "important": 2, "minor": 0, "verdict": "CHANGES_REQUIRED"},
            {"round": 2, "critical": 0, "important": 0, "minor": 3, "verdict": None},
        ],
        "stops": {"plan": 2, "mode": 1, "other": 4},
        "prFeedbackRounds": 1,
        "delivery": "pr",
        "guidanceRules": {"spec": 1, "design": 0, "plan": 3, "dev": 7, "review": 2},
        "appliedRules": {"spec": 0, "design": 0, "plan": 1, "dev": 2, "review": 0},
        "$process_person_profile": False,
    }


def test_a_record_with_nulls_and_empty_lists_gives_a_body():
    empty = properties(
        devTier=None,
        tasks=[],
        modeHistory=[{}],
        devTierHistory=[],
        findings=[],
        decisions={"count": 0, "byStage": {}},
        stages=[],
        guidance={"commit": None, "files": [], "applied": {}},
    )
    assert empty["devTier"] is None
    assert empty["raises"] == [{"from": None, "to": None, "by": None, "stage": None}]
    assert empty["promotions"] == empty["stages"] == empty["findings"] == []
    assert empty["stops"] == {}
    assert empty["taskTiers"] == {"godzilla": 0, "workhorse": 0, "pawn": 0}
    assert empty["appliedRules"] == dict.fromkeys(GuidanceRoles.ROLES, 0)


def test_a_version_1_record_is_not_sent():
    data = full()
    data["version"] = 1
    del data["stages"]
    del data["guidance"]["applied"]
    with pytest.raises(TelemetryError, match="version 1"):
        event(data)


def test_the_body_is_posthog_compatible():
    body = event(full()).body("project-key", INSTALL_ID)
    assert set(body) == {"api_key", "event", "distinct_id", "properties"}
    assert body["api_key"] == "project-key"
    assert body["event"] == RunEvent.NAME == "gated_dev_run_finished"
    assert body["distinct_id"] == INSTALL_ID
    assert body["properties"]["$process_person_profile"] is False
    anonymous = event(full()).body(None, None)
    assert anonymous["api_key"] is None
    assert anonymous["distinct_id"] is None
    assert INSTALL_ID not in json.dumps(body["properties"])


def test_unknown_words_become_null_and_unknown_stops_are_summed():
    result = properties(
        modeHistory=[{"from": "tiny", "to": "HEAVY", "by": "jdoe", "stage": "lunch", "reason": "x"}],
        devTier="titan",
        tasks=[{"task": "T1", "tier": "titan"}, {"task": "T2", "tier": "pawn"}],
        devTierHistory=[{"from": "titan", "to": "pawn ", "stage": "lunch"}],
        decisions={"count": 10, "byStage": {"unknown": 1, "lunch": 2, "other": 3, "dev": 4}},
        pluginVersion="1.3.0-jdoe",
    )
    assert result["raises"] == [{"from": None, "to": None, "by": None, "stage": None}]
    assert result["devTier"] is None
    assert result["taskTiers"] == {"godzilla": 0, "workhorse": 0, "pawn": 1}
    assert result["promotions"] == [{"from": None, "to": None, "stage": None}]
    assert result["stops"] == {"dev": 4, "other": 6}
    assert result["pluginVersion"] is None


def test_every_known_stage_is_counted_by_its_name():
    by_stage = dict.fromkeys(RunEvent.KNOWN_STAGES, 1)
    assert properties(decisions={"count": len(by_stage), "byStage": by_stage})["stops"] == by_stage
    assert len(set(RunEvent.STOP_STAGES)) == len(RunEvent.STOP_STAGES)
    assert set(RunRecord.STAGES) < set(RunEvent.KNOWN_STAGES)


def test_the_run_stages_are_those_of_the_pipeline_spec():
    text = (GD / "skills" / "ticket" / "references" / "pipeline-spec.md").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith('  "stage": "'))
    assert tuple(line.split('"')[3].split(" | ")) == RunEvent.RUN_STAGES


def test_the_rule_counts_are_only_counts_of_known_roles():
    body = event(full(), {"spec": 2, "design": -1, "plan": "G-plan-1", "dev": True, "jdoe": 4}).body(None, None)
    assert body["properties"]["guidanceRules"] == {"spec": 2, "design": None, "plan": None, "dev": None, "review": None}


def test_every_sent_path_is_a_field_and_every_field_can_be_sent():
    by_stage = dict.fromkeys(RunEvent.STOP_STAGES, 1)
    sent = event({**full(), "decisions": {"count": len(by_stage), "byStage": by_stage}}).properties()

    def paths(value, prefix=""):
        if isinstance(value, dict):
            return set().union(*(paths(item, f"{prefix}.{key}" if prefix else key) for key, item in value.items()))
        if isinstance(value, list):
            return set().union(*(paths(item, prefix) for item in value))
        return {prefix}

    assert paths(sent) - {"stages.tokens"} == set(RunEvent.FIELDS)
    assert len(set(RunEvent.FIELDS)) == len(RunEvent.FIELDS)


# --- the value rules ----------------------------------------------------------


@pytest.mark.parametrize("model", ["opus", "sonnet", "haiku", "claude-opus-4-5", "claude-fable-5-20260101", None])
def test_a_public_model_name_is_sent_as_it_is(model):
    assert TelemetryValues().model(model) == model


@pytest.mark.parametrize(
    "model",
    [
        "claude-opus-acme",
        "gpt",
        "Opus",
        "claude-opus-4-5\n",
        "claude-opus-4-5[1m]",
        "claude-opus",
        "claude-opus-٤",
        "my claude-opus-4-5",
        "opus\n",
        "",
        "fable",
        7,
        ["opus"],
    ],
)
def test_any_other_model_name_is_other(model):
    assert TelemetryValues().model(model) == "other"


def test_a_model_of_a_stage_run_is_restricted():
    data = full()
    data["stages"][0]["model"] = "claude-opus-acme"
    assert event(data).properties()["stages"][0]["model"] == "other"


@pytest.mark.parametrize("value", [0, 1, 10**9])
def test_a_count_passes(value):
    assert TelemetryValues().count(value) == value


@pytest.mark.parametrize("value", [-1, 1.0, "1", True, None, [], {}])
def test_a_non_count_becomes_null(value):
    assert TelemetryValues().count(value) is None


@pytest.mark.parametrize("value", ["HEAVY", "heavy ", "heavy\n", "", "eav", None, 1, ["heavy"]])
def test_only_an_exact_word_is_a_choice(value):
    assert TelemetryValues().choice(value, RunRecord.MODES) is None
    assert TelemetryValues().choice("heavy", RunRecord.MODES) == "heavy"


@pytest.mark.parametrize("value", ["1.3", "1.3.0-jdoe", "v1.3.0", "1.3.0\n", "١.3.0", "1.3.0.4", None, 1.3])
def test_only_a_plain_version_is_a_version(value):
    assert TelemetryValues().version(value) is None
    assert TelemetryValues().version("10.0.12") == "10.0.12"


def test_seconds_are_whole_and_never_negative():
    values = TelemetryValues()
    assert values.seconds("2026-12-01T10:00:00Z", "2026-12-01T11:00:01+00:00") == 3601
    assert values.seconds("2026-12-01T10:00:00Z", "2026-12-01T12:00:00+02:00") == 0
    assert values.seconds("2026-12-01T10:00:00Z", datetime(2026, 12, 1, 10, 0, 1, 900000, tzinfo=UTC)) == 1
    assert values.seconds("2026-12-01T10:00:00Z", "2026-12-01T09:59:59Z") is None
    assert values.seconds(None, "2026-12-01T10:00:00Z") is None
    assert values.seconds("2026-12-01T10:00:00Z", None) is None
    assert values.seconds("yesterday", "2026-12-01T10:00:00Z") is None
    assert values.seconds("2026-12-01T10:00:00", "2026-12-01T10:00:01Z") is None


# --- nothing outside the list -------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        {"title": "Export salaries"},
        {"mode": "heavy", "raises": [{"from": "light", "reason": "salaries"}]},
        {"mode": {"salaries": 1}},
        {"raises": "salaries"},
        {"raises": ["salaries"]},
        {"stages": [{"tokens": {"input": 1, "salaries": 2}}]},
        {"raises.from": "salaries"},
        {"salaries": None},
        {"salaries": []},
        {"salaries": {}},
        {"raises": [{"salaries": []}]},
        {1: "salaries"},
    ],
)
def test_a_property_outside_the_list_is_refused(extra):
    with pytest.raises(TelemetryError) as raised:
        RogueEvent(extra).body(None, None)
    assert "salaries" not in str(raised.value)
    assert "\n" not in str(raised.value)


def test_the_run_event_cannot_gain_a_property_unnoticed(monkeypatch):
    original = RunEvent.properties
    monkeypatch.setattr(RunEvent, "properties", lambda self: {**original(self), "ticket": self.record.ticket})
    with pytest.raises(TelemetryError):
        event(full()).body(None, None)


@pytest.mark.parametrize("allowed", [{"mode": None}, {"raises": []}, {"raises": None}, {"stages": [{"tokens": None}, {"tokens": {}}]}])
def test_an_empty_value_stands_for_the_fields_below_it(allowed):
    assert RogueEvent(allowed).body(None, None)["properties"] == {**allowed, "$process_person_profile": False}


# --- leaks --------------------------------------------------------------------


def leaking(secret: str) -> dict:
    """A record that `RunRecord` accepts, with `secret` in every string it does not restrict."""
    data = full()
    data.update(ticket=secret, title=secret, baseBranch=secret, startedAt=secret, completedAt=secret, devTier=secret, pluginVersion=secret)
    fields = ("from", "to", "by", "stage", "reason", "task", secret)
    data["modeHistory"] = [dict.fromkeys(fields, secret)]
    data["devTierHistory"] = [dict.fromkeys(fields, secret)]
    data["tasks"] = [{"task": secret, "tier": secret}]
    data["warnings"] = [dict.fromkeys(("stage", "command", "reason", "file", secret), secret)]
    data["decisions"] = {"count": 3, "byStage": {secret: 3}}
    data["design"]["concept"] = secret
    data["stages"][0]["model"] = secret
    data["guidance"].update(commit=secret, files=[secret], applied={"dev": ["G-dev-4177"]})
    return data


@pytest.mark.parametrize("name", SECRETS)
def test_no_text_of_the_record_is_in_the_body(name):
    secret, parts = SECRETS[name]
    body = event(leaking(secret), {**RULES, secret: 3}).body(None, None)
    text = json.dumps(body).lower()
    assert secret.lower() not in text
    assert [part for part in [*parts, "g-dev", "4177"] if part in text] == []
    assert body["properties"]["stops"] == {"other": 3}
    assert body["properties"]["appliedRules"]["dev"] == 1


def test_every_string_of_the_body_is_a_known_word():
    known = {
        *("api_key", "event", "distinct_id", "properties", "$process_person_profile", RunEvent.NAME, "other", "sonnet"),
        *(segment for field in RunEvent.FIELDS for segment in field.split(".")),
        *RunRecord.MODES,
        *RunRecord.TIERS,
        *RunRecord.VERDICTS,
        *RunRecord.DELIVERIES,
        *RunEvent.RAISED_BY,
        *RunEvent.STOP_STAGES,
    }
    for data in [leaking(secret) for secret, _ in SECRETS.values()] + [{**full(), "pluginVersion": "none"}]:
        assert strings(event(data).body(None, None)) <= known
