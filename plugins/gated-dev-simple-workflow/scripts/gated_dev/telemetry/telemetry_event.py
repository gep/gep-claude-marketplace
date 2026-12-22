"""The base of the telemetry events: a closed list of fields and the body a collector gets."""

from typing import Any, ClassVar

from gated_dev.telemetry.telemetry_error import TelemetryError


class TelemetryEvent:
    """An event with the name `NAME` whose properties are only those listed in `FIELDS`.

    `FIELDS` holds the dotted path of every value (`raises.from`, `guidanceRules.spec`); a list adds no segment. An empty
    list, an empty object or null may also stand where fields would begin (`raises`, `stages.tokens`). A subclass builds
    `properties()` and restricts every value (`TelemetryValues`); `body()` refuses anything outside the list.
    """

    NAME: ClassVar[str] = ""
    FIELDS: ClassVar[tuple[str, ...]] = ()

    def properties(self) -> dict[str, Any]:
        raise NotImplementedError

    def body(self, api_key: str | None, install_id: str | None) -> dict[str, Any]:
        """The PostHog-compatible body; `$process_person_profile: false` keeps the event anonymous there."""
        properties = self.properties()
        self._check(properties, "")
        return {
            "api_key": api_key,
            "event": self.NAME,
            "distinct_id": install_id,
            "properties": {**properties, "$process_person_profile": False},
        }

    def _check(self, value: object, path: str) -> None:
        """Raises `TelemetryError` for a path outside `FIELDS`. The text does not name the path: a key can hold data too."""
        if isinstance(value, dict) and value:
            for key, item in value.items():
                if not isinstance(key, str) or "." in key:
                    self._refuse()
                self._check(item, f"{path}.{key}" if path else key)
        elif isinstance(value, (list, tuple)) and value:
            for item in value:
                self._check(item, path)
        elif path not in self.FIELDS:
            empty = value is None or isinstance(value, (dict, list, tuple))
            if not (empty and any(field.startswith(f"{path}.") for field in self.FIELDS)):
                self._refuse()

    def _refuse(self) -> None:
        raise TelemetryError(f"a property of {self.NAME} is not in its list of allowed fields")
