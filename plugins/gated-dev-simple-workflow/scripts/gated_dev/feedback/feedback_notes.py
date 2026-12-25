"""The plugin notes of the retrospective reports, and the notes already sent."""

import os
import re
from pathlib import Path
from typing import Any

from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.guidance.plugin_notes import PluginNotes
from gated_dev.launch_error import LaunchError
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_log import MaintLog
from gated_dev.process_runner import ProcessRunner


class FeedbackNotes:
    """Reads the reports and the maintenance logs of the checkout `top` and of `base`; writes nothing.

    `config` is the result of `TicketProject.read_config`. What cannot be read raises `FeedbackError`, the log of a
    maintenance branch excepted (`sent`).
    """

    REPORT = re.compile(r"retro-([0-9]+)\.md")
    # The branches whose log may hold a record that has not reached the base branch yet.
    BRANCH = re.compile(r"refs/(heads|remotes/origin)/maint/(retro|feedback)-.+")
    REFS = ("refs/heads/maint", "refs/remotes/origin/maint")

    def __init__(self, top: str | Path, base: BaseBranch, config: dict[str, Any], run: ProcessRunner.Run) -> None:
        self.top = top
        self.base = base
        self.config = config
        self.run = run

    def of_report(self, path: str) -> list[PluginNote]:
        """The notes of the report at `path`, a path relative to `top`."""
        if os.path.isabs(path) or ".." in re.split(r"[\\/]", path):
            raise FeedbackError(f"the report must be a relative path inside the checkout: {path}")
        try:
            text = (Path(self.top) / path).read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            raise FeedbackError(f"cannot read the report {path}: {error}") from error
        return self._notes(path, text)

    def committed(self) -> list[tuple[str, PluginNote]]:
        """`(report path, note)` of the reports on `origin/<base>`, highest number first; of one slug the newest note only."""
        found: dict[str, tuple[str, PluginNote]] = {}
        for path in self._reports():
            for note in self._notes(path, self._at_base(path)):
                found.setdefault(note.slug, (path, note))
        return list(found.values())

    def sent(self) -> dict[str, str]:
        """Slug to issue URL of every record of a sent note.

        Read from the log of `top`, the log at `origin/<base>` and the logs at the heads of the `maint/retro-*` and
        `maint/feedback-*` branches, so a note stays recorded while the pull request with its record is open. A branch whose
        log cannot be read is skipped.
        """
        path = f"{self.config['workflowDir']}/{MaintLog.RELATIVE_PATH}"
        records = [*self._checkout_records(path), *self._base_records(path), *self._branch_records(path)]
        found: dict[str, str] = {}
        for record in records:
            found.setdefault(record["slug"], record["url"])
        return found

    def _notes(self, path: str, text: str) -> list[PluginNote]:
        return PluginNotes(path, text, frozenset()).notes()

    def _reports(self) -> list[str]:
        """The report files on `origin/<base>`, highest number first."""
        directory = f"{self.config['workflowDir']}/retro"
        try:
            files = self.base.tree_files(directory, at=self.base.head())
        except (MaintError, LaunchError, UnicodeError) as error:
            raise FeedbackError(f"cannot list the reports of {self.base.ref}: {error}") from error
        numbered = [(match, path) for path in files if (match := self.REPORT.fullmatch(path.removeprefix(f"{directory}/")))]
        return [path for _, path in sorted(numbered, key=lambda item: int(item[0][1]), reverse=True)]

    def _at_base(self, path: str) -> str:
        try:
            text = self.base.show(path)
        except (MaintError, UnicodeError) as error:
            raise FeedbackError(f"cannot read {self.base.ref}:{path}: {error}") from error
        if text is None:
            raise FeedbackError(f"cannot read {self.base.ref}:{path}")
        return text

    def _checkout_records(self, path: str) -> list[dict[str, Any]]:
        file = Path(self.top) / path
        try:
            text = file.read_text(encoding="utf-8") if file.exists() else None
            return MaintLog(text, source=str(file)).feedback()
        except (OSError, ValueError, MaintError) as error:
            raise FeedbackError(f"cannot read the records of sent notes: {error}") from error

    def _base_records(self, path: str) -> list[dict[str, Any]]:
        try:
            return MaintLog(self.base.show(path), source=f"{self.base.ref}:{path}").feedback()
        except (UnicodeError, MaintError) as error:
            raise FeedbackError(f"cannot read the records of sent notes: {error}") from error

    def _branch_records(self, path: str) -> list[dict[str, Any]]:
        try:
            refs = self._git("for-each-ref", "--format=%(refname)", *self.REFS).split("\n")
        except (LaunchError, UnicodeError) as error:
            raise FeedbackError(f"cannot list the maintenance branches: {error}") from error
        found: list[dict[str, Any]] = []
        for ref in filter(self.BRANCH.fullmatch, refs):
            try:
                found.extend(MaintLog(self._git("show", f"{ref}:{path}"), source=f"{ref}:{path}").feedback())
            except (LaunchError, UnicodeError, MaintError):
                continue
        return found

    def _git(self, *argv: str) -> str:
        return str(self.run("git", ["-C", str(self.top), *argv]).stdout)
