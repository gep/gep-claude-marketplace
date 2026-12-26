"""What the developer answered about one ticket."""

from collections.abc import Collection, Iterable, Sequence
from typing import Any

from gated_dev.launch.check_name import CheckName
from gated_dev.requirements.requirements_store import RequirementsStore


class RequirementsAnswers:
    """`answers/<KEY>.json` of `store`, for the ticket text with the hash `ticket_hash`.

    Answers to another text, and a file that cannot be read or has another shape, count as none; `save` replaces them.
    A question is matched by its text, human work by the set of its `what`, so a new reading of the same ticket text asks
    again only about what is new or reworded. Human work and dependencies are kept per flow, because their effect is in the
    state of that flow. A question entry holds `provisional` when the answer was given while a ticket this one depends on was
    not done, or the result it answers was marked so; an older file has entries without it. The `answer_...` methods and
    `see_needs` change this object, `save` writes the file.
    """

    def __init__(self, store: RequirementsStore, key: str, ticket_hash: str) -> None:
        self.store = store
        self.path = store.answers_path(key)
        self.ticket_hash = ticket_hash
        self.questions: list[dict] = []
        self.human_work: dict[str, dict] = {}
        self.depends_on: dict[str, dict[str, dict]] = {}
        self.needs: list[dict] = []
        raw = store.read_or_none(self.path)
        if isinstance(raw, dict) and raw.get("ticketHash") == ticket_hash and self._is_valid(raw):
            self.questions, self.human_work = raw["questions"], raw["humanWork"]
            self.depends_on, self.needs = raw["dependsOn"], raw["needs"]

    def question_answer(self, question: str) -> str | None:
        """The answer to the question with that text."""
        return next((entry["answer"] for entry in self.questions if entry["question"] == question), None)

    def human_work_answer(self, flow: str, items: Iterable[str]) -> str | None:
        """`run`, `skip` or `last`, when `flow` has an answer for exactly these `what` texts."""
        entry = self.human_work.get(flow)
        return entry["answer"] if entry and set(entry["items"]) == set(items) else None

    def dependency_answer(self, flow: str, other: str) -> str | None:
        """`accept` or `ignore`."""
        entry = self.depends_on.get(flow, {}).get(other)
        return entry["answer"] if entry else None

    def has_seen(self, need: str) -> bool:
        return CheckName(need).folded in {CheckName(entry["need"]).folded for entry in self.needs}

    def answer_question(self, question_id: str, question: str, answer: str, *, at: str, provisional: bool) -> None:
        others = [entry for entry in self.questions if entry["question"] != question]
        self.questions = [*others, {"id": question_id, "question": question, "answer": answer, "at": at, "provisional": provisional}]

    def answer_human_work(self, flow: str, answer: str, items: Sequence[str], *, at: str) -> None:
        self.human_work[flow] = {"answer": answer, "items": list(items), "at": at}

    def answer_dependency(self, flow: str, other: str, answer: str, *, at: str) -> None:
        self.depends_on.setdefault(flow, {})[other] = {"answer": answer, "at": at}

    def see_needs(self, needs: Iterable[str], *, at: str) -> None:
        """Records that these needs were shown; the caller leaves out the ones a declared check covers."""
        for need in needs:
            if not self.has_seen(need):
                self.needs.append({"need": need, "at": at})

    def save(self) -> None:
        self.store.write(
            self.path,
            {
                "ticketHash": self.ticket_hash,
                "questions": self.questions,
                "humanWork": self.human_work,
                "dependsOn": self.depends_on,
                "needs": self.needs,
            },
        )

    def _is_valid(self, raw: dict) -> bool:
        human_work, depends_on = raw.get("humanWork"), raw.get("dependsOn")
        if not isinstance(human_work, dict) or not isinstance(depends_on, dict) or not all(isinstance(edges, dict) for edges in depends_on.values()):
            return False
        edges = [entry for flow in depends_on.values() for entry in flow.values()]
        works = list(human_work.values())
        return (
            self._are_entries(raw.get("questions"), ("id", "question", "answer", "at"))
            and all(isinstance(entry.get("provisional", False), bool) for entry in raw["questions"])
            and self._are_entries(raw.get("needs"), ("need", "at"))
            and self._are_entries(works, ("answer", "at"))
            and self._are_entries(edges, ("answer", "at"))
            and all(isinstance(entry.get("items"), list) and all(isinstance(item, str) for item in entry["items"]) for entry in works)
        )

    def _are_entries(self, value: Any, names: Collection[str]) -> bool:
        """A list of objects that hold a string under each of `names`."""
        return isinstance(value, list) and all(isinstance(entry, dict) and all(isinstance(entry.get(name), str) for name in names) for entry in value)
