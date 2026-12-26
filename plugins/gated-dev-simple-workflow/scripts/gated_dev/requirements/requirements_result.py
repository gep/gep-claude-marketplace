"""The result file of a `ticket-preflight` agent: untrusted until it is checked."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.requirements.requirements_text import RequirementsText


class RequirementsResult:
    """`data`, the parsed JSON of a result file.

    Every failure is a `FlowError` that names the field and quotes nothing the agent wrote. The meaning of a text is not read:
    it is shown to the developer as data.
    """

    FIELDS = ("questions", "dependsOn", "needs", "humanWork", "provisional", "ticketHash", "baseCommit")
    QUESTION_FIELDS = ("id", "question", "context", "options", "recommendation", "blocking")
    MAX_OPTIONS = 3
    """A question to the developer has four places, and the last one is `LATER`."""
    LATER = "Decide later"
    ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
    HASH = re.compile(r"[0-9a-f]{64}")
    COMMIT = re.compile(r"[0-9a-f]{7,64}")
    MAX_SHOWN = 40

    def __init__(self, data: Any) -> None:
        self.data = data

    def checked(self) -> dict:
        """The result with cleaned texts and without unknown fields. It says nothing about which ticket the result is of."""
        return self._checked([])

    def trimmed(self, source: Mapping[str, Any], tickets: Mapping[str, Mapping[str, Any]]) -> tuple[dict, list[str]]:
        """The checked result for the ticket whose input file holds `source`, and a message for each thing that was dropped.

        `tickets` is the last listing of the flow (`FlowState.requirements["tickets"]`). Raises when `ticketHash` or
        `baseCommit` is not the one of `source`. `provisional` becomes true when the ticket has an unfinished blocker or a
        dependency that was kept.
        """
        messages: list[str] = []
        result = self._checked(messages)
        for field in ("ticketHash", "baseCommit"):
            if result[field] != source[field]:
                raise self._error(field, "is not the one of the input file")
        kept: list[dict] = []
        for entry in result["dependsOn"]:
            problem = self._problem(entry["key"], source, tickets, [other["key"] for other in kept])
            if problem:
                messages.append(f"dependsOn {self._shown(entry['key'])} dropped: {problem}")
            else:
                kept.append(entry)
        provisional = result["provisional"] or bool(kept) or bool(source["blockedBy"])
        return {**result, "dependsOn": kept, "provisional": provisional}, messages

    def _problem(self, key: str, source: Mapping[str, Any], tickets: Mapping[str, Mapping[str, Any]], kept: Sequence[str]) -> str | None:
        """Why `key` cannot be an undeclared dependency of the ticket, or None."""
        if key == source["key"]:
            return "it is the ticket itself"
        if key in source["blockedBy"]:
            return "the ticket already names it as a blocker"
        if key not in tickets:
            return "not a ticket of this flow"
        if tickets[key].get("done"):
            return "it is done"
        return "it is named twice" if key in kept else None

    def _checked(self, messages: list[str]) -> dict:
        data = self._object(self.data, "", self.FIELDS, messages)
        questions = [self._question(raw, f"questions[{i}]", messages) for i, raw in enumerate(self._list(data["questions"], "questions"))]
        if len({question["id"] for question in questions}) < len(questions):
            raise self._error("questions", "has two entries with the same id")
        return {
            "questions": questions,
            "dependsOn": self._entries(data, "dependsOn", "key", messages),
            "needs": [self._line(raw, f"needs[{i}]") for i, raw in enumerate(self._list(data["needs"], "needs"))],
            "humanWork": self._entries(data, "humanWork", "what", messages),
            "provisional": self._flag(data["provisional"], "provisional"),
            "ticketHash": self._match(data["ticketHash"], "ticketHash", self.HASH, "64 lower-case hex digits"),
            "baseCommit": self._match(data["baseCommit"], "baseCommit", self.COMMIT, "a commit id"),
        }

    def _question(self, raw: Any, where: str, messages: list[str]) -> dict:
        question = self._object(raw, where, self.QUESTION_FIELDS, messages)
        options = []
        for i, entry in enumerate(self._list(question["options"], f"{where}.options")):
            name = f"{where}.options[{i}]"
            option = self._object(entry, name, ("label", "consequence"), messages)
            options.append({"label": self._line(option["label"], f"{name}.label"), "consequence": self._text(option["consequence"], f"{name}.consequence")})
        labels = [option["label"] for option in options]
        if not 1 <= len(options) <= self.MAX_OPTIONS:
            raise self._error(f"{where}.options", f"must have 1 to {self.MAX_OPTIONS} entries")
        if len(set(labels)) < len(labels):
            raise self._error(f"{where}.options", "has two equal labels")
        if self.LATER.casefold() in (label.casefold() for label in labels):
            raise self._error(f"{where}.options", f'must not have the label "{self.LATER}": the question gets it anyway')
        recommendation = self._line(question["recommendation"], f"{where}.recommendation")
        if recommendation not in labels:
            raise self._error(f"{where}.recommendation", "must be the label of an option")
        return {
            "id": self._match(question["id"], f"{where}.id", self.ID, "1 to 40 letters, digits, _ or -"),
            "question": self._text(question["question"], f"{where}.question"),
            "context": self._text(question["context"], f"{where}.context"),
            "options": options,
            "recommendation": recommendation,
            "blocking": self._flag(question["blocking"], f"{where}.blocking"),
        }

    def _entries(self, data: Mapping[str, Any], field: str, name: str, messages: list[str]) -> list[dict]:
        """The list `field` of `{<name>, reason}` objects."""
        entries = []
        for i, raw in enumerate(self._list(data[field], field)):
            where = f"{field}[{i}]"
            entry = self._object(raw, where, (name, "reason"), messages)
            entries.append({name: self._line(entry[name], f"{where}.{name}"), "reason": self._text(entry["reason"], f"{where}.reason")})
        return entries

    def _object(self, value: Any, where: str, fields: Sequence[str], messages: list[str]) -> dict:
        """`value` with exactly `fields`; a message for each other field."""
        if not isinstance(value, dict):
            raise self._error(where, "must be an object")
        prefix = f"{where}." if where else ""
        for field in fields:
            if field not in value:
                raise self._error(f"{prefix}{field}", "is missing")
        messages.extend(f"unknown field {self._shown(field)} of {where or 'the result'} dropped" for field in value if field not in fields)
        return {field: value[field] for field in fields}

    def _list(self, value: Any, where: str) -> list:
        if not isinstance(value, list):
            raise self._error(where, "must be a list")
        return value

    def _flag(self, value: Any, where: str) -> bool:
        if not isinstance(value, bool):
            raise self._error(where, "must be true or false")
        return value

    def _match(self, value: Any, where: str, pattern: re.Pattern[str], what: str) -> str:
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise self._error(where, f"must be {what}")
        return value

    def _text(self, value: Any, where: str) -> str:
        if not isinstance(value, str) or not (text := RequirementsText(value).clean):
            raise self._error(where, "must be a text that is not blank")
        return text

    def _line(self, value: Any, where: str) -> str:
        return RequirementsText(self._text(value, where)).line

    def _shown(self, name: str) -> str:
        """A name the agent wrote, escaped and cut, for a message."""
        return ascii(name[: self.MAX_SHOWN])

    def _error(self, where: str, problem: str) -> FlowError:
        return FlowError(f"{where or 'the result'} {problem}")
