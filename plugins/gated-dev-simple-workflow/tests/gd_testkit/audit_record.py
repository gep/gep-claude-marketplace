"""A valid run.json for the audit tests."""

import copy
import json
from datetime import UTC, datetime, timedelta

from gated_dev.run_record.run_record import RunRecord


class AuditRecord:
    """A version 2 record of a medium ticket (plan, dev on `workhorse`, one empty review), with any key overridden.

    `stages` entries are a stage name or a dict with `stage` and, optionally, `tier`, `tokens` and `minutes`
    (default 10); they run one after the other. `v1_text` is the version 1 form: no `stages`, no `guidance.applied`.
    """

    START = datetime(2026, 11, 1, 9, 0, 0, tzinfo=UTC)
    TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
    STAGES = ("plan", {"stage": "dev", "tier": "workhorse"}, "review")

    def __init__(self, ticket: str = "PROJ-1", *, stages: tuple | list = STAGES, **overrides: object) -> None:
        self._data = {
            "version": 2,
            "ticket": ticket,
            "title": f"Title of {ticket}",
            "baseBranch": "main",
            "startedAt": "2026-11-01T09:00:00Z",
            "completedAt": "2026-11-01T12:00:00Z",
            "mode": "medium",
            "modeHistory": [],
            "planAutoApproved": False,
            "design": copy.deepcopy(RunRecord.DESIGN_DEFAULT),
            "delivery": "pr",
            "devTier": "workhorse",
            "tasks": [],
            "devTierHistory": [],
            "reviewRounds": 1,
            "findings": [self.finding()],
            "decisions": {"count": 0, "byStage": {}},
            "warnings": [],
            "prFeedbackRounds": 0,
            "stages": self._stages(stages),
            "guidance": {"commit": None, "files": [], "applied": {}},
            "pluginVersion": "1.0.0",
        }
        self._data.update(overrides)

    def finding(self, critical: int = 0, important: int = 0, minor: int = 0, verdict: str | None = "PASS", number: int = 1) -> dict:
        """One entry of `findings`."""
        return {"round": number, "critical": critical, "important": important, "minor": minor, "verdict": verdict}

    def text(self) -> str:
        return json.dumps(self._data, indent=2) + "\n"

    def v1_text(self) -> str:
        data = {key: value for key, value in self._data.items() if key != "stages"}
        data["version"] = 1
        data["guidance"] = {key: value for key, value in data["guidance"].items() if key != "applied"}
        return json.dumps(data, indent=2) + "\n"

    def record(self) -> RunRecord:
        return RunRecord(self.text())

    def v1_record(self) -> RunRecord:
        return RunRecord(self.v1_text())

    def _stages(self, stages: tuple | list) -> list[dict]:
        entries = []
        moment = self.START
        rounds: dict[str, int] = {}
        for spec in stages:
            spec = {"stage": spec} if isinstance(spec, str) else spec
            finished = moment + timedelta(minutes=spec.get("minutes", 10))
            rounds[spec["stage"]] = rounds.get(spec["stage"], 0) + 1
            entries.append(
                {
                    "stage": spec["stage"],
                    "round": rounds[spec["stage"]],
                    "startedAt": moment.strftime(self.TIME_FORMAT),
                    "finishedAt": finished.strftime(self.TIME_FORMAT),
                    "model": None,
                    "tier": spec.get("tier"),
                    "tokens": spec.get("tokens"),
                }
            )
            moment = finished
        return entries
