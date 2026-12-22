"""A repository with a bootstrap worktree, for the tests of `guidance.py check --bootstrap`."""

import json
from pathlib import Path

from gated_dev.guidance.bootstrap_check import BootstrapCheck

from .retro_repo import RetroRepo


class BootstrapRepo(RetroRepo):
    """Like `RetroRepo`, with the worktree on `maint/bootstrap-<date>`.

    `report_text` is a report with every section, `prs_file` a document like `maint.py merged-prs` prints, `proposed` the
    directory of a dry run (the `--files` form) and `check` the `BootstrapCheck` of the worktree.
    """

    DATE = "2026-12-22"
    PRS = (7, 12)

    @property
    def report(self) -> str:
        """The repo-relative report path."""
        return f"{self.WORKFLOW_DIR}/bootstrap/report.md"

    @property
    def branch(self) -> str:
        return f"maint/bootstrap-{self.DATE}"

    def start(self) -> Path:
        """The worktree on `maint/bootstrap-<date>`, created from `origin/main`."""
        path = self.tmp / "bootstrap"
        self.maint.git("worktree", "add", "-q", "-b", self.branch, str(path), "origin/main")
        self.worktree = path.resolve()
        return self.worktree

    def report_text(self, *, without: str | None = None, sources: str = "- CLAUDE.md, Makefile") -> str:
        """A report with the four sections (`without` leaves one out); `sources` is the body of `## Sources`."""
        bodies = {"Sources": sources, "Rules seeded": "- G-plan-4", "Config proposed": "_None._", "Not enough evidence": "_None._"}
        return "# Bootstrap\n\n" + "".join(f"## {name}\n\n{body}\n\n" for name, body in bodies.items() if name != without)

    def prs_file(self, numbers: tuple[int, ...] = PRS, *, available: bool = True) -> Path:
        """A pull request document with these numbers, in the test's tmp directory (outside the repository)."""
        path = self.tmp / "prs.json"
        prs = [{"number": number, "title": "t", "comments": []} for number in numbers]
        path.write_text(json.dumps({"command": "merged-prs", "available": available, "prs": prs}) + "\n", encoding="utf-8")
        return path

    def proposed(self, files: dict[str, str]) -> Path:
        """A directory outside the repository that holds these repo-relative files, as a dry run has them."""
        directory = self.tmp / "proposed"
        directory.mkdir(exist_ok=True)
        for path, text in files.items():
            self._put(directory, path, text)
        return directory

    def check(
        self,
        prs: tuple[int, ...] = PRS,
        *,
        available: bool = True,
        report: str | None = None,
        base_ref: str = "origin/main",
        files: Path | None = None,
    ) -> BootstrapCheck:
        return BootstrapCheck(
            top=self._worktree(),
            workflow_dir=self.WORKFLOW_DIR,
            base_ref=base_ref,
            available=available,
            prs=frozenset(prs),
            report=report or self.report,
            run=self.maint.run,
            files=files,
        )
