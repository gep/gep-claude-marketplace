"""One answer of the developer, as `flow.py answer --item` gets it."""

import re
from collections.abc import Collection, Mapping
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.requirements.requirements_text import RequirementsText


class RequirementsItem:
    """`text`, one `--item`; anything but these forms raises `FlowError`:

    `needs seen`, `humanWork run|skip|last`, `dependsOn <KEY> accept|ignore`, `question <id> option <n>` (from 1) and
    `question <id> text <free text>`. `group` is the first word; `key` (dependsOn) and `id` (question) are None elsewhere.
    """

    FORMS = tuple(
        re.compile(form, re.DOTALL)
        for form in (
            r"(?P<group>needs) (?P<word>seen)",
            r"(?P<group>humanWork) (?P<word>run|skip|last)",
            r"(?P<group>dependsOn) (?P<key>[A-Za-z0-9._-]+) (?P<word>accept|ignore)",
            r"(?P<group>question) (?P<id>[A-Za-z0-9_-]{1,40}) option (?P<option>[1-9][0-9]{0,2})",
            r"(?P<group>question) (?P<id>[A-Za-z0-9_-]{1,40}) text (?P<free>.*)",
        )
    )
    USAGE = "needs seen, humanWork run|skip|last, dependsOn KEY accept|ignore, question ID option N or question ID text WORDS"

    def __init__(self, text: str) -> None:
        self.text = text
        found = next((match.groupdict() for form in self.FORMS if (match := form.fullmatch(text))), None)
        if found is None:
            raise self._error(f"must be {self.USAGE}")
        self.group: str = found["group"]
        self.key: str | None = found.get("key")
        self.id: str | None = found.get("id")
        self.option = int(found["option"]) if found.get("option") else None
        self._word: str | None = found.get("word")
        self._free = RequirementsText(found["free"]).clean if "free" in found else None
        if self.key is not None and not LaunchNaming.is_safe_key(self.key):
            raise self._error("names no ticket key")
        if self._free == "":
            raise self._error("has no text")

    def answer(self, result: Mapping[str, Any], accepted: Collection[str] = ()) -> str:
        """The answer to store: `seen`, `run`, `skip`, `last`, `accept`, `ignore`, the label of the option or the free text.

        Raises when `result` (`RequirementsStore.current`) has nothing this item answers. `accepted` holds the dependencies of
        the ticket that were accepted earlier: `ignore` takes one back also when the result no longer names it.
        """
        if self.group == "question":
            return self._question_answer(result)
        if self.group == "dependsOn":
            known = {entry["key"] for entry in result["dependsOn"]} | (set(accepted) if self._word == "ignore" else set())
            if self.key not in known:
                raise self._error(f"names {self.key}, which is no dependency in the result")
        elif not result[self.group]:
            raise self._error(f"answers nothing: the result has no {self.group}")
        return str(self._word)

    def question(self, result: Mapping[str, Any]) -> dict:
        """The question of `result` this item answers."""
        found = next((question for question in result["questions"] if question["id"] == self.id), None)
        if found is None:
            raise self._error(f"names {self.id}, which is no question in the result")
        return found

    def _question_answer(self, result: Mapping[str, Any]) -> str:
        options = self.question(result)["options"]
        if self.option is None:
            return str(self._free)
        if self.option > len(options):
            raise self._error(f"names option {self.option} of {len(options)}")
        return options[self.option - 1]["label"]

    def _error(self, problem: str) -> FlowError:
        return FlowError(f"--item {self.text!r} {problem}")
