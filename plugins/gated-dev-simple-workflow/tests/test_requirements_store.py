"""Files, answers and inputs of the requirements pass (gated_dev.requirements)."""

import json
import re

import pytest

from gated_dev.flow_error import FlowError
from gated_dev.requirements.jira_tickets_file import JiraTicketsFile
from gated_dev.requirements.requirements_answers import RequirementsAnswers
from gated_dev.requirements.requirements_item import RequirementsItem
from gated_dev.requirements.requirements_store import RequirementsStore

HASH = "a" * 64
RESULT = {
    "questions": [
        {
            "id": "q1",
            "question": "Which colour?",
            "context": "None is named.",
            "options": [{"label": "Red", "consequence": "Loud."}, {"label": "Blue", "consequence": "Calm."}],
            "recommendation": "Blue",
            "blocking": True,
        }
    ],
    "dependsOn": [{"key": "K-2", "reason": "The table."}],
    "needs": ["cloud login"],
    "humanWork": [{"what": "Order the domain", "reason": "A card."}],
    "provisional": False,
    "ticketHash": HASH,
    "baseCommit": "0123abc",
}
EMPTY = {**RESULT, "questions": [], "dependsOn": [], "needs": [], "humanWork": []}
STAMPS = {"acceptedAt": "2026-12-25T10:00:00Z", "checks": ["cloud login"]}


@pytest.fixture
def store(tmp_path):
    return RequirementsStore(tmp_path / "flow")


# --- the store -----------------------------------------------------------------


def test_the_paths(store, tmp_path):
    base = tmp_path / "flow" / "preflight"
    assert store.result_path("A.answers") == base / "A.answers.json"
    assert store.input_path("K-1") == base / "input" / "K-1.json"
    assert store.answers_path("K-1") == base / "answers" / "K-1.json"
    assert store.scope_path("label-ui-1234") == base / "scope" / "label-ui-1234.json"


@pytest.mark.parametrize("key", ["", "../K-1", "a/b", ".hidden", "a..b", "K 1"])
def test_a_key_that_is_no_file_name_is_refused(store, key):
    for path in (store.result_path, store.input_path, store.answers_path, store.scope_path):
        with pytest.raises(FlowError):
            path(key)


def test_an_accepted_result_is_current_for_its_text_only(store):
    store.write(store.input_path("K-1"), {"key": "K-1"})
    store.accept("K-1", RESULT, at=STAMPS["acceptedAt"], checks=STAMPS["checks"])
    assert not store.input_path("K-1").exists()
    assert store.current("K-1", HASH) == {**RESULT, **STAMPS}
    assert store.current("K-1", "b" * 64) is None
    assert store.current("K-2", HASH) is None


def test_a_result_nobody_collected_is_not_current_whatever_its_stamps(store):
    store.write(store.input_path("K-1"), {"key": "K-1"})
    store.write(store.result_path("K-1"), {**RESULT, **STAMPS})
    assert store.current("K-1", HASH) is None


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        "\ufeff{}",
        "[" * 200_000,
        json.dumps(RESULT),
        json.dumps({**RESULT, "acceptedAt": "now"}),
        json.dumps({**RESULT, **STAMPS, "acceptedAt": 5}),
        json.dumps({**RESULT, **STAMPS, "checks": "cloud login"}),
        json.dumps({**RESULT, **STAMPS, "checks": [1]}),
        json.dumps({**RESULT, **STAMPS, "needs": "cloud login"}),
    ],
)
def test_an_unreadable_or_invalid_file_is_no_result(store, text):
    path = store.result_path("K-1")
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    assert store.current("K-1", HASH) is None


def test_a_collected_result_is_read_whatever_text_it_is_of(store):
    assert store.collected("K-1") is None
    store.write(store.input_path("K-1"), {"key": "K-1"})
    store.accept("K-1", {**RESULT, "ticketHash": "b" * 64}, at=STAMPS["acceptedAt"], checks=STAMPS["checks"])
    assert store.collected("K-1") == {**RESULT, **STAMPS, "ticketHash": "b" * 64}


@pytest.mark.parametrize("text", [json.dumps({**RESULT, **STAMPS}), "{"])
def test_while_the_input_file_is_there_nothing_is_collected(store, text):
    store.write(store.input_path("K-1"), {"key": "K-1"})
    path = store.result_path("K-1")
    path.write_text(text, encoding="utf-8")
    assert store.collected("K-1") is None


