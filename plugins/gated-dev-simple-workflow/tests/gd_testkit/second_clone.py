"""A second clone of a test origin, for files that reach `origin` without the main checkout."""

from collections.abc import Mapping
from pathlib import Path

from gd_testkit.git_repo import GitRepo


class SecondClone:
    """A clone of `<tmp>/origin.git` that pushes files to it, as a pull request merged on GitHub does."""

    def __init__(self, tmp: Path):
        self.origin = tmp / "origin.git"
        self.path = tmp / "clone"

    def push(self, files: Mapping[str, str], *, branch: str = "main") -> None:
        """Commits `files` (repo-relative path -> text) and pushes them to `branch` of origin."""
        if not self.path.exists():
            GitRepo.git(self.path.parent, "clone", "-q", str(self.origin), str(self.path))
        for path, text in files.items():
            (self.path / path).parent.mkdir(parents=True, exist_ok=True)
            (self.path / path).write_text(text)
        GitRepo.git(self.path, "add", "-A")
        GitRepo.git(self.path, "commit", "-q", "-m", "tickets")
        GitRepo.git(self.path, "push", "-q", "origin", f"HEAD:{branch}")
