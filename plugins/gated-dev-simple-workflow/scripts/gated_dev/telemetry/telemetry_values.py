"""The value rules of telemetry: what a field may hold, whatever the record says."""

import re
from collections.abc import Iterable, Mapping
from datetime import datetime


class TelemetryValues:
    """Reduces a value to one that identifies nobody: a known word, a count, a public model name, a version or a duration.

    Anything else becomes None (`other` for a model), so free text never passes, not even in a field meant for a known word.
    """

    OTHER = "other"
    MODEL_ALIASES = ("opus", "sonnet", "haiku")
    MODEL_ID = re.compile(r"claude-(opus|sonnet|haiku|fable)(-[0-9]+)+")
    VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")

    def choice(self, value: object, allowed: Iterable[str]) -> str | None:
        """`value` when it is one of the `allowed` words, else None."""
        return value if isinstance(value, str) and value in tuple(allowed) else None

    def count(self, value: object) -> int | None:
        """`value` when it is a non-negative integer (a boolean is none), else None."""
        return value if type(value) is int and value >= 0 else None

    def counts(self, values: Mapping[str, object], names: Iterable[str]) -> dict[str, int | None]:
        """The count of each of `names`; every other key of `values` is dropped."""
        return {name: self.count(values.get(name)) for name in names}

    def model(self, value: object) -> str | None:
        """A public model name as it is, any other value as `other`; None stays None."""
        if value is None:
            return None
        if isinstance(value, str) and (value in self.MODEL_ALIASES or self.MODEL_ID.fullmatch(value)):
            return value
        return self.OTHER

    def version(self, value: object) -> str | None:
        """A plain `X.Y.Z` version, else None."""
        return value if isinstance(value, str) and self.VERSION.fullmatch(value) else None

    def seconds(self, start: str | datetime | None, end: str | datetime | None) -> int | None:
        """The whole seconds from `start` to `end`; None when one is missing or no time with a zone, or when it is negative."""
        first, last = self._time(start), self._time(end)
        if first is None or last is None or last < first:
            return None
        return int((last - first).total_seconds())

    def _time(self, value: str | datetime | None) -> datetime | None:
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                return None
        return value if isinstance(value, datetime) and value.tzinfo is not None else None