@pytest.mark.parametrize(
    "text",
    [
        "[]",
        json.dumps(RESULT),
        json.dumps({**RESULT, "acceptedAt": "now"}),
        json.dumps({**RESULT, **STAMPS, "acceptedAt": 5}),
        json.dumps({**RESULT, **STAMPS, "checks": "cloud login"}),
        json.dumps({**RESULT, **STAMPS, "checks": [1]}),
    ],
)
def test_a_file_that_is_no_stamped_object_is_not_collected(store, text):
    path = store.result_path("K-1")
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    assert store.collected("K-1") is None


@pytest.mark.parametrize("text", ["", "{", "\ufeff{}", "[" * 200_000, json.dumps({**RESULT, **STAMPS, "needs": "cloud login"})])
def test_a_corrupt_file_is_an_error_to_collect(store, text):
    path = store.result_path("K-1")
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(FlowError):
        store.collected("K-1")


def test_reading(store):
    path = store.result_path("K-1")
    assert store.read(path) is None
    path.mkdir(parents=True)
    assert store.read_or_none(path) is None
    with pytest.raises(FlowError):
        store.read(path)
    with pytest.raises(FlowError):
        store.remove(path)
    path.rmdir()
    path.write_text("[" * 200_000)
    with pytest.raises(FlowError, match="nested too deeply"):
        store.read(path)
    store.remove(path)
    store.remove(path)
    assert not path.exists()


def test_a_directory_in_the_place_of_a_file_is_deleted(store):
    path = store.result_path("K-1")
    path.mkdir(parents=True)
    (path / "x.json").write_text("{}")
    store.remove_all([path])
    assert not path.exists()


def test_a_failed_removal_stops_none_of_the_others(store):
    first, last = store.result_path("K-1"), store.result_path("K-3")
    for path in (first, last):
        store.write(path, {})
    with pytest.raises(FlowError, match="cannot delete"):
        store.remove_all([first / "below", first, last])
    assert not first.exists() and not last.exists()


def test_clear_deletes_every_file(store):
    for path in (store.result_path("K-1"), store.input_path("K-1"), store.answers_path("K-1"), store.scope_path("all")):
        store.write(path, {})
    store.clear()
    store.clear()
    assert not store.directory.exists()


def test_the_entry_of_a_path(store, tmp_path):
    assert store.entry(store.result_path("K-1") / "a" / "b") == store.result_path("K-1")
    assert store.entry(store.input_path("K-1") / "a") == store.input_path("K-1")
    assert store.entry(store.answers_path("K-1")) == store.answers_path("K-1")
    assert store.entry(store.directory / "answers") == store.directory / "answers"
    assert store.entry(tmp_path / "flow" / "all.json") is None


def test_a_write_leaves_no_other_file(store):
    store.write(store.answers_path("K-1"), {"a": 1})
    assert [p.name for p in store.directory.rglob("*") if p.is_file()] == ["K-1.json"]


# --- one answer ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "group", "answer"),
    [
        ("needs seen", "needs", "seen"),
        ("humanWork run", "humanWork", "run"),
        ("humanWork skip", "humanWork", "skip"),
        ("humanWork last", "humanWork", "last"),
        ("dependsOn K-2 accept", "dependsOn", "accept"),
        ("dependsOn K-2 ignore", "dependsOn", "ignore"),
        ("question q1 option 1", "question", "Red"),
        ("question q1 option 2", "question", "Blue"),
        ("question q1 text green", "question", "green"),
        ("question q1 text option 1", "question", "option 1"),
        ("question q1 text  'a'\n$(b)\u200b ", "question", "'a'\n$(b)"),
    ],
)
def test_an_item_and_its_answer(text, group, answer):
    item = RequirementsItem(text)
    assert item.group == group
    assert item.answer(RESULT) == answer


def test_an_item_names_its_key_or_question():
    assert RequirementsItem("dependsOn K-2 accept").key == "K-2"
    item = RequirementsItem("question q1 option 1")
    assert item.id == "q1"
    assert item.question(RESULT) == RESULT["questions"][0]


@pytest.mark.parametrize(
    "text",
    [
        "", "later", "Needs seen", "needs", "needs cloud login", "humanWork later", "humanWork Run", "humanWork run ", "humanWork  run",
        "dependsOn K-2", "dependsOn K-2 Accept", "dependsOn ../x accept", "dependsOn .. accept", "dependsOn a..b accept",
        "question q1", "question q1 later", "question q1 option", "question q1 option 0", "question q1 option 01", "question q1 option -1",
        "question q1 option \u0661", "question q1 option " + "9" * 5000, "question q1 option 1\n", "question q 1 option 1",
        "question q1 text", "question q1 text ", "question q1 text  \n\u200b ",
    ],
)  # fmt: skip
def test_another_form_is_refused(text):
    with pytest.raises(FlowError, match="^--item "):
        RequirementsItem(text)


