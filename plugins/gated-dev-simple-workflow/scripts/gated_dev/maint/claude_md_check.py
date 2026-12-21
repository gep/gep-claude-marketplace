"""The deterministic check of a CLAUDE.md review: what the review changed, and whether it was allowed to."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.maint.claude_md_limit import ClaudeMdLimit
from gated_dev.maint.claude_md_report import ClaudeMdReport
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.protected_text import ProtectedText
from gated_dev.process_runner import ProcessRunner


class ClaudeMdCheck:
    """Compares the working tree of a review worktree with `base_commit` and lists every problem of the change.

    The changed paths are those `git diff` reports against `base_commit` (committed on the branch, staged or not) plus the
    untracked files that are not ignored. Only the targets, the maintenance log (`log_path`) and the report may change. A
    changed target must still exist, keep every protected block of its `base_commit` text byte-identical (`ProtectedText`) and
    grow by at most `budget` lines net. The report, when given, must exist and hold every section of `ClaudeMdReport`.

    A target named `CLAUDE.md`, changed or not, must also stay within the line limit of `ClaudeMdLimit` in the working tree;
    `budget` does not change that limit, and a target with another name is not limited.

    `worktree` is the top level of the review worktree; every path is repo-relative. Only read-only git commands run (`diff`,
    `ls-files`, `show`); nothing is written. Both texts of a target are read with newline translation (`git show` through
    `run` and the working-tree file alike), so the comparison does not depend on the file's line endings.
    """

    BUDGET = 40
    NOT_A_TARGET = "not-a-target"
    DELETED_TARGET = "deleted-target"
    KEEP_BLOCK_CHANGED = "keep-block-changed"
    BINDING_SECTION_CHANGED = "binding-section-changed"
    OVER_BUDGET = "over-budget"
    REPORT_MISSING = "report-missing"
    REPORT_SECTIONS = "report-sections"
    VIOLATIONS: ClassVar[dict[str, str]] = {"keep": KEEP_BLOCK_CHANGED, "binding": BINDING_SECTION_CHANGED}

    def __init__(
        self,
        *,
        worktree: str | Path,
        run: ProcessRunner.Run,
        base_commit: str,
        targets: Sequence[str],
        log_path: str,
        report: str | None = None,
        budget: int = BUDGET,
    ) -> None:
        self.worktree = Path(worktree)
        self.process = run
        self.base_commit = base_commit
        self.targets = list(targets)
        self.log_path = log_path
        self.report = report
        self.budget = budget
        self.limit = ClaudeMdLimit(worktree, run)

    def run(self) -> dict[str, Any]:
        """`{outcome: ok|rejected, changed, changedTargets, problems: [{file, reason, detail}], report, prBody}`."""
        changed = self.changed()
        allowed = {*self.targets, self.log_path, *([self.report] if self.report else [])}
        targets = set(self.targets)
        changed_targets = [path for path in changed if path in targets]
        problems = [self._problem(path, self.NOT_A_TARGET, "only the targets, the report and the maintenance log may change") for path in changed if path not in allowed]
        for path in changed_targets:
            problems.extend(self._target_problems(path))
        problems.extend(self._limit_problems(targets))
        report, pr_body = self._report(problems)
        return {
            "outcome": "rejected" if problems else "ok",
            "changed": changed,
            "changedTargets": changed_targets,
            "problems": problems,
            "report": report,
            "prBody": pr_body,
        }

    def changed(self) -> list[str]:
        """Every path that differs from `base_commit` in the working tree, plus the untracked files that are not ignored; sorted."""
        diff = self._git("diff", "--name-only", "--no-renames", "-z", self.base_commit, "--")
        others = self._git("ls-files", "--others", "--exclude-standard", "-z")
        return sorted({path for path in f"{diff}\0{others}".split("\0") if path})

    def _target_problems(self, path: str) -> list[dict[str, str]]:
        file = self.worktree / path
        if not file.is_file():
            return [self._problem(path, self.DELETED_TARGET, "the target was deleted")]
        base = self._git("show", f"{self.base_commit}:{path}")
        try:
            edited = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise MaintError(f"cannot read {file}: {error}") from error
        problems = [
            self._problem(path, self.VIOLATIONS[found["kind"]], f"protected text changed at line {found['line']}: {found['title']}")
            for found in ProtectedText(base).violations(edited)
        ]
        before, after = len(base.splitlines()), len(edited.splitlines())
        if after > before + self.budget:
            problems.append(self._problem(path, self.OVER_BUDGET, f"{after - before} lines added ({before} -> {after}), budget {self.budget}"))
        return problems

    def _limit_problems(self, targets: set[str]) -> list[dict[str, str]]:
        """One `over-limit` problem per target that is too long; a deleted target is not in the working tree."""
        return [
            self._problem(found["file"], self.limit.REASON, self.limit.detail(found["lines"]))
            for found in self.limit.working_tree()
            if found["file"] in targets
        ]

    def _report(self, problems: list[dict[str, str]]) -> tuple[dict[str, Any] | None, str | None]:
        """The `report` field and the PR body; adds the report's problems to `problems`."""
        if not self.report:
            return None, None
        file = self.worktree / self.report
        if not file.is_file():
            problems.append(self._problem(self.report, self.REPORT_MISSING, f"no report at {self.report}"))
            return {"path": self.report, "missingSections": list(ClaudeMdReport.SECTIONS)}, None
        try:
            parsed = ClaudeMdReport(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as error:
            raise MaintError(f"cannot read {file}: {error}") from error
        missing = parsed.missing()
        if missing:
            problems.append(self._problem(self.report, self.REPORT_SECTIONS, f"missing sections: {', '.join(missing)}"))
            return {"path": self.report, "missingSections": missing}, None
        return {"path": self.report, "missingSections": []}, parsed.pr_body()

    def _problem(self, path: str, reason: str, detail: str) -> dict[str, str]:
        return {"file": path, "reason": reason, "detail": detail}

    def _git(self, *argv: str) -> str:
        try:
            return str(self.process("git", ["--no-optional-locks", "-C", str(self.worktree), "-c", "core.quotepath=false", *argv]).stdout)
        except UnicodeDecodeError as error:
            raise MaintError(f"git {argv[0]} in {self.worktree} printed text that is not UTF-8: {error}") from error
