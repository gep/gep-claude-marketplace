"""What a ticket run that starts takes over from the requirements pass."""

from collections.abc import Sequence

from gated_dev.requirements.requirements_answers import RequirementsAnswers
from gated_dev.requirements.requirements_store import RequirementsStore
from gated_dev.requirements.requirements_text import RequirementsText
from gated_dev.requirements.ticket_text import TicketText


class PreflightSeed:
    """The collected result of `key` in `store`, read once; nothing is written.

    Only the answers to questions are taken over: `humanWork`, `dependsOn` and `needs` belong to the flow and are not read.
    Raises `FlowError` like `RequirementsStore.collected`.
    """

    STAGE = "preflight"

    def __init__(self, store: RequirementsStore, key: str) -> None:
        self.store = store
        self.key = key
        self.result = store.collected(key)

    @property
    def found(self) -> bool:
        """There is a collected result."""
        return self.result is not None

    def empty(self, outcome: str, *, warnings: Sequence[str] = ()) -> dict:
        """An answer that takes nothing over."""
        return {"outcome": outcome, "decisions": [], "open": [], "markdown": "", "warnings": list(warnings)}

    def read(self, text: str) -> dict:
        """`{outcome, decisions, open, markdown, warnings}` for a run of the ticket with the source text `text`.

        `outcome`: `none` without a result, `changed` when the result is of another text, else `seeded`. A decision per
        answered question, the whole question object in `open` for each other one; `markdown` holds the decisions as
        entries of `decisions.md`.
        """
        if self.result is None:
            return self.empty("none")
        if TicketText(text).hash != self.result["ticketHash"]:
            warning = f"the text of {self.key} changed since its preflight questions were asked; no answer is taken over"
            return self.empty("changed", warnings=[warning])
        answers = RequirementsAnswers(self.store, self.key, self.result["ticketHash"])
        stored = {entry["question"]: entry for entry in answers.questions}
        questions: dict[str, dict] = {}
        for question in self.result["questions"]:
            questions.setdefault(question["question"], question)
        decisions = [self._decision(stored[name]) for name in questions if name in stored]
        return {
            "outcome": "seeded",
            "decisions": decisions,
            "open": [question for name, question in questions.items() if name not in stored],
            "markdown": "\n\n".join(self._block(decision) for decision in decisions),
            "warnings": [],
        }

    def _decision(self, entry: dict) -> dict:
        """The `state.decisions` entry of a stored answer; one stored without the flag takes the flag of the result."""
        return {
            "stage": self.STAGE,
            "question": entry["question"],
            "answer": entry["answer"],
            "at": entry["at"],
            "provisional": entry.get("provisional", self.result["provisional"]),
        }

    def _block(self, decision: dict) -> str:
        """The entry of `decisions.md`; each text is one line, so it cannot make a heading or another entry."""
        lines = (
            f"## {decision['at']} ({self.STAGE})",
            "",
            f"- Question: {RequirementsText(decision['question']).line}",
            f"- Answer: {RequirementsText(decision['answer']).line}",
            f"- Provisional: {'yes' if decision['provisional'] else 'no'}",
        )
        return "\n".join(lines)
