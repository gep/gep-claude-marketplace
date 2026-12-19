"""The review rounds of a ticket branch, read from the git history of review.md."""

from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.review_file import ReviewFile


class ReviewHistory:
    """Every committed version of one review.md between the base ref and HEAD, oldest first."""

    def __init__(self, worktree: str, review_path: str, base_ref: str, run: ProcessRunner.Run) -> None:
        self.worktree = worktree
        self.review_path = review_path
        self.base_ref = base_ref
        self.run = run

    def rounds(self) -> list[ReviewFile]:
        """One ReviewFile per commit that adds or changes the file; an uncommitted edit is not a round.

        Raises LaunchError when git fails (for example the base ref does not exist).
        """
        log = self.run(
            "git",
            ["-C", self.worktree, "log", "--reverse", "--diff-filter=AM", "--format=%H", f"{self.base_ref}..HEAD", "--", self.review_path],
        )
        commits = str(log.stdout).split()
        return [ReviewFile(str(self.run("git", ["-C", self.worktree, "show", f"{sha}:{self.review_path}"]).stdout)) for sha in commits]
