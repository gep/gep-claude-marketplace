"""State of one flow (a Jira parent, a set of GitHub issues or of ticket files): a JSON file in the git common dir, with a lock."""

from collections.abc import Callable, Iterator, Sequence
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

    `seen` maps a key to `{at, by ("reported" or "passed"), reason}`: ready tickets that were already reported or passed over, so they
    do not wake the flow again; the pick does not read it. `idle_reported` (`idleReported`) is False while a change to "nothing
    running or in review" may still have to be reported.

    `preflight` (`preflight.checks` in the file) is the last recorded preflight pass: `{name, ok, exitCode (None for a timeout
    or a denied call), at}` per check, no output.

    For the requirements pass: `run_last` (`runLast`) maps a key to the time it was put behind every other ready ticket;
    `dependencies` maps a key to `{other: {at, reason}}`, the dependencies the developer accepted; `requirements` is `{}` or has
    `at`, `tickets` (key → `{title, blockedBy, hash, eligible, done}`, the last listing) and `failed` (key → `{hash, reason, at}`).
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
        self.seen: dict[str, dict] = {}
        self.idle_reported = True
        self.preflight: list[dict] = []
        self.run_last: dict[str, str] = {}
        self.dependencies: dict[str, dict[str, dict]] = {}
        self.requirements: dict = {}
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
        seen = raw.get("seen", {})
        if not isinstance(seen, dict) or not all(isinstance(entry, dict) for entry in seen.values()):
            raise FlowError(f"{self.path} has an invalid seen")
        # a file of an earlier version: a running ticket means idleness is still to be reported
        idle_reported = raw.get("idleReported", all(ticket["status"] != "launched" for ticket in tickets.values()))
        if not isinstance(idle_reported, bool):
            raise FlowError(f"{self.path} has an invalid idleReported")
        preflight = raw.get("preflight", {})
        checks = preflight.get("checks", []) if isinstance(preflight, dict) else None
        if not isinstance(checks, list) or not all(isinstance(entry, dict) for entry in checks):
            raise FlowError(f"{self.path} has an invalid preflight")
        run_last = raw.get("runLast", {})
        if not isinstance(run_last, dict) or not all(isinstance(at, str) for at in run_last.values()):
            raise FlowError(f"{self.path} has an invalid runLast")
        dependencies = raw.get("dependencies", {})
        if not self._are_dependencies(dependencies):
            raise FlowError(f"{self.path} has an invalid dependencies")
        requirements = raw.get("requirements", {})
        if not self._are_requirements(requirements):
            raise FlowError(f"{self.path} has an invalid requirements")
        self.started_at = raw.get("startedAt") or self.started_at
        self.updated_at = raw.get("updatedAt") or self.updated_at
        self.max = raw.get("max", 1)
        self.tickets = tickets
        self.picks = picks[-self.MAX_PICKS :]
        self.seen = seen
        self.idle_reported = idle_reported
        self.preflight = checks
        self.run_last = run_last
        self.dependencies = dependencies
        self.requirements = requirements
        return True

    def _are_dependencies(self, value: Any) -> bool:
        return isinstance(value, dict) and all(
            isinstance(edges, dict) and all(isinstance(edge, dict) for edge in edges.values()) for edges in value.values()
        )

    def _are_requirements(self, value: Any) -> bool:
        if not isinstance(value, dict) or not isinstance(value.get("at", ""), str):
            return False
        for part in (value.get("tickets", {}), value.get("failed", {})):
            if not isinstance(part, dict) or not all(isinstance(entry, dict) for entry in part.values()):
                return False
        return all(self._is_listed_ticket(entry) for entry in value.get("tickets", {}).values())

    def _is_listed_ticket(self, entry: dict) -> bool:
        keys = entry.get("blockedBy")
        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
            return False
        flags = (entry.get("eligible"), entry.get("done"))
        return "title" in entry and isinstance(entry.get("hash"), str) and all(isinstance(flag, bool) for flag in flags)

    def to_dict(self) -> dict:
        return {
            "version": self.VERSION,
            "parent": self.parent,
            "startedAt": self.started_at,
            "updatedAt": self.updated_at,
            "max": self.max,
            "tickets": self.tickets,
            "seen": self.seen,
            "idleReported": self.idle_reported,
            "preflight": {"checks": self.preflight},
            "runLast": self.run_last,
            "dependencies": self.dependencies,
            "requirements": self.requirements,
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

    def record_preflight(self, results: Sequence[tuple[str, int | None]]) -> None:
        """Replaces the stored preflight pass with `(name, exit code)` per check; None (timed out or denied) is not ok."""
        at = self.iso(self.now())
        self.preflight = [{"name": name, "ok": code == 0, "exitCode": code, "at": at} for name, code in results]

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
        self.idle_reported = False
        return ticket

    def skip(self, key: str, reason: str = "") -> None:
        """Marks a ticket skipped; a running one is only marked, its session is not touched."""
        self.tickets[key] = {**self.tickets.get(key, {}), "status": "skipped", "reason": reason, "at": self.iso(self.now())}

    def mark_seen(self, key: str, *, by: str, reason: str = "") -> None:
        """Records that `key` was reported or passed over; a report never replaces a pass."""
        if by == "reported" and self.seen.get(key, {}).get("by") == "passed":
            return
        self.seen[key] = {"at": self.iso(self.now()), "by": by, "reason": reason}

    def retry(self, key: str) -> bool:
        """Forgets a skipped or aborted ticket, and that the key was seen, so it can be picked and reported again.

        False for a launched or merged ticket (nothing changes) and for a key the flow does not know.
        """
        if self.tickets.get(key, {}).get("status") in ("launched", "merged"):
            return False
        ticket = self.tickets.pop(key, None)
        seen = self.seen.pop(key, None)
        return ticket is not None or seen is not None
