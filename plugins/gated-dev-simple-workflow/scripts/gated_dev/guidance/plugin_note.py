"""One note of the `## Notes for the plugin` section of a retrospective report."""

import re
import textwrap


class PluginNote:
    """The note `### <slug>` at line `line`; `body` holds `(number, line, fenced)` of the lines after the heading.

    The slug is `<area>/<kebab-case>` with an area of `AREAS`. The note has one line `- <label>: <value>` per label of
    `ITEMS`, each of which may go on in indented lines, and one line `Evidence: <key>, <key>` without continuation. Blank
    lines are ignored, the order of the parts is free, and any other line is a problem. A value without a letter or a digit
    is empty.
    """

    AREAS = ("spec", "design", "plan", "dev", "review", "orchestrator", "flow", "maint", "config", "docs")
    ITEMS = ("What happened", "Numbers", "Suggested change", "Why not guidance or config")
    EVIDENCE = "Evidence"
    MIN_KEYS = 2

    SLUG = re.compile(r"[a-z0-9-]+/[a-z0-9]+(-[a-z0-9]+)*")
    PART = re.compile(rf"(?:- ({'|'.join(ITEMS)})|({EVIDENCE})):(.*)")

    def __init__(self, line: int, slug: str, body: list[tuple[int, str, bool]]) -> None:
        self.line = line
        self.slug = slug
        self.body = body

    def problems(self, corpus_keys: frozenset[str]) -> list[tuple[int, str]]:
        """`(line, reason)`: the slug, then missing, empty and repeated parts, other text and the evidence keys."""
        parts, outside = self._parts()
        name = self.slug or "(no slug)"
        found: list[tuple[int, str]] = []
        if not self.SLUG.fullmatch(self.slug):
            found.append((self.line, f"note slug must be <area>/<kebab-case>: {name}"))
        elif self.slug.split("/")[0] not in self.AREAS:
            found.append((self.line, f"unknown area: {name}: the area must be one of {', '.join(self.AREAS)}"))
        first: dict[str, tuple[int, str]] = {}
        repeated: dict[str, int] = {}
        for label, number, value in parts:
            if label in first:
                repeated.setdefault(label, number)
            else:
                first[label] = (number, "\n".join(value))
        labels = (*self.ITEMS, self.EVIDENCE)
        empty = [label for label in labels if label in first and not any(char.isalnum() for char in first[label][1])]
        found.extend((self.line, f"missing part: {name}: {label}") for label in labels if label not in first)
        found.extend((first[label][0], f"empty part: {name}: {label}") for label in empty)
        found.extend((number, f"repeated part: {name}: {label}") for label, number in repeated.items())
        found.extend((number, f"text outside the parts of the note: {name}") for number in outside)
        if self.EVIDENCE in first and self.EVIDENCE not in empty:
            found.extend(self._evidence_problems(name, *first[self.EVIDENCE], corpus_keys))
        return found

    def values(self) -> dict[str, str] | None:
        """The text of each item of `ITEMS`, in that order; the `Evidence` line is not part of it.

        `None` when `problems` finds anything with the named keys taken as the corpus: the corpus is not judged here.
        A text is the first line stripped, then the continuation lines dedented together and right-stripped.
        """
        parts, _ = self._parts()
        named = frozenset(key for label, _, value in parts if label == self.EVIDENCE for key in self._keys(value[0]))
        if self.problems(named):
            return None
        return {item: self._text(value) for item in self.ITEMS for label, _, value in parts if label == item}

    def _text(self, value: list[str]) -> str:
        continuation = textwrap.dedent("\n".join(value[1:])).split("\n")
        return "\n".join(line.rstrip() for line in (value[0].strip(), *continuation) if line.strip())

    def _keys(self, value: str) -> list[str]:
        """The keys an `Evidence` value names, each once."""
        return list(dict.fromkeys(key for part in value.split(",") if (key := part.strip())))

    def _evidence_problems(self, name: str, number: int, value: str, corpus_keys: frozenset[str]) -> list[tuple[int, str]]:
        keys = self._keys(value)
        found: list[tuple[int, str]] = []
        if len(keys) < self.MIN_KEYS:
            found.append((number, f"too little evidence: {name} names {len(keys)} ticket(s), at least {self.MIN_KEYS} are needed"))
        found.extend((number, f"key not in the corpus: {name}: {key}") for key in keys if key not in corpus_keys)
        return found

    def _parts(self) -> tuple[list[tuple[str, int, list[str]]], list[int]]:
        """`(label, line, value lines)` of each part, and the first line of each run of lines that belong to none."""
        parts: list[tuple[str, int, list[str]]] = []
        outside: list[int] = []
        item: list[str] | None = None  # the value of the item that indented lines continue
        stray = False
        for number, line, fenced in self.body:
            if not line.strip():
                continue
            match = None if fenced else self.PART.fullmatch(line)
            if match:
                label = match[1] or match[2]
                value = [match[3]]
                parts.append((label, number, value))
                item = None if label == self.EVIDENCE else value
                stray = False
            elif item is not None and line[0] in " \t":
                item.append(line)
            else:
                if not stray:
                    outside.append(number)
                item = None
                stray = True
        return parts, outside