@pytest.mark.parametrize("text", ["question q1 option 3", "question q9 option 1", "question q9 text x", "dependsOn K-3 accept", "dependsOn K-3 ignore"])
def test_an_item_the_result_does_not_have_is_refused(text):
    with pytest.raises(FlowError):
        RequirementsItem(text).answer(RESULT)


@pytest.mark.parametrize("text", ["needs seen", "humanWork skip"])
def test_an_item_about_an_empty_list_is_refused(text):
    with pytest.raises(FlowError, match="answers nothing"):
        RequirementsItem(text).answer(EMPTY)


def test_an_accepted_dependency_can_be_ignored_when_the_result_no_longer_names_it():
    assert RequirementsItem("dependsOn K-3 ignore").answer(EMPTY, accepted=["K-3"]) == "ignore"
    with pytest.raises(FlowError):
        RequirementsItem("dependsOn K-3 accept").answer(EMPTY, accepted=["K-3"])


# --- the answers of a ticket ---------------------------------------------------


def answered(store):
    answers = RequirementsAnswers(store, "K-1", HASH)
    answers.answer_question("q1", "Which colour?", "Blue", at="t1", provisional=False)
    answers.answer_human_work("all", "last", ["A", "B"], at="t2")
    answers.answer_dependency("all", "K-2", "ignore", at="t3")
    answers.see_needs(["cloud login"], at="t4")
    answers.save()
    return RequirementsAnswers(store, "K-1", HASH)


def test_the_answers_are_stored_with_their_times(store):
    answered(store)
    assert store.read(store.answers_path("K-1")) == {
        "ticketHash": HASH,
        "questions": [{"id": "q1", "question": "Which colour?", "answer": "Blue", "at": "t1", "provisional": False}],
        "humanWork": {"all": {"answer": "last", "items": ["A", "B"], "at": "t2"}},
        "dependsOn": {"all": {"K-2": {"answer": "ignore", "at": "t3"}}},
        "needs": [{"need": "cloud login", "at": "t4"}],
    }


def test_what_counts_as_answered(store):
    answers = answered(store)
    assert answers.question_answer("Which colour?") == "Blue"
    assert answers.question_answer("Which color?") is None
    assert answers.human_work_answer("all", ["B", "A"]) == "last"
    assert answers.human_work_answer("all", ["A"]) is None
    assert answers.human_work_answer("PROJ-1", ["A", "B"]) is None
    assert answers.dependency_answer("all", "K-2") == "ignore"
    assert answers.dependency_answer("PROJ-1", "K-2") is None
    assert answers.has_seen(" Cloud Login")
    assert not answers.has_seen("vpn")


def test_a_later_answer_replaces_the_earlier_one(store):
    answers = answered(store)
    answers.answer_question("q7", "Which colour?", "Red", at="t5", provisional=True)
    answers.answer_human_work("all", "run", ["A"], at="t5")
    answers.answer_dependency("all", "K-2", "accept", at="t5")
    answers.see_needs(["CLOUD LOGIN", "vpn"], at="t5")
    assert answers.questions == [{"id": "q7", "question": "Which colour?", "answer": "Red", "at": "t5", "provisional": True}]
    assert answers.human_work_answer("all", ["A"]) == "run"
    assert answers.dependency_answer("all", "K-2") == "accept"
    assert [entry["need"] for entry in answers.needs] == ["cloud login", "vpn"]


def test_answers_to_another_text_are_none_and_replaced_by_the_next_save(store):
    answered(store)
    other = RequirementsAnswers(store, "K-1", "b" * 64)
    assert (other.questions, other.human_work, other.depends_on, other.needs) == ([], {}, {}, [])
    assert RequirementsAnswers(store, "K-1", HASH).questions  # reading changed nothing
    other.save()
    assert RequirementsAnswers(store, "K-1", HASH).questions == []


