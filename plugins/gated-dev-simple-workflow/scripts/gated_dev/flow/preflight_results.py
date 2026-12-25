"""The results the driver session reports after a preflight pass."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.launch.check_name import CheckName
from gated_dev.launch.preflight_config import PreflightConfig


class PreflightResults:
    """`raw`, the `--result` values `<outcome> <name>` of one pass, read against `checks` (`PreflightChecks.list`).

    `<outcome>` is an exit code (0 to 255), `timeout` or `denied`; `<name>` is everything after the first space. The names
    must be those of `checks`, each once; otherwise `FlowError`.
    """

    FORMAT = re.compile(r"(?P<outcome>[0-9]{1,3}|timeout|denied) (?P<name>.+)")

    def __init__(self, checks: Sequence[dict], raw: Sequence[str], timeout_seconds: int) -> None:
        self.checks = checks
        self.timeout_seconds = timeout_seconds
        self.outcomes = self._outcomes(raw)

    def pairs(self) -> list[tuple[str, int | None]]:
        """`(name, exit code)` in list order, the code None for `timeout` and `denied` (`FlowState.record_preflight`)."""
        return [(check["name"], self._code(self.outcomes[check["name"]])) for check in self.checks]

    def failed(self) -> list[dict]:
        """`{name, command, fix, reason}` of each check without exit code 0, in list order."""
        reasons = {"timeout": f"timed out after {self.timeout_seconds}s", "denied": "denied"}
        failed = []
        for check in self.checks:
            outcome = self.outcomes[check["name"]]
            code = self._code(outcome)
            if code != 0:
                failed.append({**check, "reason": reasons[outcome] if code is None else f"exit code {code}"})
        return failed

    def stops(self, result: Mapping[str, Any] | None) -> list[str]:
        """The names of the failed checks that stop a ticket with the requirements result `result`.

        Without a result every one of them does. With one, a built-in check does, and a declared one that the ticket needs or
        that was declared after the ticket was read, so that nobody judged it.
        """
        failed = [check["name"] for check in self.failed()]
        if result is None:
            return failed
        judged = self._folded(result["checks"]) - self._folded(PreflightConfig.BUILT_IN) - self._folded(result["needs"])
        return [name for name in failed if CheckName(name).folded not in judged]

    def _folded(self, names: Sequence[str]) -> set[str]:
        return {CheckName(name).folded for name in names}

    def _code(self, outcome: str) -> int | None:
        return int(outcome) if outcome.isdigit() else None

    def _outcomes(self, raw: Sequence[str]) -> dict[str, str]:
        names = [check["name"] for check in self.checks]
        outcomes: dict[str, str] = {}
        for value in raw:
            found = self.FORMAT.fullmatch(value)
            if not found or (self._code(found["outcome"]) or 0) > 255:
                raise FlowError(f"--result must be '<exit code|timeout|denied> <name>' with an exit code from 0 to 255, got {value!r}")
            name = found["name"]
            if name not in names:
                raise self._mismatch(f"{name!r} is not a check")
            if name in outcomes:
                raise self._mismatch(f"{name!r} is given twice")
            outcomes[name] = found["outcome"]
        for name in names:
            if name not in outcomes:
                raise self._mismatch(f"{name!r} has no result")
        return outcomes

    def _mismatch(self, problem: str) -> FlowError:
        return FlowError(f"{problem}; one --result per check is needed, so list the checks again")
