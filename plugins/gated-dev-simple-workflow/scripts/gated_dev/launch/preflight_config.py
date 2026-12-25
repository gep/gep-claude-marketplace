"""The `flow.preflight` key of the project config."""

from pathlib import Path
from typing import Any, ClassVar

from gated_dev.launch.check_name import CheckName
from gated_dev.launch_error import LaunchError


class PreflightConfig:
    """`raw`, the `flow.preflight` value of the config file at `file`, checked and filled with the defaults."""

    DEFAULTS: ClassVar[dict[str, Any]] = {"mode": "checks", "timeoutSeconds": 30, "parallel": 3, "checks": []}
    MODES = ("off", "checks", "full")
    # The names of the checks the plugin itself lists; a declared check cannot take one.
    BUILT_IN = ("GitHub CLI login", "fetch origin", "push access to origin")
    CHECK_KEYS = ("name", "command", "fix")

    def __init__(self, raw: Any, file: Path) -> None:
        self.raw = raw
        self.file = file

    def checked(self) -> dict[str, Any]:
        """The four keys, as new objects; raises `LaunchError` on invalid content. A missing key or `None` means the default.

        Each check is `{name, command, fix}`; `command` and `fix` are not parsed.
        """
        raw = {} if self.raw is None else self.raw
        if not isinstance(raw, dict):
            raise self._error(" must be an object")
        for key in raw:
            if key not in self.DEFAULTS:
                raise self._error(f' has unknown key "{key}"')
        settings = {key: default if raw.get(key) is None else raw[key] for key, default in self.DEFAULTS.items()}
        if settings["mode"] not in self.MODES:
            raise self._error(f".mode must be one of {', '.join(self.MODES)}")
        timeout = settings["timeoutSeconds"]
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not 1 <= timeout <= 600:
            raise self._error(".timeoutSeconds must be an integer from 1 to 600")
        parallel = settings["parallel"]
        if not isinstance(parallel, int) or isinstance(parallel, bool) or not 1 <= parallel <= 10:
            raise self._error(".parallel must be an integer from 1 to 10")
        settings["checks"] = self._checks(settings["checks"])
        return settings

    def _checks(self, raw: Any) -> list[dict[str, str | None]]:
        if not isinstance(raw, list):
            raise self._error(".checks must be a list of objects")
        taken = {CheckName(name).folded for name in self.BUILT_IN}
        checks = []
        for index, entry in enumerate(raw):
            where = f".checks[{index}]"
            if not isinstance(entry, dict):
                raise self._error(".checks must be a list of objects")
            for key in entry:
                if key not in self.CHECK_KEYS:
                    raise self._error(f'{where} has unknown key "{key}"')
            check = {key: entry.get(key) for key in self.CHECK_KEYS}
            for key in ("name", "command"):
                if not self._is_single_line(check[key]):
                    raise self._error(f"{where}.{key} must be a non-empty single line")
            if check["fix"] is not None and not isinstance(check["fix"], str):
                raise self._error(f"{where}.fix must be a string")
            name = CheckName(check["name"]).folded
            if name in taken:
                raise self._error(f'{where}.name "{check["name"]}" is taken by a built-in or an earlier check')
            taken.add(name)
            checks.append(check)
        return checks

    def _is_single_line(self, value: Any) -> bool:
        """A non-blank string of printable characters and tabs: no line separator, control or format character (such as a zero-width space)."""
        return isinstance(value, str) and value.strip() != "" and value.replace("\t", " ").isprintable()

    def _error(self, rest: str) -> LaunchError:
        return LaunchError(f"{self.file}: flow.preflight{rest}")
