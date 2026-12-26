"""Builds and writes the run record (run.json) of a ticket from its state.json and git history."""

import copy
import json
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.launch_error import LaunchError
from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.applied_guidance import AppliedGuidance
from gated_dev.run_record.path_scrubber import PathScrubber
from gated_dev.run_record.review_file import ReviewFile
from gated_dev.run_record.review_history import ReviewHistory
from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.run_record.stage_runs import StageRuns
from gated_dev.ticket_key import TicketKey


class RunRecordWriter:
    """Derives the run record from `state.json` and the repository and writes it next to the state file."""

    FILE = "run.json"
    SEEDED_STAGE = "preflight"
    TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
    MODE_FIELDS = ("from", "to", "by", "stage", "reason")
    TIER_FIELDS = ("from", "to", "stage", "task", "reason")
    WARNING_FIELDS = ("stage", "command", "reason", "file")
    FEEDBACK = re.compile(r"pr-feedback-\d+\.md")
    STAGE_FILES = (("spec.md", "spec"), ("design.md", "design"), ("plan.md", "plan"), ("dev-report.md", "dev"), ("review.md", "review"))

    def __init__(
        self,
        state_path: Path,
        *,
        run: ProcessRunner.Run,
        plugin_json: Path,
        now: Callable[[], datetime],
        home: str | None,
    ) -> None:
        self.state_path = Path(state_path)
        self.run = run
        self.plugin_json = Path(plugin_json)
        self.now = now
        self.home = home

    def build(self) -> dict:
        """The record as a dict in the key order of RunRecord.KEYS, with `completedAt` set to now; paths scrubbed.

        Raises RunRecordError (a bad state.json, a git failure).
        """
        state = self._state()
        try:
            return self._record(state)
        except LaunchError as error:
            raise RunRecordError(str(error)) from error

    def write(self) -> tuple[str, Path]:
        """Writes run.json unless the file already holds the same record; returns ("written" | "unchanged", its path).

        The comparison is on parsed data and ignores `completedAt`, so a re-run keeps the file (and a formatter's whitespace).
        """
        record = self.build()
        text = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
        RunRecord(text)  # a writer bug must never leave an unreadable file behind
        path = self.state_path.parent / self.FILE
        if self._existing(path) == self._without_time(record):
            return "unchanged", path
        path.write_text(text, encoding="utf-8")
        return "written", path

    def relative_file(self) -> str:
        """The repo-relative path of run.json (what `git add` takes)."""
        try:
            return self._prefix() + self.FILE
        except LaunchError as error:
            raise RunRecordError(str(error)) from error

    def _existing(self, path: Path) -> dict | None:
        try:
            return self._without_time(RunRecord(path.read_text(encoding="utf-8")).data())
        except (OSError, ValueError, RunRecordError):
            return None

    def _without_time(self, record: dict) -> dict:
        return {key: value for key, value in record.items() if key != "completedAt"}

    def _state(self) -> dict:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise RunRecordError(f"state.json: cannot read {self.state_path.name}: {error}") from error
        if not isinstance(state, dict):
            raise RunRecordError("state.json: not a JSON object")
        for key in ("ticket", "title", "baseBranch"):
            if not isinstance(state.get(key), str):
                raise RunRecordError(f"state.json: {key}: expected string")
        return state

    def _git(self, *args: str) -> str:
        return str(self.run("git", ["-C", str(self.state_path.parent), *args]).stdout).strip()

    def _prefix(self) -> str:
        return self._git("rev-parse", "--show-prefix")

    def _record(self, state: dict) -> dict:
        top = self._git("rev-parse", "--show-toplevel")
        prefix = self._prefix()
        rounds = ReviewHistory(top, f"{prefix}review.md", state.get("baseRef") or f"origin/{state['baseBranch']}", self.run).rounds()
        findings = [{"round": n, **review.counts(), "verdict": review.verdict} for n, review in enumerate(rounds, start=1)]
        record = {
            "version": RunRecord.VERSION,
            "ticket": state["ticket"],
            "title": state["title"],
            "baseBranch": state["baseBranch"],
            "startedAt": state.get("startedAt"),
            "completedAt": self.now().strftime(self.TIME_FORMAT),
            "mode": state.get("mode") or "heavy",
            "modeHistory": self._entries(state.get("modeHistory"), self.MODE_FIELDS),
            "planAutoApproved": state.get("planAutoApproved") is True,
            "design": self._design(state.get("design")),
            "delivery": "merge" if state.get("autoMerge") is True else "pr",
            "devTier": state.get("devTier"),
            "tasks": self._tasks(state.get("taskTiers")),
            "devTierHistory": self._entries(state.get("devTierHistory"), self.TIER_FIELDS),
            "reviewRounds": len(findings),
            "findings": findings,
            "decisions": self._decisions(state.get("decisions")),
            "preflight": self._preflight(state.get("decisions")),
            "warnings": self._entries(state.get("warnings"), self.WARNING_FIELDS),
            "prFeedbackRounds": self._feedback_rounds(top, prefix),
            "stages": StageRuns(state.get("stageRuns")).stages(),
            "guidance": {"commit": state.get("guidanceCommit"), "files": sorted(set(state.get("guidanceFiles") or [])), "applied": self._applied(top, prefix, rounds)},
            "pluginVersion": json.loads(self.plugin_json.read_text(encoding="utf-8"))["version"],
        }
        return PathScrubber(top, self.home).value(self._rebased(record, state.get("worktree"), top))

    def _applied(self, top: str, prefix: str, rounds: list[ReviewFile]) -> dict[str, list[str]]:
        """The rule ids per role from the `## Guidance applied` sections of the stage files committed at HEAD.

        For `review` the sections of every committed round count, so an earlier round's ids stay when the last one says `None`.
        """
        listing = ["ls-tree", "-r", "--name-only", "HEAD", *(["--", prefix] if prefix else [])]
        present = set(str(self.run("git", ["-C", top, *listing]).stdout).splitlines())
        texts: dict[str, list[str]] = {role: [] for role in GuidanceRoles.ROLES}
        for name, role in self.STAGE_FILES:
            if f"{prefix}{name}" in present:
                texts[role].append(str(self.run("git", ["-C", top, "show", f"HEAD:{prefix}{name}"]).stdout))
        texts["review"].extend(review.text for review in rounds)
        applied = {}
        for role in GuidanceRoles.ROLES:
            ids = {rule for text in texts[role] for rule in AppliedGuidance(text, role).ids()}
            if ids:
                applied[role] = sorted(ids, key=lambda rule: TicketKey(rule).sort_key())
        return applied

    def _rebased(self, record: dict, worktree: object, top: str) -> dict:
        """The record with the state's worktree path replaced by the repository path (they differ through symlinks)."""
        if not isinstance(worktree, str) or not worktree.rstrip("/") or worktree.rstrip("/") == top:
            return record
        old, new = json.dumps(worktree.rstrip("/"))[1:-1], json.dumps(top)[1:-1]
        return json.loads(json.dumps(record).replace(old, new))

    def _entries(self, entries: Any, fields: tuple[str, ...]) -> list[dict]:
        """The entries of a state list reduced to `fields` (when present); the time of the entry is dropped."""
        if not isinstance(entries, list):
            return []
        return [{key: entry[key] for key in fields if entry.get(key) is not None} for entry in entries if isinstance(entry, dict)]

    def _design(self, design: Any) -> dict:
        """The `design` object of the record from `state.design`; anything unusable reads as "no design"."""
        if not isinstance(design, dict):
            return copy.deepcopy(RunRecord.DESIGN_DEFAULT)
        concept = design.get("concept")
        revisions = design.get("revisions")
        ran = design.get("needed") is True and isinstance(concept, str) and bool(concept)
        return {
            "ran": ran,
            "concept": concept if ran else None,
            "revisions": revisions if type(revisions) is int and revisions >= 0 else 0,
            "autoApproved": design.get("autoApproved") is True,
        }

    def _tasks(self, tiers: Any) -> list[dict]:
        if not isinstance(tiers, dict):
            return []
        return [{"task": task, "tier": tiers[task]} for task in sorted(tiers, key=lambda t: TicketKey(t).sort_key())]

    def _decisions(self, decisions: Any) -> dict:
        """The stops for the developer by stage; a seeded answer was given before the run and is none."""
        by_stage: dict[str, int] = {}
        for entry in decisions if isinstance(decisions, list) else []:
            stage = entry.get("stage") if isinstance(entry, dict) else None
            if stage == self.SEEDED_STAGE:
                continue
            key = stage if isinstance(stage, str) and stage else "unknown"
            by_stage[key] = by_stage.get(key, 0) + 1
        return {"count": sum(by_stage.values()), "byStage": dict(sorted(by_stage.items()))}

    def _preflight(self, decisions: Any) -> dict:
        """The counts of the seeded answers; `reopened` counts a seeded question once, however many entries reopen it."""
        entries = [entry for entry in decisions if isinstance(entry, dict)] if isinstance(decisions, list) else []
        seeded = [entry for entry in entries if entry.get("stage") == self.SEEDED_STAGE]
        questions = {entry["question"] for entry in seeded if isinstance(entry.get("question"), str)}
        named = (entry.get("reopens") for entry in entries if entry.get("stage") != self.SEEDED_STAGE)
        return {
            "seeded": len(seeded),
            "provisional": sum(1 for entry in seeded if entry.get("provisional") is True),
            "reopened": len(questions.intersection(name for name in named if isinstance(name, str))),
        }

    def _feedback_rounds(self, top: str, prefix: str) -> int:
        files = str(self.run("git", ["-C", top, "ls-files", "--", prefix or "."]).stdout).splitlines()
        return sum(1 for name in files if name.startswith(prefix) and self.FEEDBACK.fullmatch(name[len(prefix) :]))
