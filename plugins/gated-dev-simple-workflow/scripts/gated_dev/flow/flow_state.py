"""State of one flow (a Jira parent, a set of GitHub issues or of ticket files): a JSON file in the git common dir, with a lock."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.git_common_dir import GitCommonDir
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.process_runner import ProcessRunner

Clock = Callable[[], datetime]


class FlowState:
    """`<git-common-dir>/gated-dev/flow/<PARENT>.json`, shared by every worktree.

    `file_stem` replaces `<PARENT>` in the file names when the flow's name is not safe there (a GitHub label or milestone).

    `tickets` maps a key to `{status, summary, reason, launchedAt, worktree, mode (heavy, medium, light or None), stage, prUrl, relaunches,
    staleWarnedAt}` (skipped tickets: `{status, reason, at}`); `picks` keeps the last MAX_PICKS decisions.
    """

    VERSION = 1
    MAX_PICKS = 50
    STATUSES = frozenset(("launched", "merged", "aborted", "skipped"))

    _default_now = staticmethod(LockedStateFile._default_now)
    _default_is_alive = staticmethod(LockedStateFile._default_is_alive)
    iso = staticmethod(LockedStateFile.iso)

    @staticmethod
    def flow_dir(*, root: str | Path, run: ProcessRunner.Run = ProcessRunner.default_run) -> Path:
        """`<git common dir>/gated-dev/flow` of the repository at `root`."""
        return GitCommonDir(root, run, FlowError).join("gated-dev", "flow")

    def __init__(
        self,
        *,
        directory: str | Path,
        parent: str,
        now: Clock = _default_now,
        is_alive: Callable[[int], bool] = _default_is_alive,
        max_runs: int = 1,
        file_stem: str | None = None,
    ) -> None:
        self.directory = Path(directory)
        self.parent = parent
        self.file_stem = file_stem or parent
        self.now = now
        self.is_alive = is_alive
        self.max = max_runs
        self.started_at = self.iso(now())
        self.updated_at = self.started_at
        self.tickets: dict[str, dict] = {}
        self.picks: list[dict] = []
        self._file = LockedStateFile(
            self.path,
            lock_path=self.lock_path,
            error=FlowError,
            busy=f"{parent.replace('{', '{{').replace('}', '}}')}: another /ticket-flow driver is running (pid {{pid}}, {{lock}})",
            is_alive=lambda pid: self.is_alive(pid),  # looked up at call time: callers replace `is_alive`
            label=parent,
        )

    @property
    def path(self) -> Path:
        return self.directory / f"{self.file_stem}.json"

    @property
    def lock_path(self) -> Path:
        return self.directory / f"{self.file_stem}.lock"

    def exists(self) -> bool:
        return self.path.exists()

    def load(self) -> bool:
        """Reads the file when there is one. Returns False for a new flow; raises on unreadable content."""
        raw = self._file.read()
        if raw is None:
            return False
        if not isinstance(raw, dict) or raw.get("version") != self.VERSION or raw.get("parent") != self.parent:
            raise FlowError(f"{self.path} is not a version {self.VERSION} flow state of {self.parent}")
        tickets, picks = raw.get("tickets", {}), raw.get("picks", [])
        if not isinstance(tickets, dict) or not isinstance(picks, list) or not isinstance(raw.get("max", 1), int):
            raise FlowError(f"{self.path} has invalid tickets, picks or max")
        for key, ticket in tickets.items():
            if not isinstance(ticket, dict) or ticket.get("status") not in self.STATUSES:
                raise FlowError(f"{self.path}: ticket {key} has no valid status")
        self.started_at = raw.get("startedAt") or self.started_at
        self.updated_at = raw.get("updatedAt") or self.updated_at
        self.max = raw.get("max", 1)
        self.tickets = tickets
        self.picks = picks[-self.MAX_PICKS :]
        return True

    def to_dict(self) -> dict:
        return {
            "version": self.VERSION,
            "parent": self.parent,
            "startedAt": self.started_at,
            "updatedAt": self.updated_at,
            "max": self.max,
            "tickets": self.tickets,
            "picks": self.picks[-self.MAX_PICKS :],
        }

    def save(self) -> None:
        """Atomic write (temp file + rename); sets `updatedAt`."""
        self.updated_at = self.iso(self.now())
        self._file.write(self.to_dict())

    # --- lock -----------------------------------------------------------------

    def acquire(self, pid: int | None = None) -> None:
        """Takes the lock file (pid inside). A lock of a dead pid is replaced; a live one raises."""
        self._file.acquire(pid)

    def release(self) -> None:
        """Removes the lock when this object holds it."""
        self._file.release()

    @contextmanager
    def transaction(self) -> Iterator[bool]:
        """Holds the lock while the caller loads, changes and saves; yields whether a file was loaded."""
        self.acquire()
        try:
            yield self.load()
        finally:
            self.release()

    def _lock_holder(self) -> int | None:
        return self._file.lock_holder()

    # --- changes --------------------------------------------------------------

    def record_pick(self, *, key: str | None, reason: str) -> None:
        """Appends a decision (`key` None: nothing ready); only the last MAX_PICKS stay."""
        self.picks = [*self.picks, {"at": self.iso(self.now()), "key": key, "reason": reason}][-self.MAX_PICKS :]

    def add_launched(self, key: str, *, summary: str, reason: str, worktree: str | None = None, mode: str | None = None) -> dict:
        ticket: dict[str, Any] = {
            "status": "launched",
            "summary": summary,
            "reason": reason,
            "launchedAt": self.iso(self.now()),
            "worktree": worktree,
            "mode": mode,
            "stage": None,
            "prUrl": None,
            "relaunches": 0,
            "staleWarnedAt": None,
        }
        self.tickets[key] = ticket
        return ticket

    def skip(self, key: str, reason: str = "") -> None:
        """Marks a ticket skipped; a running one is only marked, its session is not touched."""
        self.tickets[key] = {**self.tickets.get(key, {}), "status": "skipped", "reason": reason, "at": self.iso(self.now())}

    def retry(self, key: str) -> bool:
        """Forgets a skipped or aborted ticket so it can be picked again. False for any other state."""
        if self.tickets.get(key, {}).get("status") not in ("skipped", "aborted"):
            return False
        del self.tickets[key]
        return True
