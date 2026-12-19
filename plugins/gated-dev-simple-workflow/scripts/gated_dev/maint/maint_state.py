"""The local state of the maintenance sessions: launches and runs, shared by every worktree of the clone."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.maint_error import MaintError


class MaintState:
    """`<directory>/state.json` with the lock `<directory>/state.lock`: `{"version": 1, "updatedAt": ..., "kinds": {<kind>: {...}}}`.

    A kind has `launch` (`{launchedAt, branch, worktree, baseCommit}`), `finished` (the last run that ended, `{finishedAt,
    baseCommit, outcome}`), `covered` (the last run with outcome `delivered` or `no-change`, `{finishedAt, baseCommit}`; a
    `failed` run does not move it) and `prUrl`. A launch is running until a run finishes after it, or until it is older than
    `STALE_HOURS` (then it is stale: reported, no longer blocking).
    """

    VERSION = 1
    STALE_HOURS = 48
    OUTCOMES = ("delivered", "no-change", "failed")
    COVERING = ("delivered", "no-change")
    FIELDS = ("launch", "finished", "covered")

    def __init__(
        self,
        *,
        directory: str | Path,
        now: Callable[[], datetime] = LockedStateFile._default_now,
        is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive,
    ) -> None:
        self.directory = Path(directory)
        self.now = now
        self.is_alive = is_alive
        self.updated_at: str | None = None
        self.kinds: dict[str, dict[str, Any]] = {}
        self._file = LockedStateFile(
            self.path,
            lock_path=self.lock_path,
            error=MaintError,
            busy="another maintenance command is changing the state (pid {pid}, {lock})",
            is_alive=lambda pid: self.is_alive(pid),  # looked up at call time: callers replace `is_alive`
        )

    @property
    def path(self) -> Path:
        return self.directory / "state.json"

    @property
    def lock_path(self) -> Path:
        return self.directory / "state.lock"

    def load(self) -> bool:
        """Reads the file when there is one. Returns False when there is none; raises on unreadable or invalid content."""
        raw = self._file.read()
        if raw is None:
            return False
        if not isinstance(raw, dict) or raw.get("version") != self.VERSION or isinstance(raw.get("version"), bool):
            raise MaintError(f"{self.path} is not a version {self.VERSION} maintenance state")
        kinds = raw.get("kinds", {})
        if not isinstance(kinds, dict):
            raise MaintError(f"{self.path}: kinds must be an object")
        for name, entry in kinds.items():
            self._check_kind(name, entry)
        self.updated_at = raw.get("updatedAt")
        self.kinds = kinds
        return True

    def save(self) -> None:
        """Atomic write (temp file + rename); sets `updatedAt`."""
        self.updated_at = LockedStateFile.iso(self.now())
        self._file.write({"version": self.VERSION, "updatedAt": self.updated_at, "kinds": self.kinds})

    @contextmanager
    def transaction(self) -> Iterator[bool]:
        """Holds the lock while the caller loads, changes and saves; yields whether a file was loaded."""
        with self._file.locked():
            yield self.load()

    def kind(self, kind: str) -> dict[str, Any]:
        """The state of `kind`: `launch`, `finished`, `covered` (dicts or None) and `prUrl` (text or None)."""
        entry = self.kinds.get(kind, {})
        return {**{field: entry.get(field) for field in self.FIELDS}, "prUrl": entry.get("prUrl")}

    def record_launch(self, kind: str, *, branch: str, worktree: str, base_commit: str) -> None:
        """Marks a launch of `kind` as running now; forgets the PR of the previous run."""
        entry = self._entry(kind)
        entry["launch"] = {"launchedAt": LockedStateFile.iso(self.now()), "branch": branch, "worktree": worktree, "baseCommit": base_commit}
        entry["prUrl"] = None

    def record_finish(self, kind: str, *, outcome: str, base_commit: str) -> None:
        """Ends the running launch of `kind`; `delivered` and `no-change` also move `covered`."""
        if outcome not in self.OUTCOMES:
            raise MaintError(f"unknown outcome {outcome!r}; use delivered, no-change or failed")
        entry = self._entry(kind)
        finished_at = LockedStateFile.iso(self.now())
        entry["finished"] = {"finishedAt": finished_at, "baseCommit": base_commit, "outcome": outcome}
        if outcome in self.COVERING:
            entry["covered"] = {"finishedAt": finished_at, "baseCommit": base_commit}

    def set_pr(self, kind: str, url: str) -> None:
        """Stores the URL of the PR of the current run of `kind`."""
        self._entry(kind)["prUrl"] = url

    def running(self, kind: str) -> dict[str, Any] | None:
        """The launch of `kind` that has not finished and is younger than `STALE_HOURS`, or None."""
        launch = self._unfinished(kind)
        if launch is None or self._age(launch) >= timedelta(hours=self.STALE_HOURS):
            return None
        return launch

    def stale_launch(self, kind: str) -> dict[str, Any] | None:
        """The launch of `kind` that has not finished and is `STALE_HOURS` old or older, or None."""
        launch = self._unfinished(kind)
        if launch is None or self._age(launch) < timedelta(hours=self.STALE_HOURS):
            return None
        return launch

    def _unfinished(self, kind: str) -> dict[str, Any] | None:
        state = self.kind(kind)
        launch, finished = state["launch"], state["finished"]
        if launch is None:
            return None
        if finished is not None and self._time(finished["finishedAt"]) >= self._time(launch["launchedAt"]):
            return None
        return launch

    def _age(self, launch: dict[str, Any]) -> timedelta:
        return self.now() - self._time(launch["launchedAt"])

    def _time(self, text: str) -> datetime:
        return datetime.fromisoformat(text)

    def _entry(self, kind: str) -> dict[str, Any]:
        return self.kinds.setdefault(kind, {})

    def _check_kind(self, name: str, entry: Any) -> None:
        where = f"{self.path}: kinds.{name}"
        if not isinstance(entry, dict):
            raise MaintError(f"{where} must be an object")
        for field, required in (("launch", ("launchedAt", "branch", "worktree", "baseCommit")), ("finished", ("finishedAt", "baseCommit", "outcome")), ("covered", ("finishedAt", "baseCommit"))):
            value = entry.get(field)
            if value is None:
                continue
            if not isinstance(value, dict) or not all(isinstance(value.get(key), str) for key in required):
                raise MaintError(f"{where}.{field} must be null or an object with {', '.join(required)}")
            for key in ("launchedAt", "finishedAt"):
                if key in value:
                    try:
                        self._time(value[key])
                    except ValueError:
                        raise MaintError(f"{where}.{field}.{key} is not a time") from None
        if entry.get("prUrl") is not None and not isinstance(entry["prUrl"], str):
            raise MaintError(f"{where}.prUrl must be null or text")
