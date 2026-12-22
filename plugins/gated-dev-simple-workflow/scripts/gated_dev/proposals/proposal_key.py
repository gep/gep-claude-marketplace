"""One config key as a proposal names it."""

import json
import re
import unicodedata
from typing import Any

from gated_dev.guidance.forbidden_phrases import ForbiddenPhrases
from gated_dev.launch.ticket_project import TicketProject


class ProposalKey:
    """Whether the key `name` may be proposed, and which values and sentences it takes.

    Seven keys may be proposed: the lists, which a proposal only extends, and the scalars. A value is put in front of the
    developer and then into the config, so it must look like what it is: no line breaks, control, invisible or
    direction-changing characters. The entries of the path lists also go into a quoted shell pathspec.
    """

    LISTS = ("modeRules", "riskPaths", "design.rules", "design.paths")
    SCALARS = ("devTier", "setupCommand", "formatCommand")
    FORBIDDEN_TREES = ("models", "mode", "modes", "tracker")
    FORBIDDEN = ("autoMerge", "autoApprovePlan", "design.autoApprove", "autoResolveConflicts", "retro.autoApply")
    PATH_LISTS = ("riskPaths", "design.paths")
    SENTENCE_LISTS = ("modeRules", "design.rules")
    HIDDEN = ("Cc", "Cf", "Zl", "Zp", "Cs")
    UNQUOTABLE = "'\"`$\\"
    # A sentence of `modeRules` that may lower a mode, on top of `ForbiddenPhrases`: any `light` except `never light`,
    # `not light` and the UI's `light theme`, because the ways to allow the light mode cannot be listed.
    LOWERING = r"(?<!\w)(at most medium|(?<!\bnever )(?<!\bnot )light(?! theme)|(never|not) (heavy|medium))(?!\w)"

    def __init__(self, name: Any) -> None:
        self.name = name

    @property
    def is_list(self) -> bool:
        return self.name in self.LISTS

    def problem(self) -> str | None:
        """Why the key may not be proposed, or None."""
        if self.name in self.LISTS or self.name in self.SCALARS:
            return None
        if isinstance(self.name, str) and (self.name in self.FORBIDDEN or self.name.split(".")[0] in self.FORBIDDEN_TREES):
            return f"forbidden key: {json.dumps(self.name)}"
        return f"unknown key: {json.dumps(self.name)}"

    def hides(self, text: str) -> bool:
        """True when `text` holds a character that does not show as what it is."""
        return any(unicodedata.category(char) in self.HIDDEN for char in text)

    def value_problem(self, value: Any) -> str | None:
        """Why `value` is not a value of this (allowed) key, or None."""
        if self.name == "devTier":
            tiers = TicketProject.DEV_TIERS
            return None if isinstance(value, str) and value in tiers else f"devTier must be one of {', '.join(sorted(tiers))}"
        if self.is_list:
            if not (isinstance(value, list) and value and all(isinstance(e, str) and e.strip() for e in value)):
                return f"{self.name} must be a non-empty list of non-blank strings"
            texts = value
        else:
            if not (isinstance(value, str) and value.strip()):
                return f"{self.name} must be a non-blank string"
            texts = [value]
        if any(self.hides(text) for text in texts):
            return f"{self.name} holds a control, invisible or line-break character"
        if self.name in self.PATH_LISTS:
            for path in texts:
                if path.startswith("/") or ".." in path.split("/") or any(char in self.UNQUOTABLE for char in path):
                    return f"{self.name} entry must be a relative path without .., quotes, backticks, $ or backslashes: {json.dumps(path)}"
        return None

    def wording_problems(self, entries: list[str]) -> list[str]:
        """The forbidden cases of each sentence a proposal adds to a sentence list; none for the other keys."""
        if self.name not in self.SENTENCE_LISTS:
            return []
        found: list[str] = []
        for entry in entries:
            cases = ForbiddenPhrases(entry).cases()
            if self.name == "modeRules" and "mode" not in cases and re.search(self.LOWERING, entry, re.IGNORECASE):
                cases.append("mode")
            found.extend(f"forbidden wording: {case}: {json.dumps(entry)}" for case in cases)
        return list(dict.fromkeys(found))
