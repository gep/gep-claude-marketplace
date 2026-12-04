"""Reading a `ticket.md` (front matter, title) and ordering ticket keys; shared by the launcher and the flow."""

import re
from typing import Any


class TicketFile:
    """The text of one `ticket.md`, split into its simple YAML front matter and its body.

    The front matter knows `key: value`, `key: [a, b]` and `key:` followed by `- item` lines.
    """

    FRONT_MATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
    TITLE = re.compile(r"^# +(.+?)\s*$", re.MULTILINE)
    ITEM = re.compile(r"^\s+-\s*(.*?)\s*$")
    PAIR = re.compile(r"^([A-Za-z][\w-]*)\s*:\s*(.*?)\s*$")
    QUOTED = re.compile(r"""^(["'])(.*)\1$""")

    def __init__(self, text: str) -> None:
        self.text = text
        match = self.FRONT_MATTER.match(text)
        self.meta: dict[str, Any] = self._parse(match[1]) if match else {}
        self.body = text[match.end() :] if match else text

    def _unquote(self, value: str) -> str:
        return self.QUOTED.sub(r"\2", value.strip())

    def _parse(self, block: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        current: str | None = None
        for line in block.splitlines():
            item = self.ITEM.match(line)
            if item and current is not None:
                if isinstance(result.setdefault(current, []), list):
                    result[current].append(self._unquote(item[1]))
                continue
            pair = self.PAIR.match(line)
            if not pair:
                current = None
                continue
            current, value = pair[1], pair[2]
            if value.startswith("[") and value.endswith("]"):
                result[current] = [self._unquote(v) for v in value[1:-1].split(",") if v.strip()]
            elif value:
                result[current] = self._unquote(value)
        return result

    @property
    def title(self) -> str | None:
        """The first `# ` heading of the body, or None."""
        found = self.TITLE.search(self.body)
        return found[1] if found else None

    def text_value(self, name: str) -> str | None:
        """A front matter value that is a single string, else None."""
        value = self.meta.get(name)
        return value if isinstance(value, str) else None

    def number(self, name: str) -> int | float | None:
        """A front matter value read as a number (`2` → 2, `1.5` → 1.5), else None."""
        try:
            value = float(self.meta[name])
        except (KeyError, TypeError, ValueError):
            return None
        return int(value) if value == int(value) else value

    def keys(self, name: str) -> list[str]:
        """A list of keys: a YAML list, or one string with keys separated by commas or spaces."""
        value = self.meta.get(name)
        if isinstance(value, list):
            return [v for v in value if v]
        if isinstance(value, str):
            return [v for v in re.split(r"[,\s]+", value) if v]
        return []


class TicketKey:
    """A ticket key with its natural sort order (`T-2` before `T-10`)."""

    def __init__(self, key: str) -> None:
        self.key = key

    def sort_key(self) -> list[tuple[int, int, str]]:
        return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", self.key) if part]
