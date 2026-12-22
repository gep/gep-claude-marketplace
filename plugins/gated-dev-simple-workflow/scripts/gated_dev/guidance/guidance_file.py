"""The format of one guidance file."""

import re

from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_rule import GuidanceRule


class GuidanceFile:
    """The text of `<workflowDir>/guidance/<role>.md` and its format problems.

    A title line `# Guidance: <role>`, free text, then rules: list items `- **G-<role>-<n>** <rule> (<origin>)` whose
    continuation lines are indented. `dev.md` may also hold the sections `## godzilla`, `## workhorse` and `## pawn`.
    The origin is `(manual)`, `(retro-<n>: KEY, ...)` or `(bootstrap: <evidence>, ...)`; an evidence item is `#<n>` of a
    pull request or a path without spaces, commas or parentheses. Only its format is checked here, never whether it exists.
    """

    MAX_LINES = 80
    MAX_CHARS = 6000
    KEY = r"[A-Za-z][A-Za-z0-9._-]*"
    EVIDENCE = GuidanceRule.EVIDENCE
    ORIGIN = re.compile(rf"\((manual|retro-[1-9]\d*: {KEY}(, {KEY})*|bootstrap: {EVIDENCE}(, {EVIDENCE})*)\)$")

    def __init__(self, label: str, role: str, text: str) -> None:
        self.label = label
        self.role = role
        self.text = text
        self.id_pattern = re.compile(rf"^- \*\*(G-{role}-[1-9]\d*)\*\*\s")

    @property
    def empty(self) -> bool:
        """Nothing but whitespace: no guidance, and nothing to check."""
        return not self.text.strip()

    def problems(self) -> list[GuidanceProblem]:
        if self.empty:
            return []
        lines = self.text.splitlines()
        found: list[GuidanceProblem] = []
        if len(lines) > self.MAX_LINES:
            found.append(self._problem(f"over {self.MAX_LINES} lines ({len(lines)})"))
        if len(self.text) > self.MAX_CHARS:
            found.append(self._problem(f"over {self.MAX_CHARS} characters ({len(self.text)})"))
        found.extend(self._structure(lines))
        return found

    def _problem(self, reason: str, line: int | None = None) -> GuidanceProblem:
        return GuidanceProblem(self.label, reason, line)

    def rules(self) -> list[GuidanceRule]:
        """Every rule with a valid id, in file order, continuation lines included."""
        if self.empty:
            return []
        return self._walk(self.text.splitlines())[1]

    def free_text(self) -> list[tuple[int, str]]:
        """`(line number, line)` of every non-empty line between the title and the first rule or section, comments included."""
        if self.empty:
            return []
        return self._walk(self.text.splitlines())[2]

    def _structure(self, lines: list[str]) -> list[GuidanceProblem]:
        return self._walk(lines)[0]

    def _walk(self, lines: list[str]) -> tuple[list[GuidanceProblem], list[GuidanceRule], list[tuple[int, str]]]:
        """One pass over the file for the format problems, the rules and the free text, so they never disagree."""
        found: list[GuidanceProblem] = []
        rules: list[GuidanceRule] = []
        free: list[tuple[int, str]] = []
        title = f"# Guidance: {self.role}"
        first = next(n for n, line in enumerate(lines) if line.strip())
        if lines[first].rstrip() != title:
            found.append(self._problem(f'missing title: the first line must be "{title}"', first + 1))
        start = first + 1 if lines[first].startswith("# ") else first
        seen: set[str] = set()
        rule: tuple[int, list[str]] | None = None
        rule_section: str | None = None
        section: str | None = None
        in_rules = False
        for n in range(start, len(lines)):
            line = lines[n]
            if not line.strip():
                continue
            if line[0] in " \t":
                if rule is not None:
                    rule[1].append(line.strip())
                elif in_rules:
                    found.append(self._problem("text outside a rule", n + 1))
                else:
                    free.append((n + 1, line.rstrip()))
                continue
            found.extend(self._finish(rule))
            self._collect(rule, rule_section, rules)
            rule = None
            if line.startswith("- "):
                in_rules = True
                rule = (n + 1, [line.rstrip()])
                rule_section = section
                found.extend(self._id(line, n + 1, seen))
            elif line.startswith(("# ", "## ")):
                if self._heading_allowed(line):
                    if line.startswith("## "):
                        section = line[3:].strip()
                else:
                    found.append(self._problem(f"unexpected heading: {line.strip()}", n + 1))
                in_rules = in_rules or line.startswith("## ")
            elif in_rules:
                found.append(self._problem("text outside a rule", n + 1))
            else:
                free.append((n + 1, line.rstrip()))
        found.extend(self._finish(rule))
        self._collect(rule, rule_section, rules)
        return found, rules, free

    def _collect(self, rule: tuple[int, list[str]] | None, section: str | None, rules: list[GuidanceRule]) -> None:
        """Add a finished list item to `rules` when it has a valid, not yet used id."""
        if rule is None:
            return
        text = " ".join(rule[1])[2:].strip()
        match = self.id_pattern.match(rule[1][0])
        if not match or any(r.id == match[1] for r in rules):
            return
        rules.append(GuidanceRule(match[1], rule[0], section, text))

    def _heading_allowed(self, line: str) -> bool:
        return self.role == "dev" and line.rstrip() in {f"## {tier}" for tier in GuidanceRoles.TIERS}

    def _id(self, line: str, number: int, seen: set[str]) -> list[GuidanceProblem]:
        match = self.id_pattern.match(line)
        if not match:
            return [self._problem(f"rule without id: expected - **G-{self.role}-<n>** at the start", number)]
        if match[1] in seen:
            return [self._problem(f"duplicate id {match[1]}", number)]
        seen.add(match[1])
        return []

    def _finish(self, rule: tuple[int, list[str]] | None) -> list[GuidanceProblem]:
        """The origin check of a finished rule: its text, continuation lines joined, ends with a known origin."""
        if rule is None:
            return []
        if self.ORIGIN.search(" ".join(rule[1]).strip()):
            return []
        return [self._problem("rule without origin: end it with (manual), (retro-<n>: KEY) or (bootstrap: <path or #PR>)", rule[0])]
