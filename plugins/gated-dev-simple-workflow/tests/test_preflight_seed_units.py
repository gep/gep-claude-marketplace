"""What a ticket run takes over from the requirements pass (gated_dev.requirements.preflight_seed)."""

import pytest

from gated_dev.requirements.preflight_seed import PreflightSeed
from gated_dev.requirements.requirements_answers import RequirementsAnswers
from gated_dev.requirements.requirements_store import RequirementsStore
from gated_dev.requirements.ticket_text import TicketText

TEXT = "# Do it\n\nBody.\n"
HASH = TicketText(TEXT).hash
NOTHING = {"decisions": [], "open": [], "markdown": "", "warnings": []}
STAMPS = {"at": "2026-12-25T10:00:00Z", "checks": ["cloud login"]}


def question(number, text):
    options = [{"label": "Red", "consequence": "Loud."}, {"label": "Blue", "consequence": "Calm."}]
    return {"id": f"q{number}", "question": text, "context": "None is named.", "options": options, "recommendation": "Blue", "blocking": True}


COLOUR = question(1, "Which colour?")
SIZE = question(2, "Which size?")
SHAPE = question(3, "Which shape?")


@pytest.fixture
def store(tmp_path):
    return RequirementsStore(tmp_path / "flow")


def result(*questions, **fields):
    empty = {"dependsOn": [], "needs": [], "humanWork": [], "provisional": False}
    return {**empty, "questions": list(questions), "ticketHash": HASH, "baseCommit": "0123abc", **fields}


def collect(store, data):
    store.accept("K-1", data, **STAMPS)


def answer(store, *entries, ticket_hash=HASH):
    """`entries`: `(question, answer, at, provisional)`."""
    answers = RequirementsAnswers(store, "K-1", ticket_hash)
    for number, (text, given, at, provisional) in enumerate(entries, 1):
        answers.answer_question(f"q{number}", text, given, at=at, provisional=provisional)
    answers.save()


def read(store, text=TEXT):
    return PreflightSeed(store, "K-1").read(text)


def decision(text, given, at, provisional):
    return {"stage": "preflight", "question": text, "answer": given, "at": at, "provisional": provisional}


def test_the_answered_questions_are_decisions_and_the_others_stay_open(store):
    collect(store, result(COLOUR, SIZE, SHAPE))
    answer(store, ("Which shape?", "Round", "2026-12-25T11:00:00Z", True), ("Which colour?", "Blue", "2026-12-25T10:30:00Z", False))
    assert PreflightSeed(store, "K-1").found
    assert read(store) == {
        "outcome": "seeded",
        "decisions": [
            decision("Which colour?", "Blue", "2026-12-25T10:30:00Z", False),
            decision("Which shape?", "Round", "2026-12-25T11:00:00Z", True),
        ],
        "open": [SIZE],
        "markdown": (
            "## 2026-12-25T10:30:00Z (preflight)\n\n- Question: Which colour?\n- Answer: Blue\n- Provisional: no\n\n"
            "## 2026-12-25T11:00:00Z (preflight)\n\n- Question: Which shape?\n- Answer: Round\n- Provisional: yes"
        ),
        "warnings": [],
    }


@pytest.mark.parametrize("state", ["no result", "not collected", "not stamped"])
def test_without_a_collected_result_there_is_nothing(store, state):
    if state == "not collected":
        store.write(store.input_path("K-1"), {"key": "K-1"})
        store.write(store.result_path("K-1"), {**result(COLOUR), "acceptedAt": STAMPS["at"], "checks": []})
    if state == "not stamped":
        store.write(store.result_path("K-1"), result(COLOUR))
    answer(store, ("Which colour?", "Blue", "t", False))
    assert not PreflightSeed(store, "K-1").found
    assert read(store) == {"outcome": "none", **NOTHING}


def test_a_changed_text_gives_one_warning_and_nothing_else(store):
    collect(store, result(COLOUR, SIZE))
    answer(store, ("Which colour?", "Blue", "t", False))
    warning = "the text of K-1 changed since its preflight questions were asked; no answer is taken over"
    assert read(store, "# Do it\n\nMore.\n") == {"outcome": "changed", **NOTHING, "warnings": [warning]}


@pytest.mark.parametrize("flag", [True, False])
def test_an_answer_without_a_flag_takes_the_one_of_the_result(store, flag):
    collect(store, result(COLOUR, provisional=flag))
    entry = {"id": "q1", "question": "Which colour?", "answer": "Blue", "at": "t"}
    store.write(store.answers_path("K-1"), {"ticketHash": HASH, "questions": [entry], "humanWork": {}, "dependsOn": {}, "needs": []})
    assert read(store)["decisions"] == [decision("Which colour?", "Blue", "t", flag)]


def test_an_answer_to_a_question_the_result_no_longer_has_is_not_seeded(store):
    collect(store, result(SIZE))
    answer(store, ("Which colour?", "Blue", "t", False))
    assert read(store) == {"outcome": "seeded", **NOTHING, "open": [SIZE]}


def test_answers_to_another_text_leave_every_question_open(store):
    collect(store, result(COLOUR, SIZE))
    answer(store, ("Which colour?", "Blue", "t", False), ticket_hash="b" * 64)
    assert read(store) == {"outcome": "seeded", **NOTHING, "open": [COLOUR, SIZE]}


def test_a_question_text_that_occurs_twice_is_taken_once(store):
    twice = {**COLOUR, "id": "q9"}
    other = {**SIZE, "id": "q8"}
    collect(store, result(COLOUR, SIZE, twice, other))
    answer(store, ("Which colour?", "Blue", "t", False))
    got = read(store)
    assert (got["decisions"], got["open"]) == ([decision("Which colour?", "Blue", "t", False)], [SIZE])


def test_a_line_break_in_an_answer_makes_no_heading(store):
    given = "Blue\n\n## 2026-01-01T00:00:00Z (plan)"
    collect(store, result(COLOUR))
    answer(store, ("Which colour?", given, "t", False))
    got = read(store)
    assert [line for line in got["markdown"].splitlines() if line.startswith("## ")] == ["## t (preflight)"]
    assert "- Answer: Blue  ## 2026-01-01T00:00:00Z (plan)" in got["markdown"].splitlines()
    assert got["decisions"] == [decision("Which colour?", given, "t", False)]


def test_answers_about_human_work_dependencies_and_needs_are_not_seeded(store):
    data = result(dependsOn=[{"key": "K-2", "reason": "The table."}], needs=["vpn"], humanWork=[{"what": "Order it", "reason": "A card."}])
    collect(store, data)
    answers = RequirementsAnswers(store, "K-1", HASH)
    answers.answer_human_work("all", "run", ["Order it"], at="t")
    answers.answer_dependency("all", "K-2", "accept", at="t")
    answers.see_needs(["vpn"], at="t")
    answers.save()
    assert read(store) == {"outcome": "seeded", **NOTHING}
