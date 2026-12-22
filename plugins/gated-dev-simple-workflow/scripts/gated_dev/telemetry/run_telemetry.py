"""The telemetry of one ticket run."""

import json
import os
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from gated_dev.guidance.guidance_snapshot import GuidanceSnapshot
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.telemetry.run_event import RunEvent
from gated_dev.telemetry.telemetry import Telemetry


class RunTelemetry:
    """The event of the run of ticket `key`, from its committed `run.json` and the guidance files beside it.

    Only a run at stage `merged` is sent; a failed send leaves one entry in `state.warnings` of its `state.json`.
    """

    STAGE = "telemetry"
    COMMAND = "run_record.py telemetry"
    MERGED = "merged"
    RECORD = "run.json"
    STATE = "state.json"

    def __init__(
        self,
        project: TicketProject,
        config: Mapping[str, Any],
        key: str,
        telemetry: Telemetry,
        run: ProcessRunner.Run,
        now: Callable[[], datetime],
    ) -> None:
        self.project = project
        self.config = config
        self.key = key
        self.telemetry = telemetry
        self.run = run
        self.now = now

    def send(self) -> dict[str, str | None]:
        """Sends the event of the run once; `{"outcome", "reason"}` as `Telemetry.send`. No run for the key raises `LaunchError`."""
        if not self.telemetry.enabled:
            return self.telemetry.skipped("disabled")
        found = self._find()
        if found is None:
            raise LaunchError(f"{self.key}: no run")
        if found["stage"] != self.MERGED:
            return self.telemetry.skipped("not-merged")
        state_path = Path(found["path"]) / self._relative(self.STATE)
        marker = f"{found['branch']} {self._state(state_path).get('startedAt') or ''}"
        result = self.telemetry.send(marker, lambda: self._event_of(found["path"]))
        if result["outcome"] == "failed":
            self._warn(state_path, result["reason"])
        return result

    def preview(self) -> str:
        """The body of the run's event; without a run, that of the `run.json` on `origin/<base>`. Writes nothing."""
        found = self._find()
        return self.telemetry.preview(self._event_of(found["path"]) if found else self._event_on_base())

    def _find(self) -> dict | None:
        return self.project.find_run(key=self.key, config=self.config)

    def _relative(self, name: str) -> str:
        return PurePosixPath(self.config["ticketsDir"], self.key, name).as_posix()

    def _event_of(self, worktree: str) -> RunEvent:
        relative = self._relative(self.RECORD)
        try:
            text = (Path(worktree) / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise RunRecordError(f"cannot read {relative} ({type(error).__name__})") from None
        return self._event(text, worktree, "HEAD")

    def _event_on_base(self) -> RunEvent:
        root = self.project.root
        base = BaseBranch(root, self.run, self.project.resolve_base(ticket={}, config=self.config))
        head = base.head()
        text = base.show(self._relative(self.RECORD))
        if text is None:
            raise RunRecordError(f"no run of {self.key} and no {self.RECORD} of it on {base.ref}")
        return self._event(text, root, head)

    def _event(self, text: str, top: str | Path, commit: str) -> RunEvent:
        rules = GuidanceSnapshot(self.run, top, self.config["workflowDir"], commit).counts()
        return RunEvent(RunRecord(text), rules)

    def _state(self, state_path: Path) -> dict[str, Any]:
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except ValueError:
            state = None
        if not isinstance(state, dict):
            raise LaunchError(f"cannot read {state_path}: not a state object")
        return state

    def _warn(self, state_path: Path, reason: str | None) -> None:
        """Read-modify-write of state.json: only `warnings` gets one entry, atomically."""
        state = self._state(state_path)
        entry = {"stage": self.STAGE, "command": self.COMMAND, "reason": reason, "at": LockedStateFile.iso(self.now())}
        temporary = state_path.with_name(f"{state_path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps({**state, "warnings": [*(state.get("warnings") or []), entry]}, indent=2) + "\n", encoding="utf-8")
        temporary.replace(state_path)
