"""The kinds of maintenance session and the settings of each."""

from collections.abc import Mapping
from copy import deepcopy
from typing import Any, ClassVar

from gated_dev.maint.maint_error import MaintError


class MaintKinds:
    """The one place that lists the maintenance kinds: config key, log key, model key, session command and defaults.

    A kind is named by its CLI name (`retro`, `claude-md`, `bootstrap`); its config key and log key are the camel-case names
    (`claudeMd`). `id` says how a session of the kind is numbered: `number` (the next number of the log) or `date` (the UTC
    date). A `once` kind runs once per project: it is due while the committed log has no entry of it, has no interval and no
    ticket window, and has no `enabled` setting.
    """

    TABLE: ClassVar[dict[str, dict[str, Any]]] = {
        "retro": {
            "configKey": "retro",
            "logKey": "retro",
            "modelKey": "retro",
            "command": "/ticket-retro",
            "id": "number",
            "defaults": {"enabled": True, "every": 10, "firstAfter": 3, "autoApply": True, "outcomeDays": 14},
        },
        "claude-md": {
            "configKey": "claudeMd",
            "logKey": "claudeMd",
            "modelKey": "claudeMd",
            "command": "/claude-md-review",
            "id": "date",
            "defaults": {"enabled": True, "everyDays": 7, "delivery": "pr", "files": None},
        },
        "bootstrap": {
            "configKey": "bootstrap",
            "logKey": "bootstrap",
            "modelKey": "bootstrap",
            "command": "/ticket-init",
            "id": "date",
            "once": True,
            "defaults": {"prs": 30},
        },
    }
    MODEL_DEFAULTS: ClassVar[dict[str, str]] = {"retro": "opus", "claudeMd": "sonnet", "bootstrap": "opus"}

    def __init__(self, table: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        self.table = {kind: dict(spec) for kind, spec in (table if table is not None else self.TABLE).items()}

    def names(self) -> tuple[str, ...]:
        """The kind names, in table order."""
        return tuple(self.table)

    def spec(self, kind: str) -> dict[str, Any]:
        """The table entry of `kind`; raises for an unknown kind."""
        if kind not in self.table:
            names = self.names()
            listed = f"{', '.join(names[:-1])} or {names[-1]}" if len(names) > 1 else ", ".join(names)
            raise MaintError(f"unknown kind {kind!r}; use {listed}")
        return self.table[kind]

    def config_key(self, kind: str) -> str:
        return self.spec(kind)["configKey"]

    def log_key(self, kind: str) -> str:
        return self.spec(kind)["logKey"]

    def model_key(self, kind: str) -> str:
        return self.spec(kind)["modelKey"]

    def command(self, kind: str) -> str:
        return self.spec(kind)["command"]

    def settings(self, kind: str, config: Mapping[str, Any]) -> dict[str, Any]:
        """The settings of `kind` from a read config: its normalised section, the defaults where the section is missing."""
        spec = self.spec(kind)
        return {**deepcopy(spec["defaults"]), **deepcopy(dict(config.get(spec["configKey"]) or {}))}
