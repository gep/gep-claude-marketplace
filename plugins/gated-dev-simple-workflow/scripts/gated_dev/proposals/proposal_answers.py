"""The answers of this clone to the config proposals, shared by its worktrees and never committed."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.proposals.config_proposal import ConfigProposal


class ProposalAnswers:
    """`<directory>/answers.json` with the lock `<directory>/answers.lock`.

    Shape: `{"version": 1, "answers": [{"id", "key", "change", "answer", "at"}]}`. An answer belongs to the exact change that was
    shown (`ConfigProposal.id`). A file that cannot be read is an error and is never replaced.
    """

    VERSION = 1
    ACCEPTED = "accepted"
    DECLINED = "declined"

    def __init__(self, directory: str | Path, now: Callable[[], datetime], is_alive: Callable[[int], bool]) -> None:
        self.now = now
        self.answers: list[dict[str, Any]] = []
        self._file = LockedStateFile(
            Path(directory) / "answers.json",
            lock_path=Path(directory) / "answers.lock",
            error=LaunchError,
            busy="another command is answering config proposals (pid {pid}, {lock})",
            is_alive=is_alive,
        )

    def load(self) -> None:
        """Reads the recorded answers; none without a file."""
        raw = self._file.read()
        if raw is None:
            self.answers = []
            return
        if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != self.VERSION:
            raise LaunchError(f"{self._file.path} is not a version {self.VERSION} record of answers")
        answers = raw.get("answers")
        if not (isinstance(answers, list) and all(self._is_answer(answer) for answer in answers)):
            raise LaunchError(f"{self._file.path}: answers must be a list of objects with an id and an answer")
        self.answers = answers

    def answered(self, proposal_id: str) -> bool:
        return any(answer["id"] == proposal_id for answer in self.answers)

    def record(self, proposal: ConfigProposal, answer: str) -> None:
        """Adds the answer (`ACCEPTED` or `DECLINED`) to `proposal`; `save` writes it."""
        if answer not in (self.ACCEPTED, self.DECLINED):
            raise LaunchError(f"unknown answer {answer!r}")
        self.answers.append(
            {"id": proposal.id, "key": proposal.key, "change": proposal.change, "answer": answer, "at": LockedStateFile.iso(self.now())}
        )

    def save(self) -> None:
        """Atomic write (temp file + rename)."""
        self._file.write({"version": self.VERSION, "answers": self.answers})

    def locked(self) -> AbstractContextManager[None]:
        """Holds the lock for the body of the `with`; `load` inside it."""
        return self._file.locked()

    def _is_answer(self, raw: Any) -> bool:
        return isinstance(raw, dict) and isinstance(raw.get("id"), str) and raw.get("answer") in (self.ACCEPTED, self.DECLINED)
