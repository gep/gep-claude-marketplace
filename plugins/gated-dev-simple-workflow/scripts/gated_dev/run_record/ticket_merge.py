"""The commit that brought a ticket into the base branch."""

from datetime import UTC, datetime

from gated_dev.maint.base_branch import BaseBranch
from gated_dev.run_record.run_record_error import RunRecordError


class TicketMerge:
    """Finds the merge of ticket `key` on the first-parent line of `origin/<base>` and the files it changed.

    The merge is the newest first-parent commit with a `Ticket-Merge: <key>` trailer (the workflow's own merge commit). Without
    one it is the newest first-parent commit that adds `<tickets_dir>/<key>/run.json` against its first parent: the merge
    commit of a pull request, or a squash commit. Git runs through `base.run` in `base.root`; a git failure raises `LaunchError`.
    """

    TRAILER = "Ticket-Merge"

    def __init__(self, base: BaseBranch, tickets_dir: str, key: str) -> None:
        self.base = base
        self.tickets_dir = tickets_dir.strip("/")
        self.key = key

    @property
    def record(self) -> str:
        """`<tickets_dir>/<key>/run.json`."""
        return f"{self.tickets_dir}/{self.key}/run.json"

    def find(self) -> dict:
        """`{"commit": sha, "committedAt": datetime in UTC}` of the merge; raises `RunRecordError` when there is none."""
        head = self.base.head()
        found = self._by_trailer(head) or self._by_record(head)
        if found is None:
            raise RunRecordError(
                f"no merge of {self.key} on {self.base.ref} (no {self.TRAILER}: {self.key} trailer and no commit that adds {self.record})"
            )
        commit, date = found
        return {"commit": commit, "committedAt": datetime.fromisoformat(date).astimezone(UTC)}

    def files(self, commit: str) -> list[str]:
        """The repo-relative paths that `commit` changed against its first parent (a rename lists both names)."""
        out = self._git("-c", "core.quotepath=false", "diff", "--no-renames", "--name-only", f"{commit}^1", commit)
        return [line for line in out.splitlines() if line.strip()]

    def _by_trailer(self, head: str) -> tuple[str, str] | None:
        out = self._git("log", "--first-parent", f"--format=%H%x09%cI%x09%(trailers:key={self.TRAILER},valueonly,separator=%x2C)", head)
        for line in out.splitlines():
            fields = line.split("\t", 2)
            if len(fields) == 3 and self.key in (value.strip() for value in fields[2].split(",")):
                return fields[0], fields[1]
        return None

    def _by_record(self, head: str) -> tuple[str, str] | None:
        out = self._git("log", "--first-parent", "--diff-merges=first-parent", "--diff-filter=A", "--format=%H%x09%cI", head, "--", self.record)
        for line in out.splitlines():
            fields = line.split("\t")
            if len(fields) == 2:
                return fields[0], fields[1]
        return None

    def _git(self, *argv: str) -> str:
        return str(self.base.run("git", ["-C", str(self.base.root), *argv]).stdout)
