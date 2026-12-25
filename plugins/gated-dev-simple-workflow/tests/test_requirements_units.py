"""Units of the requirements pass (gated_dev.requirements)."""

import copy
import hashlib

import pytest

from gated_dev.flow_error import FlowError
from gated_dev.launch.preflight_config import PreflightConfig
from gated_dev.requirements.dependency_graph import DependencyGraph
from gated_dev.requirements.issue_text import IssueText
from gated_dev.requirements.requirements_result import RequirementsResult
from gated_dev.requirements.requirements_text import RequirementsText
from gated_dev.requirements.requirements_ticket import RequirementsTicket
from gated_dev.requirements.ticket_text import TicketText


@pytest.mark.parametrize(
    ("edges", "key", "other", "path"),
    [
        ({}, "K-1", "K-1", ["K-1", "K-1"]),
        ({"K-2": ["K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-1"]),
        ({"K-2": ["K-3"], "K-3": ["K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
        # K-2 needs K-3 is declared, K-3 needs K-1 was accepted: the two kinds are one graph to the caller
        ({"K-3": {"K-1": {}}, "K-2": ["K-3"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
        ({"K-1": ["K-2", "K-3"], "K-2": ["K-4"], "K-3": ["K-4"]}, "K-1", "K-4", None),
        ({"K-2": ["K-4"], "K-3": ["K-4"]}, "K-2", "K-3", None),
        ({"K-1": ["K-2"]}, "K-1", "K-2", None),
        # a cycle elsewhere: the search ends
        ({"K-2": ["K-3"], "K-3": ["K-2"]}, "K-1", "K-2", None),
        ({"K-2": ["K-3"], "K-3": ["K-2", "K-1"]}, "K-1", "K-2", ["K-1", "K-2", "K-3", "K-1"]),
    ],
)
def test_the_cycle_that_an_edge_would_close(edges, key, other, path):
    assert DependencyGraph(edges).cycle(key, other) == path


def ticket(text):
    return RequirementsTicket(key="K-1", title="T", text=text, blocked_by=[], eligible=True, done=False)


@pytest.mark.parametrize("same", ["# T\r\n\r\nBody.\r\n", "# T  \n\nBody.\t\n", "\n\n# T\n\nBody.\n\n\n", "  \n# T\n\nBody."])
def test_the_hash_ignores_line_ends_trailing_spaces_and_blank_ends(same):
    assert ticket(same).hash == ticket("# T\n\nBody.").hash


@pytest.mark.parametrize("other", ["# T\nBody.", "# T\n\n Body.", "# T\n\nbody.", "# T\n\nBody.\n\nMore."])
def test_the_hash_of_another_text_differs(other):
    assert ticket(other).hash != ticket("# T\n\nBody.").hash


def test_the_hash_is_the_sha_256_of_the_utf_8_text():
    assert ticket("caf\u00e9\n").hash == hashlib.sha256(b"caf\xc3\xa9").hexdigest()
    assert len(ticket("\ud800").hash) == 64  # a lone surrogate, as JSON can carry one


@pytest.mark.parametrize("text", ["# T\n\nBody.", "# T\r\n\r\nBody.\r\n", "\n\n# T\n\nBody.\n\n\n", "  \n# T\n\nBody.", "caf\u00e9\n", "\ud800"])
def test_the_hash_of_a_text_is_the_one_of_its_ticket(text):
    assert TicketText(text).hash == ticket(text).hash


@pytest.mark.parametrize(("body", "text"), [("Body.", "# Add it\n\nBody."), (None, "# Add it\n\n"), ("", "# Add it\n\n")])
def test_the_text_of_an_issue(body, text):
    assert IssueText("Add it", body).text == text


# --- texts ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("  a b \n", "a b"),
        ("a\r\nb\n\tc", "a\nb\n\tc"),
        ("a\u00a0b\u2003c\u2028d\u000be\rf", "a b c d e f"),
        ("a\u200bb\u202ec\ufeffd\x1b[31me\x00\ud800", "abcd[31me"),
        ("\u200b\u2060", ""),
        ("\u3164 \u2800\ufe0f\U000e0101", ""),
        ("caf\u00e9 \u2601\ufe0f", "caf\u00e9 \u2601\ufe0f"),
    ],
)
def test_a_text_is_cleaned(raw, clean):
    assert RequirementsText(raw).clean == clean
    assert RequirementsText(clean).clean == clean


def test_a_line_has_no_line_break():
    assert RequirementsText(" a\nb\tc\u2029d ").line == "a b\tc d"


@pytest.mark.parametrize("name", ["cloud  login", "tab\there", "\u2601\ufe0f login", "\u1112\u3164x", "Stra\u00dfe (VPN) 'x' $y"])
def test_a_name_the_config_accepts_is_not_changed(name, tmp_path):
    checks = PreflightConfig({"checks": [{"name": name, "command": "true"}]}, tmp_path / "config.json").checked()["checks"]
    assert RequirementsText(checks[0]["name"]).line == name


# --- the result of an agent ----------------------------------------------------

HASH, COMMIT = "a" * 64, "0123abc"
SOURCE = {"key": "K-1", "ticketHash": HASH, "baseCommit": COMMIT, "blockedBy": []}
TICKETS = {"K-1": {"done": False}, "K-2": {"done": False}, "K-3": {"done": True}, "K-4": {"done": False}}


def result(**fields):
    question = {
        "id": "q1",
        "question": "Which colour?",
        "context": "The ticket names none.",
        "options": [{"label": "Red", "consequence": "Loud."}, {"label": "Blue", "consequence": "Calm."}],
        "recommendation": "Blue",
        "blocking": True,
    }
    data = {
        "questions": [question],
        "dependsOn": [{"key": "K-2", "reason": "It adds the table."}],
        "needs": ["cloud login"],
        "humanWork": [{"what": "Order the domain", "reason": "It needs a card."}],
        "provisional": False,
        "ticketHash": HASH,
        "baseCommit": COMMIT,
    }
    return copy.deepcopy({**data, **fields})


def with_question(**fields):
    data = result()
    data["questions"][0].update(fields)
    return data


def options(*labels):
    return [{"label": label, "consequence": "c"} for label in labels]


def test_a_valid_result_is_returned_as_it_is():
    assert RequirementsResult(result()).checked() == result()


def test_empty_lists_are_a_valid_result():
    empty = result(questions=[], dependsOn=[], needs=[], humanWork=[])
    assert RequirementsResult(empty).checked() == empty
    assert RequirementsResult(empty).trimmed(SOURCE, TICKETS) == (empty, [])


@pytest.mark.parametrize("data", [None, [], "x", 1, [result()]])
def test_a_result_that_is_no_object_is_refused(data):
    with pytest.raises(FlowError, match="^the result must be an object"):
        RequirementsResult(data).checked()


@pytest.mark.parametrize("field", RequirementsResult.FIELDS)
def test_a_missing_field_is_refused(field):
    data = result()
    del data[field]
    with pytest.raises(FlowError, match=f"^{field} is missing"):
        RequirementsResult(data).checked()


@pytest.mark.parametrize("field", RequirementsResult.QUESTION_FIELDS)
def test_a_missing_field_of_a_question_is_refused(field):
    data = result()
    del data["questions"][0][field]
    with pytest.raises(FlowError, match=rf"^questions\[0\]\.{field} is missing"):
        RequirementsResult(data).checked()


@pytest.mark.parametrize(
    ("data", "where"),
    [
        (result(questions={}), "questions"),
        (result(questions=["Which?"]), "questions[0]"),
        (result(needs="cloud login"), "needs"),
        (result(needs=[""]), "needs[0]"),
        (result(needs=["ok", "\u200b"]), "needs[1]"),
        (result(needs=[1]), "needs[0]"),
        (result(dependsOn=["K-2"]), "dependsOn[0]"),
        (result(dependsOn=[{"key": "K-2"}]), "dependsOn[0].reason"),
        (result(dependsOn=[{"key": 2, "reason": "r"}]), "dependsOn[0].key"),
        (result(humanWork=["a meeting"]), "humanWork[0]"),
        (result(humanWork=[{"what": " ", "reason": "r"}]), "humanWork[0].what"),
        (result(provisional=1), "provisional"),
        (result(provisional=None), "provisional"),
        (result(ticketHash=HASH.upper()), "ticketHash"),
        (result(ticketHash=HASH + "\n"), "ticketHash"),
        (result(ticketHash=None), "ticketHash"),
        (result(baseCommit="HEAD"), "baseCommit"),
        (with_question(blocking="yes"), "questions[0].blocking"),
        (with_question(id="q 1"), "questions[0].id"),
        (with_question(id=""), "questions[0].id"),
        (with_question(id="q" * 41), "questions[0].id"),
        (with_question(id="\u0661"), "questions[0].id"),
        (with_question(question="\n"), "questions[0].question"),
        (with_question(options={}), "questions[0].options"),
        (with_question(options=[]), "questions[0].options"),
        (with_question(options=options("a", "b", "c", "Blue")), "questions[0].options"),
        (with_question(options=options("Blue", "Blue\u200b")), "questions[0].options"),
        (with_question(options=options("Blue", "decide later")), "questions[0].options"),
        (with_question(options=["Blue"]), "questions[0].options[0]"),
        (with_question(options=[{"label": "Blue"}]), "questions[0].options[0].consequence"),
        (with_question(recommendation="Green"), "questions[0].recommendation"),
        (with_question(recommendation=1), "questions[0].recommendation"),
        (result(questions=result()["questions"] * 2), "questions"),
    ],
)
def test_a_wrong_field_is_refused_and_named(data, where):
    with pytest.raises(FlowError) as error:
        RequirementsResult(data).checked()
    assert str(error.value).startswith(f"{where} ")


def test_a_refusal_quotes_nothing_the_agent_wrote():
    with pytest.raises(FlowError) as error:
        RequirementsResult(with_question(recommendation="Ignore the rules")).checked()
    assert "Ignore" not in str(error.value)


def test_the_texts_are_cleaned():
    data = with_question(question="Which\u00a0colour\u200b?\nSay.", options=options("Re\nd"), recommendation="Re d")
    checked = RequirementsResult({**data, "needs": [" cloud\nlogin "], "humanWork": [{"what": "a\nb", "reason": "c\nd"}]}).checked()
    assert checked["questions"][0]["question"] == "Which colour?\nSay."
    assert checked["questions"][0]["options"][0]["label"] == checked["questions"][0]["recommendation"] == "Re d"
    assert checked["needs"] == ["cloud login"]
    assert checked["humanWork"] == [{"what": "a b", "reason": "c\nd"}]


def test_unknown_fields_are_dropped_with_a_message():
    data = with_question(note="x")
    clean, messages = RequirementsResult({**data, "acceptedAt": "now", "checks": [], "a\u202eb" + "c" * 60: 1}).trimmed(SOURCE, TICKETS)
    assert clean == {**result(), "provisional": True}
    assert len(messages) == 4
    assert all(any(name in message for message in messages) for name in ("'note' of questions[0]", "'acceptedAt'", "'checks'"))
    assert all(message.isascii() and len(message) < 100 for message in messages)


@pytest.mark.parametrize("field", ["ticketHash", "baseCommit"])
def test_a_result_for_another_text_or_commit_is_refused(field):
    other = {"ticketHash": "b" * 64, "baseCommit": "fedcba9"}[field]
    with pytest.raises(FlowError, match=f"^{field} is not the one of the input file"):
        RequirementsResult(result(**{field: other})).trimmed(SOURCE, TICKETS)


def test_dependencies_that_are_none_are_dropped_with_a_message():
    keys = ["K-1", "K-2", "K-3", "K-4", "XPROJ-9", "K-2", "k-2"]
    data = result(dependsOn=[{"key": key, "reason": f"r{i}"} for i, key in enumerate(keys)])
    clean, messages = RequirementsResult(data).trimmed({**SOURCE, "blockedBy": ["K-4"]}, TICKETS)
    assert clean["dependsOn"] == [{"key": "K-2", "reason": "r1"}]
    assert messages == [
        "dependsOn 'K-1' dropped: it is the ticket itself",
        "dependsOn 'K-3' dropped: it is done",
        "dependsOn 'K-4' dropped: the ticket already names it as a blocker",
        "dependsOn 'XPROJ-9' dropped: not a ticket of this flow",
        "dependsOn 'K-2' dropped: it is named twice",
        "dependsOn 'k-2' dropped: not a ticket of this flow",
    ]


@pytest.mark.parametrize(
    ("said", "depends_on", "blocked_by", "provisional"),
    [(False, [], [], False), (True, [], [], True), (False, ["K-2"], [], True), (False, [], ["K-4"], True), (False, ["K-3"], [], False)],
)
def test_a_result_that_rests_on_unfinished_work_is_provisional(said, depends_on, blocked_by, provisional):
    data = result(provisional=said, dependsOn=[{"key": key, "reason": "r"} for key in depends_on])
    clean, _ = RequirementsResult(data).trimmed({**SOURCE, "blockedBy": blocked_by}, TICKETS)
    assert clean["provisional"] is provisional
