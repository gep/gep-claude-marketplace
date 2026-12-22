"""The event of a finished ticket run."""

from collections.abc import Mapping
from typing import Any, ClassVar

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.run_record.run_record import RunRecord
from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_event import TelemetryEvent
from gated_dev.telemetry.telemetry_values import TelemetryValues


class RunEvent(TelemetryEvent):
    """Numbers and known words from a version 2 `RunRecord`, plus `rules`, the number of guidance rules per role.

    Built field by field, never by filtering the record: its ticket, title, branch, reasons, task names, warnings, rule ids
    and times are not read, or only counted.
    """

    NAME = "gated_dev_run_finished"
    RAISED_BY = ("planner", "design", "developer", "riskPaths", "autoMerge")
    # The `stage` values of state.json (references/pipeline-spec.md section 7).
    RUN_STAGES = (
        "spec",
        "design",
        "awaiting_design_choice",
        "plan",
        "awaiting_plan_approval",
        "dev",
        "review",
        "complete",
        "done",
        "addressing_review",
        "merged",
        "aborted",
    )
    KNOWN_STAGES = tuple(dict.fromkeys((*RUN_STAGES, *RunRecord.STAGES, "mode")))
    STOP_STAGES = (*KNOWN_STAGES, TelemetryValues.OTHER)
    FIELDS: ClassVar[tuple[str, ...]] = (
        "pluginVersion",
        "mode",
        "raises.from",
        "raises.to",
        "raises.by",
        "raises.stage",
        "devTier",
        *(f"taskTiers.{tier}" for tier in RunRecord.TIERS),
        "promotions.from",
        "promotions.to",
        "promotions.stage",
        "stages.stage",
        "stages.round",
        "stages.seconds",
        "stages.model",
        "stages.tier",
        "stages.tokens.input",
        "stages.tokens.output",
        "reviewRounds",
        "findings.round",
        "findings.critical",
        "findings.important",
        "findings.minor",
        "findings.verdict",
        *(f"stops.{stage}" for stage in STOP_STAGES),
        "prFeedbackRounds",
        "delivery",
        *(f"guidanceRules.{role}" for role in GuidanceRoles.ROLES),
        *(f"appliedRules.{role}" for role in GuidanceRoles.ROLES),
    )

    def __init__(self, record: RunRecord, rules: Mapping[str, int]) -> None:
        if record.version != RunRecord.VERSION:
            raise TelemetryError(f"run.json is version {record.version}; only version {RunRecord.VERSION} is sent")
        self.record = record
        self.rules = rules
        self.values = TelemetryValues()

    def properties(self) -> dict[str, Any]:
        record, values = self.record, self.values
        applied = record.guidance["applied"]
        return {
            "pluginVersion": values.version(record.plugin_version),
            "mode": values.choice(record.mode, RunRecord.MODES),
            "raises": [self._raise(entry) for entry in record.mode_history],
            "devTier": values.choice(record.dev_tier, RunRecord.TIERS),
            "taskTiers": self._task_tiers(),
            "promotions": [self._promotion(entry) for entry in record.dev_tier_history],
            "stages": [self._stage(entry) for entry in record.stages],
            "reviewRounds": values.count(record.review_rounds),
            "findings": [self._findings(entry) for entry in record.findings],
            "stops": self._stops(),
            "prFeedbackRounds": values.count(record.pr_feedback_rounds),
            "delivery": values.choice(record.delivery, RunRecord.DELIVERIES),
            "guidanceRules": values.counts(self.rules, GuidanceRoles.ROLES),
            "appliedRules": {role: len(applied.get(role, [])) for role in GuidanceRoles.ROLES},
        }

    def _raise(self, entry: Mapping[str, Any]) -> dict[str, Any]:
        choice = self.values.choice
        return {
            "from": choice(entry.get("from"), RunRecord.MODES),
            "to": choice(entry.get("to"), RunRecord.MODES),
            "by": choice(entry.get("by"), self.RAISED_BY),
            "stage": choice(entry.get("stage"), self.KNOWN_STAGES),
        }

    def _task_tiers(self) -> dict[str, int]:
        """The number of tasks per tier; a task with an unknown tier is not counted."""
        tiers = [task["tier"] for task in self.record.tasks]
        return {tier: tiers.count(tier) for tier in RunRecord.TIERS}

    def _promotion(self, entry: Mapping[str, Any]) -> dict[str, Any]:
        choice = self.values.choice
        return {
            "from": choice(entry.get("from"), RunRecord.TIERS),
            "to": choice(entry.get("to"), RunRecord.TIERS),
            "stage": choice(entry.get("stage"), self.KNOWN_STAGES),
        }

    def _stage(self, entry: Mapping[str, Any]) -> dict[str, Any]:
        values, tokens = self.values, entry["tokens"]
        return {
            "stage": values.choice(entry["stage"], RunRecord.STAGES),
            "round": values.count(entry["round"]),
            "seconds": values.seconds(entry["startedAt"], entry["finishedAt"]),
            "model": values.model(entry["model"]),
            "tier": values.choice(entry["tier"], RunRecord.TIERS),
            "tokens": None if tokens is None else values.counts(tokens, RunRecord.TOKEN_KEYS),
        }

    def _findings(self, entry: Mapping[str, Any]) -> dict[str, Any]:
        values = self.values
        return {
            **values.counts(entry, ("round", *RunRecord.COUNT_KEYS)),
            "verdict": values.choice(entry["verdict"], RunRecord.VERDICTS),
        }

    def _stops(self) -> dict[str, int]:
        """The stops per known stage that has any, in the order of `STOP_STAGES`; every other stage is summed into `other`."""
        stops: dict[str, int] = {}
        for stage, n in self.record.decisions["byStage"].items():
            name = self.values.choice(stage, self.KNOWN_STAGES) or TelemetryValues.OTHER
            stops[name] = stops.get(name, 0) + n
        return {stage: stops[stage] for stage in self.STOP_STAGES if stage in stops}
