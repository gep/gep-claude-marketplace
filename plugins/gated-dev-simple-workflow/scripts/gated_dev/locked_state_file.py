"""A JSON state file with an atomic write and a pid lock, shared by the flow and the maintenance state."""

import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class LockedStateFile:
    """`path` (JSON) and `lock_path` (the pid of the holder) in one directory.

    `error` is the exception type every failure raises (`FlowError`, `MaintError`); `busy` is the message of a refused lock, a
    format string with `{pid}` and `{lock}`; `label` prefixes the message of a lock that cannot be taken at all.
    """

    def __init__(
        self,
        path: Path,
        *,
        lock_path: Path,
        error: type[Exception],
        busy: str,
        is_alive: Callable[[int], bool] | None = None,
        label: str = "",
    ) -> None:
        self.path = Path(path)
        self.lock_path = Path(lock_path)
        self.error = error
        self.busy = busy
        self.is_alive = is_alive if is_alive is not None else self._default_is_alive
        self.label = label
        self._locked_pid: int | None = None

    @staticmethod
    def _default_now() -> datetime:
        return datetime.now(UTC)

    @staticmethod
    def _default_is_alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True  # exists, owned by another user
        return True

    @staticmethod
    def iso(moment: datetime) -> str:
        """ISO 8601 UTC with seconds and `Z`."""
        return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")

    def read(self) -> Any | None:
        """The parsed JSON, or None when the file is missing; raises `error` on unreadable content."""
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            raise self.error(f"cannot read {self.path}: {error}") from error

    def write(self, data: Mapping[str, Any]) -> None:
        """Atomic write (temp file + rename)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as error:
            raise self.error(f"cannot write {self.path}: {error}") from error

    def acquire(self, pid: int | None = None) -> None:
        """Takes the lock file (pid inside). A lock of a dead pid is replaced; a live one raises."""
        pid = pid if pid is not None else os.getpid()
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                holder = self.lock_holder()
                if holder is not None and self.is_alive(holder):
                    raise self.error(self.busy.format(pid=holder, lock=self.lock_path)) from None
                self.lock_path.unlink(missing_ok=True)  # stale: the pid is gone or the file is garbage
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(f"{pid}\n")
            self._locked_pid = pid
            return
        prefix = f"{self.label}: " if self.label else ""
        raise self.error(f"{prefix}cannot take the lock {self.lock_path}")

    def release(self) -> None:
        """Removes the lock when this object holds it."""
        if self._locked_pid is not None and self.lock_holder() == self._locked_pid:
            self.lock_path.unlink(missing_ok=True)
        self._locked_pid = None

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Holds the lock for the body of the `with`."""
        self.acquire()
        try:
            yield
        finally:
            self.release()

    def lock_holder(self) -> int | None:
        """The pid in the lock file, or None when there is none or it is garbage."""
        try:
            return int(self.lock_path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return None
