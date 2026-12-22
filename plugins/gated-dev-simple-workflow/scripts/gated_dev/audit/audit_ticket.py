"""The steps of one finished ticket, from its run record."""

from datetime import datetime

from gated_dev.audit.design_recommendation import DesignRecommendation
from gated_dev.audit.step_use import StepUse
from gated_dev.run_record.run_record import RunRecord


class AuditTicket:
    """One run record and, for a ticket whose design stage ran, the text of its design.md.

    A record without stage runs (version 1, or `stages: []`) does not say how often a stage or tier ran or what it cost;
    its decisions, findings, raises and tier moves are kept.
    """

    SEVERITIES = RunRecord.COUNT_KEYS

    def __init__(self, record: RunRecord, design: str | None = None) -> None:
        self.record = record
        self.design = design

    def uses(self) -> list[StepUse]:
        """One use per stage, mode and tier of the ticket, in the order of the record's stages, modes and tiers."""
        stages = self.record.stages
        return [*self._stage_uses(stages), *self._mode_uses(stages), *self._tier_uses(stages)]

    def _stage_uses(self, stages: list[dict]) -> list[StepUse]:
        uses = []
        ran = set() if stages else self._stages_without_runs()
        for name in RunRecord.STAGES:
            entries = [entry for entry in stages if entry["stage"] == name]
            if entries or name in ran:
                uses.append(self._use("stage", name, entries, self._stage_changes(name), complete=bool(stages)))
        return uses

    def _stages_without_runs(self) -> set[str]:
        """The stages a record without stage runs shows to have run."""
        ran = {"plan", "dev"}
        if self.record.mode == "heavy":
            ran.add("spec")
        if self.record.design["ran"]:
            ran.add("design")
        if self.record.review_rounds > 0:
            ran.add("review")
        return ran

    def _use(self, group: str, name: str, entries: list[dict], changes: dict | None, *, complete: bool) -> StepUse:
        """A use from its stage runs; without any in the record the numbers are unknown."""
        return StepUse(
            group,
            name,
            runs=len(entries) if complete else None,
            seconds=self._seconds(entries) if complete else None,
            tokens=tuple(entry["tokens"] for entry in entries) if complete else None,
            changes=changes,
            complete=complete,
        )

    def _seconds(self, entries: list[dict]) -> int:
        return sum(int((datetime.fromisoformat(e["finishedAt"]) - datetime.fromisoformat(e["startedAt"])).total_seconds()) for e in entries)

    def _stage_changes(self, name: str) -> dict[str, int | None] | None:
        if name == "spec":
            return {"decisions": self.record.decisions["byStage"].get("spec", 0)}
        if name == "design":
            return self._design_changes()
        if name == "review":
            return self._review_changes()
        return None

    def _design_changes(self) -> dict[str, int | None]:
        design = self.record.design
        chosen = design["concept"]
        recommended = DesignRecommendation(self.design or "").concept
        other = int(chosen.strip().upper() != recommended) if chosen and recommended else None
        return {"other concept": other, "revisions": design["revisions"]}

    def _review_changes(self) -> dict[str, int | None]:
        """The findings by severity over all rounds; a zero is unknown when a review could not be read."""
        findings = self.record.findings
        read = bool(findings) and all(entry["verdict"] is not None for entry in findings)
        changes: dict[str, int | None] = {}
        for severity in self.SEVERITIES:
            total = sum(entry[severity] for entry in findings)
            changes[severity] = total if total or read else None
        changes["rounds"] = self.record.review_rounds
        return changes

    def _mode_uses(self, stages: list[dict]) -> list[StepUse]:
        history = self.record.mode_history
        final = self.record.mode
        named = {final, *(entry.get(end) for entry in history for end in ("from", "to"))}
        uses = []
        for mode in RunRecord.MODES:
            if mode not in named:
                continue
            entries = stages if mode == final else []  # the whole time and tokens count for the mode the ticket ended in
            changes = {f"raised {end}": sum(entry.get(end) == mode for entry in history) for end in ("from", "to")}
            uses.append(
                StepUse(
                    "mode",
                    mode,
                    runs=1,
                    seconds=self._seconds(entries) if stages else None,
                    tokens=tuple(entry["tokens"] for entry in entries) if stages else None,
                    changes=changes,
                    complete=bool(stages),
                )
            )
        return uses

    def _tier_uses(self, stages: list[dict]) -> list[StepUse]:
        moves = self._tier_moves()
        if stages:
            ran = {entry["tier"] for entry in stages}
        else:
            ran = {self.record.dev_tier, *(task["tier"] for task in self.record.tasks)}
        named = ran | {tier for move in self.record.dev_tier_history for tier in (move.get("from"), move.get("to"))}
        uses = []
        for tier in RunRecord.TIERS:
            if tier not in named:
                continue
            entries = [entry for entry in stages if entry["tier"] == tier]  # only dev stages have a tier
            uses.append(self._use("tier", tier, entries, moves[tier], complete=bool(stages)))
        return uses

    def _tier_moves(self) -> dict[str, dict[str, int]]:
        """Per tier, how often the history moves a run from and to it, up or down."""
        keys = ("promoted from", "promoted to", "demoted from", "demoted to")
        moves = {tier: dict.fromkeys(keys, 0) for tier in RunRecord.TIERS}
        rank = {tier: index for index, tier in enumerate(reversed(RunRecord.TIERS))}  # pawn lowest
        for move in self.record.dev_tier_history:
            start, end = move.get("from"), move.get("to")
            if start not in rank or end not in rank or start == end:
                continue
            kind = "promoted" if rank[end] > rank[start] else "demoted"
            moves[start][f"{kind} from"] += 1
            moves[end][f"{kind} to"] += 1
        return moves
