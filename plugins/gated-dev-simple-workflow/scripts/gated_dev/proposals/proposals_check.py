"""What a retrospective did to the proposals file."""

from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.proposal_key import ProposalKey
from gated_dev.proposals.proposals_file import ProposalsFile


class ProposalsCheck:
    """The problems of the proposals file `path`, `new_text` now and `old_text` at the merge base.

    `old_text` is None without an earlier file, `new_text` is None when the file cannot be read as UTF-8. An entry that
    was already there is not judged again (its tickets are of an earlier corpus); every other entry must be valid and
    cite the corpus. A valid earlier entry stays, unchanged, so that a clone that fetches late still sees it; only a
    newer proposal for the same scalar key takes its place.
    """

    def __init__(self, path: str, old_text: str | None, new_text: str | None, corpus_keys: frozenset[str]) -> None:
        self.path = path
        self.old_text = old_text
        self.new_text = new_text
        self.corpus_keys = corpus_keys

    def problems(self) -> list[GuidanceProblem]:
        """The entry problems in file order, then the earlier entries that are gone."""
        if self.new_text is None:
            return [self._problem("not a readable UTF-8 file")]
        file = ProposalsFile(self.new_text)
        if envelope := file.problem():
            return [self._problem(envelope)]
        entries = file.entries()
        earlier = self._earlier()
        return [*self._entry_problems(file, entries, earlier), *self._lost(entries, earlier)]

    def _earlier(self) -> list[ConfigProposal]:
        """The entries of the old file; an unreadable one counts as empty."""
        return ProposalsFile(self.old_text).entries() if self.old_text is not None else []

    def _entry_problems(
        self, file: ProposalsFile, entries: list[ConfigProposal], earlier: list[ConfigProposal]
    ) -> list[GuidanceProblem]:
        known = [entry.raw for entry in earlier]
        superseded = file.superseded(entries)
        found: list[GuidanceProblem] = []
        for entry in entries:
            reasons = [] if entry.raw in known else [*entry.problems(), *entry.corpus_problems(self.corpus_keys)]
            if entry in superseded:
                reasons.append("replaced by a later proposal: remove it")
            found.extend(self._problem(f"{entry.label}: {reason}") for reason in reasons)
        return found

    def _lost(self, entries: list[ConfigProposal], earlier: list[ConfigProposal]) -> list[GuidanceProblem]:
        kept = [entry.raw for entry in entries]
        scalars = [entry.key for entry in entries if entry.key in ProposalKey.SCALARS]
        return [
            self._problem(f"earlier proposal removed or changed: {entry.key}")
            for entry in earlier
            if entry.raw not in kept and not entry.problems() and entry.key not in scalars
        ]

    def _problem(self, reason: str) -> GuidanceProblem:
        return GuidanceProblem(self.path, reason)
