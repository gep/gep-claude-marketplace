"""The audit table over the finished tickets."""

from gated_dev.audit.audit_ticket import AuditTicket
from gated_dev.audit.step_audit import StepAudit
from gated_dev.audit.step_use import StepUse
from gated_dev.run_record.run_record import RunRecord


class ScaffoldingAudit:
    """One row per stage, mode and tier that any ticket used; `tickets` is newest first."""

    HEADER = ("| Step | Runs | Time | Tokens in / out | Changed | Result |", "| --- | --- | --- | --- | --- | --- |")
    ORDER = (("stage", RunRecord.STAGES), ("mode", RunRecord.MODES), ("tier", RunRecord.TIERS))

    def __init__(self, tickets: list[AuditTicket], window: int) -> None:
        self.tickets = tickets
        self.window = window

    def table(self) -> str:
        """The Markdown table; the header alone without tickets."""
        uses: dict[tuple[str, str], list[StepUse]] = {}
        for ticket in self.tickets:
            for use in ticket.uses():
                uses.setdefault((use.group, use.name), []).append(use)
        lines = list(self.HEADER)
        for group, names in self.ORDER:
            for name in names:
                if (group, name) not in uses:
                    continue
                audit = StepAudit(uses[(group, name)], self.window)
                lines.append(f"| {' | '.join([f'{group} {name}', *audit.cells, audit.result])} |")
        return "\n".join(lines)
