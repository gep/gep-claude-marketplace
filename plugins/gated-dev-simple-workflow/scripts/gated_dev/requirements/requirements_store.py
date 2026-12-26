"""The files of the requirements pass, in the git common dir and never committed."""

import shutil
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from gated_dev.flow_error import FlowError
from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.requirements.requirements_result import RequirementsResult


class RequirementsStore:
    """`<flow_dir>/preflight`, shared by the flows of a clone; `flow_dir` is `FlowState.flow_dir(...)`.

    `<KEY>.json`: the result, written by the agent and stamped by `accept`. `input/<KEY>.json`: what the agent reads.
    `answers/<KEY>.json`: `RequirementsAnswers`. `scope/<stem of the flow file>.json`: the fingerprint of `RequirementsScope`.
    """

    STAMPS = ("acceptedAt", "checks")
    FOLDERS = ("input", "answers", "scope")

    def __init__(self, flow_dir: str | Path) -> None:
        self.directory = Path(flow_dir) / "preflight"

    def result_path(self, key: str) -> Path:
        return self.directory / self._file(key)

    def input_path(self, key: str) -> Path:
        return self.directory / "input" / self._file(key)

    def answers_path(self, key: str) -> Path:
        return self.directory / "answers" / self._file(key)

    def scope_path(self, stem: str) -> Path:
        return self.directory / "scope" / self._file(stem)

    def read(self, path: Path) -> Any | None:
        """The parsed JSON, None when there is no file; raises `FlowError` on a file that cannot be read."""
        try:
            return self._state_file(path).read()
        except RecursionError as error:
            raise FlowError(f"cannot read {path}: nested too deeply") from error

    def read_or_none(self, path: Path) -> Any | None:
        """As `read`, with None for an unreadable file too."""
        try:
            return self.read(path)
        except FlowError:
            return None

    def write(self, path: Path, data: Mapping[str, Any]) -> None:
        """Atomic write (temp file + rename)."""
        self._state_file(path).write(data)

    def remove(self, path: Path) -> None:
        """Deletes the file when there is one."""
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            raise FlowError(f"cannot delete {path}: {error}") from error

    def remove_all(self, paths: Iterable[Path]) -> None:
        """Deletes each of `paths`, a directory with its content: a file written below the path of a file makes it one.

        A failure is raised after the last path, so that it stops none of the others.
        """
        errors: list[str] = []
        for path in paths:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, onexc=lambda function, name, error: errors.append(f"cannot delete {name}: {error}"))
                continue
            try:
                self.remove(path)
            except FlowError as error:
                errors.append(str(error))
        if errors:
            raise FlowError("; ".join(errors))

    def clear(self) -> None:
        """Deletes every file of the pass, those of the other flows included."""
        self.remove_all([self.directory])

    def entry(self, path: Path) -> Path | None:
        """The place of a file of the pass that `path` is or lies below, None for a path outside the pass."""
        if not path.is_relative_to(self.directory):
            return None
        parts = path.relative_to(self.directory).parts
        return self.directory.joinpath(*parts[: 2 if parts[0] in self.FOLDERS else 1])

    def accept(self, key: str, result: Mapping[str, Any], *, at: str, checks: Sequence[str]) -> None:
        """Stamps `result` (`RequirementsResult.trimmed`) with the time and the declared check names, then drops the input file."""
        self.write(self.result_path(key), {**result, "acceptedAt": at, "checks": list(checks)})
        self.remove(self.input_path(key))

    def collected(self, key: str) -> dict | None:
        """The stored result with its stamps, whatever ticket text it is of; None without a collected one.

        That is: no file, the input file still there, or a file that is no stamped object. While the input file is there,
        the result is what an agent left and nobody collected: its stamps may be the agent's own.
        Raises `FlowError` on a file that cannot be read and on a stamped one that does not pass the check.
        """
        if self.input_path(key).exists():
            return None
        raw = self.read(self.result_path(key))
        if not isinstance(raw, dict) or not self._is_stamped(raw):
            return None
        return {**RequirementsResult(raw).checked(), **{name: raw[name] for name in self.STAMPS}}

    def current(self, key: str, ticket_hash: str) -> dict | None:
        """`collected` when it is of that text; None for every file that cannot be used."""
        try:
            result = self.collected(key)
        except FlowError:
            return None
        return result if result and result["ticketHash"] == ticket_hash else None

    def _is_stamped(self, raw: Mapping[str, Any]) -> bool:
        at, checks = (raw.get(name) for name in self.STAMPS)
        return isinstance(at, str) and at != "" and isinstance(checks, list) and all(isinstance(name, str) for name in checks)

    def _file(self, name: str) -> str:
        if not LaunchNaming.is_safe_key(name):
            raise FlowError(f"{name!r} is not safe as a file name")
        return f"{name}.json"

    def _state_file(self, path: Path) -> LockedStateFile:
        # The lock stays unused: the flow's own lock covers a write.
        return LockedStateFile(path, lock_path=path.with_suffix(".lock"), error=FlowError, busy="")
