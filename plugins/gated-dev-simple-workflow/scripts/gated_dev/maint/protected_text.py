"""The parts of a CLAUDE.md that the weekly review must never change."""

import re
from typing import Any


class ProtectedText:
    """The protected blocks of a text: keep blocks and `(binding)` sections.

    A keep block runs from the line holding `KEEP_START` through the line holding `KEEP_END` (an unterminated one runs to the
    end of the text). A binding block is an ATX heading line whose text contains `BINDING`, plus everything up to the next ATX
    heading of the same or a higher level (or the end of the text); its subsections belong to it. Lines inside fenced code
    blocks are never headings or markers. Blocks are compared exactly: no newline translation, no stripping. Setext headings
    (underlined with `===` or `---`) are not recognised.
    """

    KEEP_START = "<!-- gated-dev: keep -->"
    KEEP_END = "<!-- gated-dev: end -->"
    BINDING = "(binding)"

    HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
    FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
    LINES = re.compile(r"[^\n]*\n|[^\n]+")

    def __init__(self, text: str) -> None:
        self.text = text

    def blocks(self) -> list[dict[str, Any]]:
        """The protected blocks in order of their first line: `{kind: keep|binding, line, title, text}`."""
        return [{key: block[key] for key in ("kind", "line", "title", "text")} for block in self._scan()]

    def violations(self, edited: str) -> list[dict[str, Any]]:
        """The blocks of this text that `edited` does not keep byte-identical: `{kind, line, title}`.

        The blocks must appear in `edited` in the same order, each at the start of a line. A block that ran to the end of the
        text must still end `edited`; a binding block must still be followed by a heading of the same or a higher level (or
        the end), so text added at the end of a protected section counts as a change of it.
        """
        found: list[dict[str, Any]] = []
        floor = 0
        previous: tuple[int, int, int] | None = None  # (end in this text, start in edited, end in edited)
        for block in self._scan():
            lower = floor
            if previous is not None and block["start"] < previous[0]:
                lower = previous[1]  # nested in the previous block: it may start inside the previous match
            position = self._find(block, edited, lower)
            if position is None:
                found.append({"kind": block["kind"], "line": block["line"], "title": block["title"]})
                continue
            floor = position + len(block["text"])
            previous = (block["end"], position, floor)
        return found

    def fenced(self) -> list[bool]:
        """Per line of `LINES`: whether it is part of a fenced code block (the fence lines included)."""
        flags: list[bool] = []
        fence: tuple[str, int] | None = None
        for line in self.LINES.findall(self.text):
            body = line.rstrip("\r\n")
            if fence is None:
                match = self.FENCE.match(body)
                if match and not (match.group(1)[0] == "`" and "`" in match.group(2)):
                    fence = (match.group(1)[0], len(match.group(1)))
                flags.append(fence is not None)
                continue
            flags.append(True)
            match = self.FENCE.match(body)
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= fence[1] and not match.group(2).strip():
                fence = None
        return flags

    def _find(self, block: dict[str, Any], edited: str, floor: int) -> int | None:
        text = block["text"]
        position = edited.find(text, floor)
        while position != -1:
            if self._fits(block, edited, position):
                return position
            position = edited.find(text, position + 1)
        return None

    def _fits(self, block: dict[str, Any], edited: str, position: int) -> bool:
        if position and edited[position - 1] != "\n":
            return False
        rest = edited[position + len(block["text"]) :]
        if block["end"] == len(self.text):
            return rest == ""
        if block["kind"] == "binding" and rest:
            match = self.HEADING.match(rest.split("\n", 1)[0])
            return match is not None and len(match.group(1)) <= block["level"]
        return True

    def _scan(self) -> list[dict[str, Any]]:
        lines = self.LINES.findall(self.text)
        offsets = [0]
        for line in lines:
            offsets.append(offsets[-1] + len(line))
        fenced = self.fenced()
        found = self._keep_blocks(lines, offsets, fenced) + self._binding_blocks(lines, offsets, fenced)
        return sorted(found, key=lambda block: block["start"])

    def _keep_blocks(self, lines: list[str], offsets: list[int], fenced: list[bool]) -> list[dict[str, Any]]:
        blocks = []
        index = 0
        while index < len(lines):
            if fenced[index] or self.KEEP_START not in lines[index]:
                index += 1
                continue
            last = len(lines) - 1
            for candidate in range(index + 1, len(lines)):
                if not fenced[candidate] and self.KEEP_END in lines[candidate]:
                    last = candidate
                    break
            blocks.append(self._block("keep", lines, offsets, index, last + 1))
            index = last + 1
        return blocks

    def _binding_blocks(self, lines: list[str], offsets: list[int], fenced: list[bool]) -> list[dict[str, Any]]:
        blocks = []
        for index, line in enumerate(lines):
            level = self._level(line, fenced[index])
            if level is None or self.BINDING not in line:
                continue
            stop = len(lines)
            for candidate in range(index + 1, len(lines)):
                later = self._level(lines[candidate], fenced[candidate])
                if later is not None and later <= level:
                    stop = candidate
                    break
            block = self._block("binding", lines, offsets, index, stop)
            block["level"] = level
            blocks.append(block)
        return blocks

    def _level(self, line: str, fenced: bool) -> int | None:
        """The level of the ATX heading `line`, None when it is not one."""
        if fenced:
            return None
        match = self.HEADING.match(line.rstrip("\r\n"))
        return len(match.group(1)) if match else None

    def _block(self, kind: str, lines: list[str], offsets: list[int], first: int, stop: int) -> dict[str, Any]:
        return {
            "kind": kind,
            "line": first + 1,
            "title": lines[first].strip(),
            "text": self.text[offsets[first] : offsets[stop]],
            "start": offsets[first],
            "end": offsets[stop],
        }
