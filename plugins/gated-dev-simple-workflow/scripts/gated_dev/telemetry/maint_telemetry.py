"""The telemetry of one maintenance session."""

import json
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.guidance.guidance_snapshot import GuidanceSnapshot
from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gated_dev.process_runner import ProcessRunner
from gated_dev.telemetry.maint_event import MaintEvent
from gated_dev.telemetry.telemetry import Telemetry
from gated_dev.telemetry.telemetry_values import TelemetryValues


class MaintTelemetry:
    """The event of the session of `kind` that runs in the worktree of `cwd` on `branch`, sent when the session closes.

    `base_commit` is the commit the session started from and `corpus` the file `maint.py corpus` wrote for it. A delivered
    run is read from the commits of the worktree (its log entry, files and guidance rules); any other outcome counts no
    change. Only reads the repository, the log and the maintenance state.
    """

    def __init__(
        self,
        *,
        telemetry: Telemetry,
        run: ProcessRunner.Run,
        cwd: str,
        branch: str,
        config: Mapping[str, Any],
        kind: str,
        outcome: str,
        delivery: str | None,
        corpus: str,
        base_commit: str,
        state: MaintState,
        plugin_json: Path,
        now: Callable[[], datetime],
        kinds: MaintKinds,
    ) -> None:
        self.telemetry = telemetry
        self.run = run
        self.cwd = cwd
        self.branch = branch
        self.config = config
        self.kind = kind
        self.outcome = outcome
        self.delivery = delivery
        self.corpus = corpus
        self.base_commit = base_commit
        self.state = state
        self.plugin_json = plugin_json
        self.now = now
        self.kinds = kinds

    def send(self) -> dict[str, str | None]:
        """Sends the event of the session once; `{"outcome", "reason"}` as `Telemetry.send`.

        Outside a `maint/<kind>-*` worktree, or with an unknown base commit, raises `MaintError`.
        """
        if not self.telemetry.enabled:
            return self.telemetry.skipped("disabled")
        top = self._git(self.cwd, "rev-parse", "--show-toplevel").strip()
        if not self.branch.startswith(f"maint/{self.kind}-"):
            raise MaintError(
                f"telemetry is sent only from a maintenance worktree (branch maint/{self.kind}-*), this one is on {self.branch or 'no branch'}"
            )
        try:
            commit = self._git(top, "rev-parse", "--verify", "--quiet", f"{self.base_commit}^{{commit}}").strip()
        except LaunchError:
            raise MaintError(f"unknown commit {self.base_commit!r}") from None
        return self.telemetry.send(f"{self.branch} {commit}", lambda: self._event(top, commit))

    def _event(self, top: str, commit: str) -> MaintEvent:
        base = self._snapshot(top, commit)
        if self.outcome == MaintEvent.DELIVERED:
            entry = self._entry(top, commit)
            guidance = self._snapshot(top, "HEAD")
            changed_files = len(entry["changed"]) if "changed" in entry else self._changed_files(top, commit)
        else:
            entry, guidance, changed_files = {}, base, 0
        return MaintEvent(
            plugin_version=self._plugin_version(),
            kind=self.kind,
            outcome=self.outcome,
            delivery=self.delivery,
            window_tickets=len(entry["tickets"]) if "tickets" in entry else self._corpus_tickets(),
            seconds=self._seconds(),
            rules=guidance.counts(),
            changed_files=changed_files,
            rule_changes=guidance.changes_since(base),
            model=self.config["models"][self.kinds.model_key(self.kind)],
        )

    def _snapshot(self, top: str, commit: str) -> GuidanceSnapshot:
        return GuidanceSnapshot(self.run, top, self.config["workflowDir"], commit)

    def _entry(self, top: str, commit: str) -> dict[str, Any]:
        """The log entry of this run: the newest one of HEAD that the log of the base commit lacks."""
        known = self._log(top, commit).entries(self.kind)
        for entry in reversed(self._log(top, "HEAD").entries(self.kind)):
            if entry not in known:
                return entry
        raise MaintError(f"HEAD has no log entry of this {self.kind} session")

    def _log(self, top: str, commit: str) -> MaintLog:
        path = f"{self.config['workflowDir'].strip('/')}/{MaintLog.RELATIVE_PATH}"
        present = self._git(top, "ls-tree", "--name-only", commit, "--", path).strip()
        text = self._git(top, "show", f"{commit}:{path}") if present else None
        return MaintLog(text, source=f"{commit[:12]}:{path}", kinds=self.kinds)

    def _changed_files(self, top: str, commit: str) -> int:
        return len([name for name in self._git(top, "diff", "--name-only", "-z", commit, "HEAD").split("\0") if name])

    def _corpus_tickets(self) -> int:
        try:
            tickets = json.loads((Path(self.cwd) / self.corpus).read_text(encoding="utf-8"))["tickets"]
        except (ValueError, KeyError, TypeError):
            tickets = None
        if not isinstance(tickets, list):
            raise MaintError("the corpus file has no list of tickets")
        return len(tickets)

    def _seconds(self) -> int | None:
        """The time since the recorded launch of this branch; None without one (a headless run)."""
        self.state.load()
        launch = self.state.kind(self.kind)["launch"]
        if not launch or launch["branch"] != self.branch:
            return None
        return TelemetryValues().seconds(launch["launchedAt"], self.now())

    def _plugin_version(self) -> str:
        try:
            return json.loads(self.plugin_json.read_text(encoding="utf-8"))["version"]
        except (ValueError, KeyError, TypeError):
            raise MaintError("cannot read the plugin version") from None

    def _git(self, top: str, *argv: str) -> str:
        return str(self.run("git", ["-C", top, *argv]).stdout)
