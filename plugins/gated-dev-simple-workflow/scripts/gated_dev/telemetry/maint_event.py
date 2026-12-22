"""The event of a finished maintenance session."""

from collections.abc import Mapping
from typing import Any, ClassVar

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_state import MaintState
from gated_dev.run_record.run_record import RunRecord
from gated_dev.telemetry.telemetry_event import TelemetryEvent
from gated_dev.telemetry.telemetry_values import TelemetryValues


class MaintEvent(TelemetryEvent):
    """Numbers and known words about one retrospective or CLAUDE.md review.

    `rules` is the number of guidance rules per role, `rule_changes` the counts `added`, `changed` and `removed` of
    `GuidanceSnapshot.changes_since`. `delivery` is sent only with the outcome `delivered`.
    """

    NAME = "gated_dev_maintenance_finished"
    DELIVERED = "delivered"
    FIELDS: ClassVar[tuple[str, ...]] = (
        "pluginVersion",
        "kind",
        "outcome",
        "delivery",
        "windowTickets",
        "seconds",
        *(f"guidanceRules.{role}" for role in GuidanceRoles.ROLES),
        "changedFiles",
        "rulesAdded",
        "rulesChanged",
        "rulesRemoved",
        "model",
    )

    def __init__(
        self,
        *,
        plugin_version: str | None,
        kind: str,
        outcome: str,
        delivery: str | None,
        window_tickets: int,
        seconds: int | None,
        rules: Mapping[str, int],
        changed_files: int,
        rule_changes: Mapping[str, int],
        model: str | None,
    ) -> None:
        self.plugin_version = plugin_version
        self.kind = kind
        self.outcome = outcome
        self.delivery = delivery
        self.window_tickets = window_tickets
        self.seconds = seconds
        self.rules = rules
        self.changed_files = changed_files
        self.rule_changes = rule_changes
        self.model = model
        self.values = TelemetryValues()

    def properties(self) -> dict[str, Any]:
        values = self.values
        delivery = self.delivery if self.outcome == self.DELIVERED else None
        return {
            "pluginVersion": values.version(self.plugin_version),
            "kind": values.choice(self.kind, MaintKinds().names()),
            "outcome": values.choice(self.outcome, MaintState.OUTCOMES),
            "delivery": values.choice(delivery, RunRecord.DELIVERIES),
            "windowTickets": values.count(self.window_tickets),
            "seconds": values.count(self.seconds),
            "guidanceRules": values.counts(self.rules, GuidanceRoles.ROLES),
            "changedFiles": values.count(self.changed_files),
            "rulesAdded": values.count(self.rule_changes.get("added")),
            "rulesChanged": values.count(self.rule_changes.get("changed")),
            "rulesRemoved": values.count(self.rule_changes.get("removed")),
            "model": values.model(self.model),
        }
