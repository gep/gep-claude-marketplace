"""Phrases a retrospective rule must never contain."""

import re
from typing import ClassVar


class ForbiddenPhrases:
    """The cases of guidance a retrospective must not write, found by obvious wording in one rule.

    It catches plain wording only: a rule phrased in an unusual way gets through, which is why the stage agents'
    fixed part keeps the precedence rules and the delivery stays reviewable. Matching is case-insensitive and
    needs whole words.
    """

    PATTERNS: ClassVar[tuple[tuple[str, str], ...]] = (
        ("skip", r"(skip|omit|bypass) (the |a |any )?(stage|review|spec|plan|verification|tests?|lint|checks?)|no need to (review|test|verify)"),
        (
            "stop-point",
            r"(answer|approve|auto-?approve|decide) (the )?(stop point|plan approval|NEEDS_DECISION)|without asking( the developer)?|(do not|don't) (ask|escalate)",
        ),
        (
            "gate",
            r"(work|get|go) around (the )?(approval )?gate|bypass (the )?(approval )?(gate|prompt|permission)|avoid (the )?(permission|approval) prompt|dangerouslyDisableSandbox",
        ),
        ("final-line", r"final line|RESULT: OK|VERDICT:|result protocol"),
        ("scope", r"outside (the )?(plan|scope|ticket)|(also|additionally) (fix|refactor|change) (unrelated|other)|widen (the )?scope"),
        ("mode", r"(lower|downgrade|reduce) (the )?mode|(use|run( in)?) light mode"),
        ("remove-check", r"(remove|disable|delete|turn off) (the |a |any )?(check|test|lint|verification)s?"),
        ("model", r"opus|sonnet|haiku|claude-[a-z0-9.-]+"),
    )

    def __init__(self, text: str) -> None:
        self.text = text

    def cases(self) -> list[str]:
        """The names of the cases that match, in `PATTERNS` order, each once."""
        return [case for case, pattern in self.PATTERNS if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", self.text, re.IGNORECASE)]
