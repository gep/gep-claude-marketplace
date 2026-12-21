"""The first-parent history of main since a base commit."""

from marketplace_release.git_runner import GitRunner
from marketplace_release.merged_commit import MergedCommit


class MainHistory:
    """The commits that landed on main after `base`, with the files each of them changed."""

    RELEASE_PREFIX = "chore(release):"
    FIELD = "\x1f"

    def __init__(self, git: GitRunner, base: str | None, head: str = "HEAD"):
        self._git = git
        self._base = base
        self._head = head

    def commits(self) -> list[MergedCommit]:
        span = f"{self._base}..{self._head}" if self._base else self._head
        log = self._git.run(
            "log", "--first-parent", "--reverse", f"--format=%H{self.FIELD}%P{self.FIELD}%s", span
        )
        commits = []
        for line in log.splitlines():
            sha, parents, subject = line.split(self.FIELD, 2)
            if subject.startswith(self.RELEASE_PREFIX):
                continue
            first_parent = parents.split()[0] if parents else None
            commits.append(MergedCommit(sha, subject, self._files(sha, first_parent)))
        return commits

    def _files(self, sha: str, first_parent: str | None) -> tuple[str, ...]:
        if first_parent is None:
            out = self._git.run("show", "--name-only", "--format=", "-z", sha)
        else:
            out = self._git.run("diff", "--name-only", "-z", first_parent, sha)
        return tuple(name for name in out.split("\0") if name.strip())
