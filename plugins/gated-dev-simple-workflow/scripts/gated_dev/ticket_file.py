"""Reading a `ticket.md`: front matter, title, key lists and key order. Plain functions, shared by the launcher and the flow."""

import re
from typing import Any

FRONT_MATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
TITLE = re.compile(r"^# +(.+?)\s*$", re.MULTILINE)


def unquote(value: str) -> str:
    """`"x"` or `'x'` → `x`; surrounding spaces removed."""
    return re.sub(r"""^(["'])(.*)\1$""", r"\2", value.strip())


def parse_front_matter(block: str) -> dict[str, Any]:
    """Simple YAML: `key: value`, `key: [a, b]` and `key:` followed by `- item` lines."""
    result: dict[str, Any] = {}
    current: str | None = None
    for line in block.splitlines():
        item = re.match(r"^\s+-\s*(.*?)\s*$", line)
        if item and current is not None:
            if isinstance(result.setdefault(current, []), list):
                result[current].append(unquote(item[1]))
            continue
        pair = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*?)\s*$", line)
        if not pair:
            current = None
            continue
        current, value = pair[1], pair[2]
        if value.startswith("[") and value.endswith("]"):
            result[current] = [unquote(v) for v in value[1:-1].split(",") if v.strip()]
        elif value:
            result[current] = unquote(value)
    return result


def split(text: str) -> tuple[dict[str, Any], str]:
    """`(front matter, body)` of a ticket file; `{}` and the whole text when it has no front matter."""
    match = FRONT_MATTER.match(text)
    if not match:
        return {}, text
    return parse_front_matter(match[1]), text[match.end() :]


def title(body: str) -> str | None:
    """The first `# ` heading, or None."""
    found = TITLE.search(body)
    return found[1] if found else None


def key_list(value: Any) -> list[str]:
    """A list of keys: a YAML list, or one string with keys separated by commas or spaces."""
    if isinstance(value, list):
        return [v for v in value if v]
    if isinstance(value, str):
        return [v for v in re.split(r"[,\s]+", value) if v]
    return []


def natural_order(key: str) -> list[tuple[int, int, str]]:
    """Sort key that puts `T-2` before `T-10`."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", key) if part]
