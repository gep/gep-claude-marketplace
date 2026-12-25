"""A repository with a retrospective worktree, for the tests of `guidance.py check --retro`."""

import json
from pathlib import Path

from gated_dev.guidance.retro_check import RetroCheck

from .maint_repo import MaintRepo


class RetroRepo:
    """`root` on `main` (pushed to a bare origin, config with `workflowDir`) and a linked worktree on `maint/retro-<n>`.

    `commit_base` commits and pushes files on `main`; `start` creates the worktree from `origin/main`, as the maintenance
    launcher does; `write`, `delete` and `commit` change the worktree; `report_text` is a report of the run; `corpus`
    writes a corpus document like `maint.py corpus --kind retro` prints; `check` builds the `RetroCheck` of the worktree.
    """

    WORKFLOW_DIR = "docs/workflow"
    GUIDANCE = f"{WORKFLOW_DIR}/guidance"
    LOG = f"{WORKFLOW_DIR}/maint/log.json"

    def __init__(self, tmp: Path, *, n: int = 3) -> None:
        self.tmp = Path(tmp)
        self.maint = MaintRepo(self.tmp, config={"workflowDir": self.WORKFLOW_DIR})
        self.root = self.maint.root
        self.n = n
        self.worktree: Path | None = None

    @property
    def report(self) -> str:
        """The repo-relative report path of this run."""
        return f"{self.WORKFLOW_DIR}/retro/retro-{self.n}.md"

    @property
    def branch(self) -> str:
        return f"maint/retro-{self.n}"

    def report_text(self, notes: str = "None") -> str:
        """A minimal report of run `n` whose `## Notes for the plugin` section holds `notes`."""
        return f"# Retrospective {self.n}\n\n## Notes for the plugin\n\n{notes}\n"

    def commit_base(self, files: dict[str, str | None], message: str = "docs: base") -> str:
        """Writes (or, for None, deletes) each file in the main checkout, commits on `main` and pushes; returns the hash."""
        for path, text in files.items():
            self._put(self.root, path, text)
        self.maint.git("add", "-A", "--", *files)
        self.maint.git("commit", "-q", "-m", message)
        self.maint.git("push", "-q", "origin", "main")
        return self.maint.git("rev-parse", "HEAD")

    def start(self) -> Path:
        """The worktree on `maint/retro-<n>`, created from `origin/main`."""
        path = self.tmp / f"retro-{self.n}"
        self.maint.git("worktree", "add", "-q", "-b", self.branch, str(path), "origin/main")
        self.worktree = path.resolve()
        return self.worktree

    def write(self, path: str, text: str) -> Path:
        """Writes a file of the worktree (not staged)."""
        return self._put(self._worktree(), path, text)

    def delete(self, path: str) -> None:
        self._put(self._worktree(), path, None)

    def commit(self, message: str = "docs(retro): wip") -> str:
        """Stages everything in the worktree and commits it on the retro branch; returns the hash."""
        self.wt_git("add", "-A")
        self.wt_git("commit", "-q", "-m", message)
        return self.wt_git("rev-parse", "HEAD")

    def wt_git(self, *args: str) -> str:
        return self.maint.git("-C", str(self._worktree()), *args)

    def corpus(self, keys: tuple[str, ...] = ("PROJ-1", "PROJ-2", "PROJ-3")) -> Path:
        """A corpus document with these ticket keys, in the test's tmp directory (outside the repository)."""
        path = self.tmp / "corpus.json"
        tickets = [{"key": key, "commit": "0" * 40, "committedAt": "2026-12-01T09:00:00Z", "files": []} for key in keys]
        path.write_text(json.dumps({"kind": "retro", "baseRef": "origin/main", "tickets": tickets}) + "\n", encoding="utf-8")
        return path

    def check(self, keys: tuple[str, ...] = ("PROJ-1", "PROJ-2", "PROJ-3"), *, report: str | None = None, base_ref: str = "origin/main") -> RetroCheck:
        return RetroCheck(
            top=self._worktree(),
            workflow_dir=self.WORKFLOW_DIR,
            base_ref=base_ref,
            corpus_keys=frozenset(keys),
            report=report or self.report,
            run=self.maint.run,
        )

    def _worktree(self) -> Path:
        if self.worktree is None:
            raise RuntimeError("call start() first")
        return self.worktree

    def _put(self, top: Path, path: str, text: str | None) -> Path:
        file = top / path
        if text is None:
            file.unlink()
            return file
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file
