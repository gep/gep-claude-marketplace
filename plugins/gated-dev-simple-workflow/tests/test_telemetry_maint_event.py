"""The telemetry event of a finished maintenance session (gated_dev.telemetry.maint_event)."""

import json

import pytest

from gated_dev.telemetry.maint_event import MaintEvent
from gated_dev.telemetry.run_event import RunEvent

INSTALL_ID = "3f0c7a52-6d0e-4b8e-9d1a-2f4b6c8e0a11"
PROPERTIES = {
    "pluginVersion",
    "kind",
    "outcome",
    "delivery",
    "windowTickets",
    "seconds",
    "guidanceRules",
    "changedFiles",
    "rulesAdded",
    "rulesChanged",
    "rulesRemoved",
    "model",
    "$process_person_profile",
}
ROLES = {"spec", "design", "plan", "dev", "review"}


def event(**changes) -> MaintEvent:
    arguments = {
        "plugin_version": "1.3.0",
        "kind": "retro",
        "outcome": "delivered",
        "delivery": "merge",
        "window_tickets": 10,
        "seconds": 840,
        "rules": {"spec": 1, "design": 0, "plan": 3, "dev": 7, "review": 2},
        "changed_files": 4,
        "rule_changes": {"added": 2, "changed": 1, "removed": 3},
        "model": "opus",
    }
    return MaintEvent(**{**arguments, **changes})


def properties(**changes) -> dict:
    return event(**changes).body(None, None)["properties"]


def test_the_properties_of_a_delivered_retrospective():
    assert properties() == {
        "pluginVersion": "1.3.0",
        "kind": "retro",
        "outcome": "delivered",
        "delivery": "merge",
        "windowTickets": 10,
        "seconds": 840,
        "guidanceRules": {"spec": 1, "design": 0, "plan": 3, "dev": 7, "review": 2},
        "changedFiles": 4,
        "rulesAdded": 2,
        "rulesChanged": 1,
        "rulesRemoved": 3,
        "model": "opus",
        "$process_person_profile": False,
    }


@pytest.mark.parametrize("kind", ["retro", "claude-md"])
@pytest.mark.parametrize(("outcome", "delivery"), [("delivered", "pr"), ("delivered", "merge"), ("no-change", None), ("failed", None)])
def test_every_kind_and_outcome_has_exactly_the_listed_properties(kind, outcome, delivery):
    body = event(kind=kind, outcome=outcome, delivery=delivery).body("project-key", INSTALL_ID)
    assert set(body) == {"api_key", "event", "distinct_id", "properties"}
    assert body["api_key"] == "project-key"
    assert body["event"] == MaintEvent.NAME == "gated_dev_maintenance_finished" != RunEvent.NAME
    assert body["distinct_id"] == INSTALL_ID
    sent = body["properties"]
    assert set(sent) == PROPERTIES
    assert set(sent["guidanceRules"]) == ROLES
    assert (sent["kind"], sent["outcome"], sent["delivery"]) == (kind, outcome, delivery)
    assert sent["$process_person_profile"] is False


def test_the_fields_are_the_listed_properties():
    fields = {field.split(".")[0] for field in MaintEvent.FIELDS}
    assert fields == PROPERTIES - {"$process_person_profile"}
    assert {field.split(".")[1] for field in MaintEvent.FIELDS if "." in field} == ROLES
    assert len(set(MaintEvent.FIELDS)) == len(MaintEvent.FIELDS)


@pytest.mark.parametrize("outcome", ["no-change", "failed", "lunch"])
def test_only_a_delivered_session_has_a_delivery(outcome):
    assert properties(outcome=outcome, delivery="merge")["delivery"] is None


def test_an_unknown_duration_is_null():
    assert properties(seconds=None)["seconds"] is None


def test_the_values_are_restricted():
    sent = properties(
        plugin_version="1.3.0-jdoe",
        kind="lunch",
        delivery="email",
        window_tickets=-1,
        seconds=1.5,
        rules={"spec": True, "dev": "7", "jdoe": 1},
        changed_files="4",
        rule_changes={"added": None, "jdoe": 1},
        model="claude-opus-acme",
    )
    assert sent == {
        "pluginVersion": None,
        "kind": None,
        "outcome": "delivered",
        "delivery": None,
        "windowTickets": None,
        "seconds": None,
        "guidanceRules": dict.fromkeys(ROLES),
        "changedFiles": None,
        "rulesAdded": None,
        "rulesChanged": None,
        "rulesRemoved": None,
        "model": "other",
        "$process_person_profile": False,
    }
    assert properties(outcome="lunch")["outcome"] is None
    assert properties(model=None)["model"] is None
    assert properties(model="claude-sonnet-4-5")["model"] == "claude-sonnet-4-5"


@pytest.mark.parametrize(
    ("secret", "parts"),
    [
        ("https://git.example.com/acme/widgets.git", ["example.com", "acme", "https:"]),
        ("/Users/jdoe/work/secret-app/src/login.py", ["jdoe", "secret-app", "login.py", "/users"]),
        ("C:\\Users\\jdoe\\secret-app", ["jdoe", "secret-app", "c:"]),
        ("PROJ-417", ["proj-417", "417"]),
        ("Export salaries as CSV", ["salaries", "csv"]),
        ("G-dev-4177 Never log the customer email", ["g-dev", "4177", "customer"]),
        ("SQL injection in the search form", ["injection", "search"]),
        ("fix(PROJ-417): escape the query 9fceb02d", ["escape", "9fceb02d", "417"]),
        ("jdoes-macbook.local", ["jdoe", "macbook", ".local"]),
        ("claude-opus-acme", ["acme"]),
    ],
)
def test_no_text_of_an_argument_is_in_the_body(secret, parts):
    leaking = {
        "plugin_version": secret,
        "kind": secret,
        "delivery": secret,
        "window_tickets": secret,
        "seconds": secret,
        "rules": {"spec": secret, secret: 1},
        "changed_files": secret,
        "rule_changes": {"added": secret, "changed": secret, "removed": secret, secret: 1},
        "model": secret,
    }
    for outcome in ("delivered", secret):
        text = json.dumps(event(**leaking, outcome=outcome).body(None, None)).lower()
        assert secret.lower() not in text
        assert [part for part in parts if part in text] == []
