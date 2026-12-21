"""What happened on the base branch in the days after a ticket's merge."""

import re
from datetime import UTC, datetime, timedelta

from gated_dev.maint.base_branch import BaseBranch


class MergeOutcome:
    """Reverts, follow-up fixes and the commits to check CI on, for the period of `days` after the merge of ticket `key`.

    `merge` is `TicketMerge.find()` (`{"commit", "committedAt"}`), `files` the files the merge changed. A later commit is a
    non-merge commit of `<merge>..origin/<base>` committed after the merge and not after the end of the period (merged side
    branches included, so a fix that came in through a pull request counts by its own commit). Times are committer times.
    """

    RECORD = "\x1e"
    FIELD = "\x1f"
    HASH = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{7,40}(?![0-9a-fA-F])")
    REVERT = re.compile(r"revert", re.IGNORECASE)

    def __init__(self, base: BaseBranch, key: str, merge: dict, files: list[str], days: int) -> None:
        self.base = base
        self.key = key
        self.commit = str(merge["commit"]).lower()
        self.committed_at: datetime = merge["committedAt"]
        self.files = set(files)
        self.days = days
        self.names_key = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(key)}(?![A-Za-z0-9])")
        self._later: list[dict] | None = None

    @property
    def period_end(self) -> datetime:
        """The merge time plus `days`; a commit at exactly this time is still inside the period."""
        return self.committed_at + timedelta(days=self.days)

    def later(self) -> list[dict]:
        """`{"commit", "committedAt", "message", "files"}` of every later commit, newest first."""
        if self._later is None:
            out = self._git(
                "-c",
                "core.quotepath=false",
                "log",
                "--no-merges",
                "--no-renames",
                "--name-only",
                f"--format={self.RECORD}%H{self.FIELD}%cI{self.FIELD}%B{self.FIELD}",
                f"{self.commit}..{self.base.head()}",
            )
            self._later = [entry for entry in map(self._entry, out.split(self.RECORD)) if entry is not None and self._inside(entry["committedAt"])]
        return self._later

    def reverted(self) -> bool:
        """Whether a later commit reverts the merge: its message says `revert` and names a prefix of the merge hash (7 or more digits)."""
        return any(self._reverts_merge(entry) for entry in self.later())

    def follow_up_fixes(self) -> int:
        """The later commits, other than a revert of the merge, that touch a file of the merge and whose subject starts with
        `fix` or whose message names the ticket key."""
        return sum(
            1
            for entry in self.later()
            if not self._reverts_merge(entry) and self.files & set(entry["files"]) and (self._is_fix(entry) or self.names_key.search(entry["message"]))
        )

    def ci_commits(self) -> set[str]:
        """The merge commit and the first-parent commits after it committed by the end of the period: the commits CI ran on."""
        out = self._git("log", "--first-parent", "--format=%H%x09%cI", f"{self.commit}..{self.base.head()}")
        commits = {self.commit}
        for line in out.splitlines():
            fields = line.split("\t")
            if len(fields) == 2 and self._utc(fields[1]) <= self.period_end:
                commits.add(fields[0].lower())
        return commits

    def result(self, ci: bool | None) -> dict:
        """`{"reverted", "followUpFixes", "ciFailedAfterMerge"}`, in that order; `ci` is `CiRuns.failed` (None: unknown)."""
        return {"reverted": self.reverted(), "followUpFixes": self.follow_up_fixes(), "ciFailedAfterMerge": ci}

    def _entry(self, chunk: str) -> dict | None:
        parts = chunk.split(self.FIELD, 3)
        if len(parts) != 4:
            return None
        commit, date, message, names = parts
        return {
            "commit": commit.strip().lower(),
            "committedAt": self._utc(date.strip()),
            "message": message.strip(),
            "files": [line for line in names.splitlines() if line.strip()],
        }

    def _inside(self, moment: datetime) -> bool:
        return self.committed_at < moment <= self.period_end

    def _reverts_merge(self, entry: dict) -> bool:
        message = entry["message"]
        return bool(self.REVERT.search(message)) and any(self.commit.startswith(token.lower()) for token in self.HASH.findall(message))

    def _is_fix(self, entry: dict) -> bool:
        subject = entry["message"].splitlines()[0] if entry["message"] else ""
        return subject.lstrip().lower().startswith("fix")

    def _utc(self, text: str) -> datetime:
        return datetime.fromisoformat(text).astimezone(UTC)

    def _git(self, *argv: str) -> str:
        return str(self.base.run("git", ["-C", str(self.base.root), *argv]).stdout)