@pytest.mark.parametrize(
    "change",
    [
        {"questions": {}}, {"questions": [{"id": "q1"}]}, {"humanWork": []}, {"humanWork": {"all": {"answer": "run", "at": "t"}}},
        {"humanWork": {"all": {"answer": "run", "at": "t", "items": [1]}}}, {"dependsOn": {"all": []}}, {"dependsOn": {"all": {"K-2": "accept"}}},
        {"needs": ["vpn"]}, {"needs": None},
    ],
)  # fmt: skip
def test_answers_of_another_shape_are_none(store, change):
    answered(store)
    path = store.answers_path("K-1")
    store.write(path, {**store.read(path), **change})
    assert RequirementsAnswers(store, "K-1", HASH).question_answer("Which colour?") is None


def with_flag(store, **flag):
    """The stored answers, their one question entry with exactly these further fields."""
    answered(store)
    path = store.answers_path("K-1")
    entry = {"id": "q1", "question": "Which colour?", "answer": "Blue", "at": "t1", **flag}
    store.write(path, {**store.read(path), "questions": [entry]})
    return RequirementsAnswers(store, "K-1", HASH)


@pytest.mark.parametrize("flag", [{}, {"provisional": True}, {"provisional": False}, {"provisional": False, "note": 1}])
def test_an_answer_with_or_without_the_provisional_flag_is_loaded_as_it_is(store, flag):
    answers = with_flag(store, **flag)
    assert answers.questions == [{"id": "q1", "question": "Which colour?", "answer": "Blue", "at": "t1", **flag}]


@pytest.mark.parametrize("flag", [None, "true", 1, 0, []])
def test_a_provisional_flag_that_is_no_boolean_makes_the_file_count_as_none(store, flag):
    answers = with_flag(store, provisional=flag)
    assert (answers.questions, answers.human_work, answers.depends_on, answers.needs) == ([], {}, {}, [])


# --- the tickets of a Jira flow --------------------------------------------------

CONFIG = {"keyPattern": re.compile(r"^PROJ-\d+$")}
ENTRY = {"key": "PROJ-1", "summary": "Add it", "description": "Body.", "eligible": True, "done": False, "blockedBy": []}


def jira(tmp_path, data):
    path = tmp_path / "tickets.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return JiraTicketsFile(path, CONFIG).tickets()


def test_the_jira_tickets(tmp_path):
    blocked = {**ENTRY, "key": "PROJ-2", "description": None, "blockedBy": ["XPROJ-5"]}
    first, second = jira(tmp_path, [ENTRY, blocked])
    assert (first.key, first.title, first.text) == ("PROJ-1", "Add it", "# Add it\n\nBody.")
    assert (first.blocked_by, first.eligible, first.done) == ([], True, False)
    assert (second.key, second.text, second.blocked_by) == ("PROJ-2", "# Add it\n\n", ["XPROJ-5"])
    assert jira(tmp_path, []) == []


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("{", "cannot read"),
        ("[" * 200_000, "cannot read"),
        ({"tickets": []}, "must be a JSON list"),
        (["PROJ-1"], "entry 1 must be an object"),
        ([{k: v for k, v in ENTRY.items() if k != "key"}], "entry 1: null is not a valid ticket key"),
        ([ENTRY, {**ENTRY, "key": "XPROJ-1"}], "entry 2: .*not a valid ticket key"),
        ([ENTRY, ENTRY], "has PROJ-1 twice"),
        ([{**ENTRY, "summary": None}], "PROJ-1: summary must be a string"),
        ([{**ENTRY, "description": 1}], "PROJ-1: description must be a string or null"),
        ([{k: v for k, v in ENTRY.items() if k != "description"}], "PROJ-1: description"),
        ([{**ENTRY, "eligible": "yes"}], "PROJ-1: eligible must be true or false"),
        ([{**ENTRY, "done": 0}], "PROJ-1: done must be true or false"),
        ([{**ENTRY, "blockedBy": "PROJ-2"}], "PROJ-1: blockedBy must be a list"),
        ([{**ENTRY, "blockedBy": [None]}], "PROJ-1: blockedBy must hold ticket keys"),
        ([{**ENTRY, "blockedBy": ["../x"]}], "PROJ-1: blockedBy must hold ticket keys"),
        ([{**ENTRY, "done": True}], "PROJ-1 cannot be both eligible and done"),
    ],
)
def test_a_wrong_jira_file_is_refused(tmp_path, data, message):
    with pytest.raises(FlowError, match=message):
        jira(tmp_path, data)


def test_a_missing_jira_file_is_refused(tmp_path):
    with pytest.raises(FlowError, match="cannot read"):
        JiraTicketsFile(tmp_path / "none.json", CONFIG).tickets()
