"""What a retrospective changed, compared with the merge base of its base branch."""

import re
from pathlib import Path

from gated_dev.guidance.forbidden_phrases import ForbiddenPhrases
from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_rule import GuidanceRule
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.proposals.proposals_check import ProposalsCheck
from gated_dev.proposals.proposals_file import ProposalsFile


class RetroCheck:
    """The problems of the retrospective worktree at `top` against `git merge-base HEAD <base_ref>`.

    The working tree counts as it is: committed, uncommitted and untracked (not ignored) files. A base branch that moved
    after the worktree was created does not show its own commits as changes. Allowed are the five guidance role files
    (any change), the report of this run, `<workflow_dir>/maint/log.json` and `<workflow_dir>/config-proposals.json`
    (added or modified); the report must exist. `(manual)` rules keep their id and text (they may move); each new or
    changed rule carries the origin `(retro-<n>: KEY, KEY)` of this run with at least two distinct keys of the corpus,
    and no forbidden phrase. A changed proposals file is judged by `ProposalsCheck`.

    Git is read through `run` only (`rev-parse`, `merge-base`, `diff`, `ls-files`, `show`).
    """

    MIN_KEYS = 2
    LOG = "maint/log.json"

    def __init__(
        self, *, top: str | Path, workflow_dir: str, base_ref: str, corpus_keys: frozenset[str], report: str, run: ProcessRunner.Run
    ) -> None:
        self.top = Path(top)
        self.workflow_dir = workflow_dir.strip("/")
        self.base_ref = base_ref
        self.corpus_keys = corpus_keys
        self.report = report
        self.run = run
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
        """Paths outside the allowed set first, then a missing report, the rule problems of each role file and the proposals."""
        base = self._merge_base()
        changes = self._changes(base)
        found = [problem for path, status in changes.items() if (problem := self._path_problem(path, status))]
        if not (self.top / self.report).is_file():
            found.append(GuidanceProblem(self.report, f"missing report: {self.report}"))
        for role in sorted(GuidanceRoles.ROLES):
            path = f"{self.guidance}/{role}.md"
            if path in changes:
                found.extend(self._rule_problems(role, path, base))
        # A deleted file is already reported as a path problem.
        if changes.get(self.proposals, "D") != "D":
            found.extend(self._proposal_problems(base))
        return found

    def _merge_base(self) -> str:
        name = self.base_ref.removeprefix("origin/")
        try:
            self._git("rev-parse", "--verify", "--quiet", f"{self.base_ref}^{{commit}}")
        except LaunchError:
            raise LaunchError(f"{self.base_ref} not found; run: git fetch origin {name}") from None
        try:
            return self._git("merge-base", "HEAD", self.base_ref).strip()
        except LaunchError as error:
            raise LaunchError(f"no merge base of HEAD and {self.base_ref} ({error}); run: git fetch origin {name}") from None

    def _changes(self, base: str) -> dict[str, str]:
        """`{path: status}` of the working tree against `base`: `A`, `M`, `D` (or another `git diff` letter), untracked as `A`."""
        changes: dict[str, str] = {}
        fields = self._git("diff", "--name-status", "--no-renames", "-z", base, "--").split("\0")
        for status, path in zip(fields[0::2], fields[1::2], strict=False):
            if status and path:
                changes[path] = status[0]
        for path in self._git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
            if path:
                changes.setdefault(path, "A")
        return dict(sorted(changes.items()))

    def _path_problem(self, path: str, status: str) -> GuidanceProblem | None:
        if path in {f"{self.guidance}/{role}.md" for role in GuidanceRoles.ROLES}:
            return None
        if path in (self.report, f"{self.workflow_dir}/{self.LOG}", self.proposals):
            if status != "D":
                return None
            return GuidanceProblem(path, f"changed outside the allowed paths: {path} (deleted)")
        return GuidanceProblem(path, f"changed outside the allowed paths: {path}")

    def _rule_problems(self, role: str, path: str, base: str) -> list[GuidanceProblem]:
        old = {rule.id: rule for rule in self._rules(role, path, self._old_text(base, path))}
        new = self._rules(role, path, self._new_text(path))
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
            old = self._old_text(base, self.proposals)
        except UnicodeDecodeError:
            old = None
        return ProposalsCheck(self.proposals, old, self._new_text(self.proposals), self.corpus_keys).problems()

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

    def _old_text(self, base: str, path: str) -> str | None:
        """The file at the merge base, or None when it did not exist there."""
        try:
            return self._git("show", f"{base}:{path}")
        except LaunchError:
            return None

    def _new_text(self, path: str) -> str | None:
        try:
            return (self.top / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def _git(self, *argv: str) -> str:
        return str(self.run("git", ["-C", str(self.top), *argv]).stdout)
