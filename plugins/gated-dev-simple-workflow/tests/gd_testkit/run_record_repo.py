"""A temporary repository on a ticket branch for the run record tests."""

import json
from pathlib import Path

from .git_repo import GitRepo


class RunRecordRepo:
    """A repository with a `main` commit, the branch `PROJ-1/demo` and the ticket directory `docs/tickets/PROJ-1/`.

    `state` is never committed (like the real `state.json`); `review.md` and `pr-feedback-<n>.md` are committed on request.
    """

    TICKET = "PROJ-1"
    BRANCH = "PROJ-1/demo"

    def __init__(self, base: Path) -> None:
        self.root = GitRepo.init_repo(Path(base) / "repo")
        GitRepo.git(self.root, "checkout", "-q", "-b", self.BRANCH)
        self.ticket_dir = self.root / "docs" / "tickets" / self.TICKET
        self.ticket_dir.mkdir(parents=True)
        self.state_path = self.ticket_dir / "state.json"

    def write_state(self, **fields: object) -> Path:
        """Writes `state.json` (untracked) with the fields of a minimal state plus `fields`."""
        state = {"ticket": self.TICKET, "title": "Demo ticket", "baseBranch": "main", "baseRef": "main", "worktree": str(self.root)}
        state.update(fields)
        self.state_path.write_text(json.dumps(state, indent=2) + "\n")
        return self.state_path

    def commit_file(self, name: str, text: str) -> str:
        """Writes `name` in the ticket directory and commits it; returns the commit hash."""
        (self.ticket_dir / name).write_text(text)
        relative = f"docs/tickets/{self.TICKET}/{name}"
        GitRepo.git(self.root, "add", "--", relative)
        GitRepo.git(self.root, "commit", "-q", "-m", f"docs: {name}", "--", relative)
        return GitRepo.git(self.root, "rev-parse", "HEAD").strip()

    def commit_review(self, text: str) -> str:
        return self.commit_file("review.md", text)

    def commit_feedback(self, number: int) -> str:
        return self.commit_file(f"pr-feedback-{number}.md", f"# feedback {number}\n")

    def run_json(self) -> Path:
        return self.ticket_dir / "run.json"
