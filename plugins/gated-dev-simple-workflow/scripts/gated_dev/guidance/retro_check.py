"""What a retrospective changed, compared with the merge base of its base branch."""

import re
from pathlib import Path

from gated_dev.guidance.forbidden_phrases import ForbiddenPhrases
from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_rule import GuidanceRule
from gated_dev.guidance.plugin_notes import PluginNotes
from gated_dev.guidance.worktree_diff import WorktreeDiff
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.proposals.proposals_check import ProposalsCheck
from gated_dev.proposals.proposals_file import ProposalsFile


class RetroCheck:
    """The problems of the retrospective worktree at `top` against `git merge-base HEAD <base_ref>`.

    The working tree counts as it is: committed, uncommitted and untracked (not ignored) files. A base branch that moved
    after the worktree was created does not show its own commits as changes. Allowed are the five guidance role files
    (any change), the report of this run, `<workflow_dir>/maint/log.json` and `<workflow_dir>/config-proposals.json`
    (added or modified); the report must exist, be UTF-8 text and hold a `## Notes for the plugin` section that
    `PluginNotes` accepts. `(manual)` rules keep their id and text (they may move); each new or changed rule carries the
    origin `(retro-<n>: KEY, KEY)` of this run with at least two distinct keys of the corpus, and no forbidden phrase. A
    changed proposals file is judged by `ProposalsCheck`.

    Git is read through `WorktreeDiff`, which writes nothing.
    """

    MIN_KEYS = 2
    LOG = "maint/log.json"

    def __init__(
        self, *, top: str | Path, workflow_dir: str, base_ref: str, corpus_keys: frozenset[str], report: str, run: ProcessRunner.Run
    ) -> None:
        self.top = Path(top)
        self.workflow_dir = workflow_dir.strip("/")
        self.diff = WorktreeDiff(self.top, base_ref, run)
        self.corpus_keys = corpus_keys
        self.report = report
        match = re.fullmatch(rf"{re.escape(self.workflow_dir)}/retro/retro-([1-9]\d*)\.md", report)
        if not match:
            raise LaunchError(f"--report must be {self.workflow_dir}/retro/retro-<n>.md with n >= 1, got {report!r}")
        self.number = int(match[1])

    @property
    def guidance(self) -> str:
        """The repo-relative guidance directory."""
        return f"{self.workflow_dir}/{GuidanceRoles.DIRECTORY}"

    @property
    def proposals(self) -> str:
        """The repo-relative proposals file."""
        return f"{self.workflow_dir}/{ProposalsFile.NAME}"

    def problems(self) -> list[GuidanceProblem]:
        """Paths outside the allowed set first, then the report problems, the rule problems of each role file and the proposals."""
        base = self.diff.merge_base()
        changes = self.diff.changes(base)
        role_files = {f"{self.guidance}/{role}.md" for role in GuidanceRoles.ROLES}
        found = self.diff.outside(changes, free=role_files, kept={self.report, f"{self.workflow_dir}/{self.LOG}", self.proposals})
        found.extend(self._report_problems())
        for role in sorted(GuidanceRoles.ROLES):
            path = f"{self.guidance}/{role}.md"
            if path in changes:
                found.extend(self._rule_problems(role, path, base))
        # A deleted file is already reported as a path problem.
        if changes.get(self.proposals, "D") != "D":
            found.extend(self._proposal_problems(base))
        return found

    def _report_problems(self) -> list[GuidanceProblem]:
        """A missing or unreadable report, else the problems of its plugin notes; earlier reports are not read."""
        if not (self.top / self.report).is_file():
            return [GuidanceProblem(self.report, f"missing report: {self.report}")]
        text = self.diff.new_text(self.report)
        if text is None:
            return [GuidanceProblem(self.report, "not a readable UTF-8 file")]
        return PluginNotes(self.report, text, self.corpus_keys).problems()

    def _rule_problems(self, role: str, path: str, base: str) -> list[GuidanceProblem]:
        old = {rule.id: rule for rule in self._rules(role, path, self.diff.old_text(base, path))}
        new = self._rules(role, path, self.diff.new_text(path))
        new_ids = {rule.id: rule for rule in new}
        found: list[GuidanceProblem] = []
        for rule in old.values():
            if rule.manual and rule.id not in new_ids:
                found.append(GuidanceProblem(path, f"manual rule removed: {rule.id}"))
        for rule in new:
            before = old.get(rule.id)
            if before is not None and before.manual:
                if before.normalised != rule.normalised or not rule.manual:
                    found.append(GuidanceProblem(path, f"manual rule changed: {rule.id}", rule.line))
                continue
            if before is None or before.normalised != rule.normalised:
                found.extend(GuidanceProblem(path, reason, rule.line) for reason in self._new_rule_reasons(rule))
        return found

    def _proposal_problems(self, base: str) -> list[GuidanceProblem]:
        try:
            old = self.diff.old_text(base, self.proposals)
        except UnicodeDecodeError:
            old = None
        return ProposalsCheck(self.proposals, old, self.diff.new_text(self.proposals), self.corpus_keys).problems()

    def _new_rule_reasons(self, rule: GuidanceRule) -> list[str]:
        """Why a new or changed rule may not be written by this run."""
        reasons: list[str] = []
        if rule.retro != self.number:
            reasons.append(f"rule origin must be (retro-{self.number}: KEY, KEY): {rule.id}")
        if rule.retro is not None:
            distinct = list(dict.fromkeys(rule.keys))
            if len(distinct) < self.MIN_KEYS:
                reasons.append(f"too little evidence: {rule.id} names {len(distinct)} ticket(s), at least {self.MIN_KEYS} are needed")
            reasons.extend(f"key not in the corpus: {rule.id}: {key}" for key in distinct if key not in self.corpus_keys)
        reasons.extend(f"forbidden rule: {rule.id}: {case}" for case in ForbiddenPhrases(rule.body).cases())
        return reasons

    def _rules(self, role: str, path: str, text: str | None) -> list[GuidanceRule]:
        return GuidanceFile(path, role, text).rules() if text else []
