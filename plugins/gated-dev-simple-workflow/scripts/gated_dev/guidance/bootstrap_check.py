"""What a bootstrap session wrote, compared with its base branch."""

from difflib import SequenceMatcher
from pathlib import Path

from gated_dev.guidance.forbidden_phrases import ForbiddenPhrases
from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_rule import GuidanceRule
from gated_dev.guidance.worktree_diff import WorktreeDiff
from gated_dev.launch_error import LaunchError
from gated_dev.maint.protected_text import ProtectedText
from gated_dev.process_runner import ProcessRunner


class BootstrapCheck:
    """The problems of the bootstrap worktree at `top` against `git merge-base HEAD <base_ref>`.

    Allowed are the four guidance role files (any change), the report and `<workflow_dir>/maint/log.json` (added or
    modified). The report must exist with every section of `SECTIONS`; when pull requests were not read (`available` is
    false), `## Sources` must say so. `(manual)` and `retro-<n>` rules of the base keep their id, text and origin (they may
    move to another tier section). Each new or changed rule carries a `(bootstrap: <evidence>)` origin whose paths are in
    the tree of the base and whose pull request numbers are in `prs`, and no forbidden phrase. Unchanged earlier bootstrap
    rules are left alone. The free text before the first rule stays as it is in the base, because the stage agents read it
    too and it carries no evidence: a new role file holds its title and rules only.

    With `files` (the dry run) the guidance files and the report are read below that directory, the base is the head of
    `base_ref` instead of the merge base, and the changed paths of the checkout are not looked at.
    """

    LOG = "maint/log.json"
    REPORT = "bootstrap/report.md"
    SECTIONS = ("Sources", "Rules seeded", "Config proposed", "Not enough evidence")
    NOT_READ = "Pull requests: not read"

    def __init__(
        self,
        *,
        top: str | Path,
        workflow_dir: str,
        base_ref: str,
        available: bool,
        prs: frozenset[int],
        report: str,
        run: ProcessRunner.Run,
        files: str | Path | None = None,
    ) -> None:
        self.workflow_dir = workflow_dir.strip("/")
        self.available = available
        self.prs = prs
        self.report = report
        if report != f"{self.workflow_dir}/{self.REPORT}":
            raise LaunchError(f"--report must be {self.workflow_dir}/{self.REPORT}, got {report!r}")
        self.diff = WorktreeDiff(top, base_ref, run)
        self.dry_run = files is not None
        self.proposed = self.diff if files is None else WorktreeDiff(files, base_ref, run)

    @property
    def guidance(self) -> str:
        """The repo-relative guidance directory."""
        return f"{self.workflow_dir}/{GuidanceRoles.DIRECTORY}"

    def problems(self) -> list[GuidanceProblem]:
        """Paths outside the allowed set first, then the report problems, then the free text and rule problems of each role file."""
        found: list[GuidanceProblem] = []
        if self.dry_run:
            base = self.diff.head()
        else:
            base = self.diff.merge_base()
            role_files = {f"{self.guidance}/{role}.md" for role in GuidanceRoles.ROLES}
            found = self.diff.outside(self.diff.changes(base), free=role_files, kept={self.report, f"{self.workflow_dir}/{self.LOG}"})
        found.extend(self._report_problems())
        for role in sorted(GuidanceRoles.ROLES):
            path = f"{self.guidance}/{role}.md"
            old, new = self.diff.old_text(base, path), self.proposed.new_text(path)
            found.extend(self._free_text_problems(role, path, old, new))
            found.extend(self._rule_problems(role, path, base, old, new))
        return found

    def _report_problems(self) -> list[GuidanceProblem]:
        text = self.proposed.new_text(self.report)
        if text is None:
            return [GuidanceProblem(self.report, f"missing report: {self.report}")]
        sections = self._sections(text)
        found = [GuidanceProblem(self.report, f"report section missing: ## {name}") for name in self.SECTIONS if name not in sections]
        if not self.available and not any(line.startswith(self.NOT_READ) for line in sections.get("Sources", [])):
            found.append(GuidanceProblem(self.report, "report does not say that pull requests were not read"))
        return found

    def _sections(self, text: str) -> dict[str, list[str]]:
        """`{name: lines}` of the `## <name>` sections; fenced code blocks are neither headings nor lines."""
        sections: dict[str, list[str]] = {}
        body: list[str] | None = None
        fence: str | None = None
        for line in text.splitlines():
            match = ProtectedText.FENCE.match(line)
            if fence is not None:
                if match and match[1].startswith(fence) and not match[2].strip():
                    fence = None
            elif match and not (match[1][0] == "`" and "`" in match[2]):
                fence = match[1]
            elif line.startswith("## "):
                body = sections.setdefault(line[3:].rstrip(), [])
            elif body is not None:
                body.append(line)
        return sections

    def _free_text_problems(self, role: str, path: str, old_text: str | None, new_text: str | None) -> list[GuidanceProblem]:
        """Every free text line that is not the same in the base; a changed line is a removed and an added one."""
        old = GuidanceFile(path, role, old_text or "").free_text()
        new = GuidanceFile(path, role, new_text or "").free_text()
        found: list[GuidanceProblem] = []
        matcher = SequenceMatcher(None, [line for _, line in old], [line for _, line in new], autojunk=False)
        for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
            if tag != "equal":
                found.extend(GuidanceProblem(path, f"free text removed: {line.strip()}") for _, line in old[old_start:old_end])
                found.extend(GuidanceProblem(path, f"free text added: {line.strip()}", number) for number, line in new[new_start:new_end])
        return found

    def _rule_problems(self, role: str, path: str, base: str, old_text: str | None, new_text: str | None) -> list[GuidanceProblem]:
        old = {rule.id: rule for rule in self._rules(role, path, old_text)}
        new = self._rules(role, path, new_text)
        new_ids = {rule.id for rule in new}
        found = [
            GuidanceProblem(path, f"{kind} rule removed: {rule.id}")
            for rule in old.values()
            if (kind := self._kept(rule)) and rule.id not in new_ids
        ]
        for rule in new:
            before = old.get(rule.id)
            if before is not None and before.normalised == rule.normalised:
                continue
            kind = self._kept(before) if before is not None else None
            reasons = [f"{kind} rule changed: {rule.id}"] if kind else self._new_rule_reasons(rule, base)
            found.extend(GuidanceProblem(path, reason, rule.line) for reason in reasons)
        return found

    def _kept(self, rule: GuidanceRule) -> str | None:
        """`manual` or `retro` for a rule a bootstrap may not touch, else None."""
        if rule.manual:
            return "manual"
        return "retro" if rule.retro is not None else None

    def _new_rule_reasons(self, rule: GuidanceRule, base: str) -> list[str]:
        """Why a new or changed rule may not be written by this run."""
        reasons: list[str] = []
        if not rule.bootstrap:
            reasons.append(f"rule origin must be (bootstrap: <path or #PR>): {rule.id}")
        for item in dict.fromkeys(rule.evidence):
            if item.startswith("#"):
                if int(item[1:]) not in self.prs:
                    reasons.append(f"pull request not read: {rule.id}: {item}")
            elif not self.diff.exists(base, item):
                reasons.append(f"evidence not found: {rule.id}: {item}")
        reasons.extend(f"forbidden rule: {rule.id}: {case}" for case in ForbiddenPhrases(rule.body).cases())
        return reasons

    def _rules(self, role: str, path: str, text: str | None) -> list[GuidanceRule]:
        return GuidanceFile(path, role, text).rules() if text else []
