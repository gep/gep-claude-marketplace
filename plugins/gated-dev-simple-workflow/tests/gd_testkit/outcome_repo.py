"""A base branch with merged tickets and later commits, for the outcome-after-the-merge tests."""

import json
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path

from gated_dev.maint.base_branch import BaseBranch

from .maint_repo import MaintRepo


class OutcomeRepo:
    """A `MaintRepo` (`main` pushed to a bare `origin`) whose history is written commit by commit, each at a given time.

    Every method that commits works on `main`, pushes it (so `origin/main` follows) and returns the new commit hash. A ticket's
    side branch is committed one hour before its merge.
    """

    TICKETS = MaintRepo.TICKETS

    def __init__(self, tmp: Path) -> None:
        self.repo = MaintRepo(tmp)
        self.root = self.repo.root
        self.run = self.repo.run

    def base(self) -> BaseBranch:
        return BaseBranch(self.root, self.run, "main")

    def merge_ticket(self, key: str, files: Mapping[str, str], *, at: datetime, trailer: bool = True) -> str:
        """Commits `files` and `<tickets>/<key>/run.json` on the branch `<key>/work` and merges it into `main` with `--no-ff`.

        With `trailer` the merge message ends with `Ticket-Merge: <key>` (the auto-merge of the workflow); without it the
        message is that of a merged pull request.
        """
        branch = f"{key}/work"
        merge_message = [f"Merge branch '{branch}'", f"Ticket-Merge: {key}"] if trailer else [f"Merge pull request #7 from acme/{branch}"]
        return self.merge_branch(
            branch, {**files, self.record(key): self._record_text(key)}, message=f"feat({key}): the work", merge_message=merge_message, at=at
        )

    def merge_branch(
        self, branch: str, files: Mapping[str, str], *, message: str, merge_message: list[str], at: datetime, branch_at: datetime | None = None
    ) -> str:
        """Commits `files` with `message` on a new `branch` from `main` (at `branch_at`, default one hour before `at`) and merges it
        into `main` with `--no-ff`; each entry of `merge_message` is one paragraph of the merge message."""
        self.repo.git("checkout", "-q", "-b", branch, "main")
        self._write(files)
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", message, at=branch_at or at - timedelta(hours=1))
        self.repo.git("checkout", "-q", "main")
        paragraphs = [arg for text in merge_message for arg in ("-m", text)]
        self.repo.git("merge", "-q", "--no-ff", *paragraphs, branch, at=at)
        return self._push()

    def squash_ticket(self, key: str, files: Mapping[str, str], *, at: datetime) -> str:
        """One commit on `main` that adds `files` and `<tickets>/<key>/run.json` (a squash merge)."""
        return self.commit({**files, self.record(key): self._record_text(key)}, f"feat({key}): the work (#7)", at=at)

    def commit(self, files: Mapping[str, str], message: str, *, at: datetime) -> str:
        """One commit on `main` that writes `files` (`{path: text}`) with `message`."""
        self._write(files)
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", message, at=at)
        return self._push()

    def revert(self, commit: str, *, at: datetime, merge: bool = True) -> str:
        """`git revert --no-edit` of `commit` on `main` (`-m 1` for a merge commit)."""
        self.repo.git("revert", *(["-m", "1"] if merge else []), "--no-edit", commit, at=at)
        return self._push()

    def record(self, key: str) -> str:
        return f"{self.TICKETS}/{key}/run.json"

    def _record_text(self, key: str) -> str:
        return json.dumps({"version": 2, "ticket": key}) + "\n"

    def _write(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)

    def _push(self) -> str:
        self.repo.git("push", "-q", "origin", "main")
        return self.repo.git("rev-parse", "HEAD")
