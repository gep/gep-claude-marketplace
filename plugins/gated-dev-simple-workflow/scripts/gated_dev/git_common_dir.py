"""The git common dir of a repository: where state shared by all worktrees lives."""

from pathlib import Path

from gated_dev.process_runner import ProcessRunner


class GitCommonDir:
    """`git rev-parse --git-common-dir` of the repository at `root`; failures raise `error`."""

    def __init__(self, root: str | Path, run: ProcessRunner.Run, error: type[Exception]) -> None:
        self.root = root
        self.run = run
        self.error = error

    def join(self, *parts: str) -> Path:
        """`<git common dir>/<parts>`, absolute."""
        out = str(self.run("git", ["-C", str(self.root), "rev-parse", "--git-common-dir"]).stdout).strip()
        if out == "":
            raise self.error(f"{self.root}: git printed no common dir")
        common = Path(out)
        if not common.is_absolute():
            common = Path(self.root) / common
        return common.joinpath(*parts)
