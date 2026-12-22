"""The run records of the finished tickets, read from the base branch."""

from collections.abc import Callable

from gated_dev.audit.audit_ticket import AuditTicket
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.ticket_corpus import TicketCorpus
from gated_dev.run_record.run_record import RunRecord
from gated_dev.run_record.run_record_error import RunRecordError


class AuditRecords:
    """The tickets of `corpus` as `AuditTicket`s; everything is read from git objects of `base`, nothing is written."""

    DESIGN = "design.md"

    def __init__(self, base: BaseBranch, corpus: TicketCorpus, warn: Callable[[str], None]) -> None:
        self.base = base
        self.corpus = corpus
        self.warn = warn

    def tickets(self) -> list[AuditTicket]:
        """Newest first. A record that `RunRecord` rejects is skipped with one warning."""
        found = []
        for ticket in reversed(self.corpus.tickets()):
            directory = f"{self.corpus.tickets_dir}/{ticket['key']}"
            text = self.base.show(f"{directory}/{TicketCorpus.RECORD}")
            if text is None:  # the ticket directory is there, its run.json was removed again
                continue
            try:
                record = RunRecord(text)
            except RunRecordError as error:
                self.warn(f"warning: {ticket['key']}: {TicketCorpus.RECORD} not read ({' '.join(str(error).split())})")
                continue
            design = self.base.show(f"{directory}/{self.DESIGN}") if record.design["ran"] else None
            found.append(AuditTicket(record, design))
        return found
