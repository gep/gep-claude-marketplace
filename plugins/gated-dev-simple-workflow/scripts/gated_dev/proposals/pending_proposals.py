"""The proposals this clone still has to answer."""

from functools import cached_property

from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.local_settings import LocalSettings
from gated_dev.proposals.proposal_answers import ProposalAnswers
from gated_dev.proposals.proposals_file import ProposalsFile


class PendingProposals:
    """The proposals file `text` (None: no file) against the local `settings` and the loaded `answers`.

    The file came through the repository, so every entry is checked again: an invalid one is never pending.
    """

    def __init__(self, text: str | None, settings: LocalSettings, answers: ProposalAnswers) -> None:
        self.file = ProposalsFile(text) if text is not None else None
        self.settings = settings
        self.answers = answers

    @cached_property
    def pending(self) -> list[ConfigProposal]:
        """The valid proposals, in file order, that no later one replaces, without an answer and not in the config yet."""
        if self.file is None:
            return []
        valid = [entry for entry in self.file.entries() if not entry.problems()]
        replaced = self.file.superseded(valid)
        return [
            entry
            for entry in valid
            if entry not in replaced and not self.answers.answered(entry.id) and not self.settings.holds(entry)
        ]

    @cached_property
    def ignored(self) -> str | None:
        """One line with what cannot be used of the file, or None."""
        if self.file is None:
            return None
        if problem := self.file.problem():
            reasons = [f"{ProposalsFile.NAME}: {problem}"]
        else:
            reasons = [f"{entry.label}: {problems[0]}" for entry in self.file.entries() if (problems := entry.problems())]
        return f"ignored config proposals: {'; '.join(reasons)}" if reasons else None
