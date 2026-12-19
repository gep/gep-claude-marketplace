"""The completed tickets of a window: those whose `run.json` came into the base branch."""

import fnmatch
from datetime import UTC, datetime

from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError


class TicketCorpus:
    """Lists the tickets whose `<ticketsDir>/<KEY>/run.json` was added to `origin/<base>`, with the files each has there.

    A ticket counts once, when its `run.json` was added; a later change to that file does not count it again. When the file
    was added more than once (deleted and added again) the newest addition counts. Everything is read from git objects of
    the base branch, so the answer is the same from any worktree and any branch.
    """

    FILES = ("ticket.md", "spec.md", "design.md", "plan.md", "decisions.md", "dev-report.md", "review.md", "run.json")
    PATTERNS = ("pr-feedback-*.md",)
    RECORD = "run.json"

    def __init__(self, base: BaseBranch, tickets_dir: str) -> None:
        self.base = base
        self.tickets_dir = tickets_dir.strip("/")

    def tickets(self, *, from_commit: str | None = None, to: str | None = None, since: datetime | None = None) -> list[dict]:
        """`{key, commit, committedAt, files}` for each ticket added in `<from_commit>..<to>`, oldest first.

        `to` is a commit hash, default the head of the base branch; `from_commit` is a commit hash that must be an
        ancestor of `to` (all history when absent); `since` keeps only additions committed at or after that time. `files` are
        the repo-relative paths that exist at `to`, sorted. Raises `MaintError` for an unknown or unrelated commit.
        """
        end = self.base.resolve(to)
        if from_commit is not None:
            if not self.base.commit_exists(from_commit):
                raise MaintError(f"unknown commit {from_commit!r} (the start of the window must be a commit of {self.base.ref})")
            if not self.base.is_ancestor(from_commit, end):
                raise MaintError(f"{from_commit} is not an ancestor of {end}")
        newest: dict[str, tuple[str, datetime]] = {}
        order: list[str] = []
        for commit, date, path in self.base.added_files(self.tickets_dir, from_commit=from_commit, to=end):
            key = self._key(path)
            if key is None:
                continue
            if commit not in order:
                order.append(commit)
            newest.setdefault(key, (commit, datetime.fromisoformat(date)))
        rank = {commit: index for index, commit in enumerate(reversed(order))}
        in_tree = self._files_by_key(end)
        found = []
        for key, (commit, moment) in newest.items():
            if since is not None and moment < (since if since.tzinfo else since.replace(tzinfo=UTC)):
                continue
            if key not in in_tree:
                continue
            found.append({"key": key, "commit": commit, "committedAt": LockedStateFile.iso(moment), "files": in_tree[key]})
        return sorted(found, key=lambda ticket: (rank[ticket["commit"]], ticket["key"]))

    def _key(self, path: str) -> str | None:
        """The ticket key of `<ticketsDir>/<KEY>/run.json`, None for any other path."""
        prefix = f"{self.tickets_dir}/"
        if not path.startswith(prefix):
            return None
        parts = path[len(prefix) :].split("/")
        return parts[0] if len(parts) == 2 and parts[1] == self.RECORD else None

    def _files_by_key(self, at: str) -> dict[str, list[str]]:
        prefix = f"{self.tickets_dir}/"
        files: dict[str, list[str]] = {}
        for path in self.base.tree_files(self.tickets_dir, at=at):
            parts = path[len(prefix) :].split("/")
            if len(parts) == 2 and self._counts(parts[1]):
                files.setdefault(parts[0], []).append(path)
        return {key: sorted(paths) for key, paths in files.items()}

    def _counts(self, name: str) -> bool:
        return name in self.FILES or any(fnmatch.fnmatchcase(name, pattern) for pattern in self.PATTERNS)
