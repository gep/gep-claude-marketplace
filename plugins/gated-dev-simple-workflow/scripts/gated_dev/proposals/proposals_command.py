"""`launch.py --apply-proposals`: shows the pending config proposals and carries out the developer's answers."""

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Any

from gated_dev.git_common_dir import GitCommonDir
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.process_runner import ProcessRunner
from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.local_settings import LocalSettings
from gated_dev.proposals.pending_proposals import PendingProposals
from gated_dev.proposals.proposal_answers import ProposalAnswers
from gated_dev.proposals.proposal_key import ProposalKey
from gated_dev.proposals.proposals_file import ProposalsFile


class ProposalsCommand:
    """The proposals of `origin/<base>` (as last fetched, never the working tree) for the main checkout of `project`.

    Nothing is written, not even the lock, before there is an answer. Failures raise `LaunchError`, `MaintError` or `OSError`.
    """

    def __init__(
        self,
        project: TicketProject,
        config: Mapping[str, Any],
        *,
        run: ProcessRunner.Run,
        out: Callable[[str], None],
        err: Callable[[str], None],
        now: Callable[[], datetime],
        is_alive: Callable[[int], bool],
    ) -> None:
        self.project = project
        self.config = config
        self.run = run
        self.out = out
        self.err = err
        self.now = now
        self.is_alive = is_alive
        self.settings = LocalSettings(project)

    def execute(
        self,
        *,
        dry_run: bool = False,
        accept: Sequence[str] = (),
        decline: Sequence[str] = (),
        ask: Callable[[str], str] | None = None,
    ) -> int:
        """Lists the pending proposals and applies the answers: those given, else those `ask` gets. Returns the exit code."""
        answers = self._answers()
        answers.load()
        proposals = PendingProposals(self._text(), self.settings, answers)
        if proposals.ignored:
            self.err(proposals.ignored)
        pending = proposals.pending
        self.out(f"unanswered config proposals: {len(pending)}")
        chosen = {**dict.fromkeys(accept, ProposalAnswers.ACCEPTED), **dict.fromkeys(decline, ProposalAnswers.DECLINED)}
        if ask is not None and not dry_run and not chosen:
            chosen = self._ask(pending, ask)
        else:
            for proposal in pending:
                self.out(self._block(proposal))
        if dry_run:
            return 0
        if not chosen:
            if pending:
                self.out("nothing changed: no answer given")
            return 0
        return self._apply(chosen)

    def _ask(self, pending: Sequence[ConfigProposal], ask: Callable[[str], str]) -> dict[str, str]:
        """The answer per proposal id. End of input ends the questions; Ctrl-C also drops the answers given before it."""
        replies = {"y": ProposalAnswers.ACCEPTED, "n": ProposalAnswers.DECLINED}
        chosen: dict[str, str] = {}
        for proposal in pending:
            self.out(self._block(proposal))
            try:
                reply = ask(f"accept {proposal.id} ({proposal.key})? y = accept, n = decline, Enter = decide later: ")
            except EOFError:
                self.out("")
                break
            except KeyboardInterrupt:
                self.out("")
                return {}
            if answer := replies.get(reply.strip().lower()):
                chosen[proposal.id] = answer
        return chosen

    def _apply(self, chosen: Mapping[str, str]) -> int:
        """Carries out the answers (`accepted` or `declined` per id) to proposals that are still pending."""
        answers = self._answers()
        with answers.locked():
            answers.load()
            pending = {proposal.id: proposal for proposal in PendingProposals(self._text(), self.settings, answers).pending}
            answered = [(pending[wanted], answer) for wanted, answer in chosen.items() if wanted in pending]
            accepted = [proposal for proposal, answer in answered if answer == ProposalAnswers.ACCEPTED]
            # The config first: when recording fails, the config holds the change and it is not asked again.
            notice = self.settings.accept(accepted) if accepted else None
            for proposal, answer in answered:
                answers.record(proposal, answer)
            if answered:
                answers.save()
        if notice:
            self.err(notice)
        for proposal, answer in answered:
            self.out(f"{answer} {proposal.id} ({proposal.key})")
        unknown = [wanted for wanted in chosen if wanted not in pending]
        for wanted in unknown:
            self.err(f"{wanted} is not a pending config proposal: nothing changed for it")
        return 1 if unknown else 0

    def _answers(self) -> ProposalAnswers:
        directory = GitCommonDir(self.project.root, self.run, LaunchError).join("gated-dev", "proposals")
        return ProposalAnswers(directory, self.now, self.is_alive)

    def _text(self) -> str | None:
        """The proposals file of `origin/<base>`, or None when the branch has none."""
        base = BaseBranch(self.project.root, self.run, self.project.resolve_base(ticket={}, config=self.config))
        path = f"{self.config['workflowDir']}/{ProposalsFile.NAME}"
        try:
            return base.show(path)
        except UnicodeDecodeError:
            raise LaunchError(f"{base.ref}:{path} is not a readable UTF-8 file") from None

    def _block(self, proposal: ConfigProposal) -> str:
        """The proposal in full: nothing is shortened, a command stands there exactly as it would run."""
        key, local = ProposalKey(proposal.key), self.settings.value(proposal.key)
        lines = [f"proposal {proposal.id}", f"  key:      {proposal.key}"]
        if key.is_list:
            lines += self._list(key, "current", local)
            lines += self._list(key, "proposed", proposal.proposed)
            lines += self._list(key, "adds", self.settings.missing(proposal))
        else:
            lines += [f"  current:  {'not set' if local is None else self._shown(key, local)}", f"  proposed: {proposal.proposed}"]
        return "\n".join([*lines, f"  evidence: {', '.join(proposal.evidence)}", f"  reason:   {proposal.reason}"])

    def _list(self, key: ProposalKey, name: str, entries: Sequence[str]) -> list[str]:
        if not entries:
            return [f"  {name + ':':<9} none"]
        return [f"  {name}:", *(f"    - {self._shown(key, entry)}" for entry in entries)]

    def _shown(self, key: ProposalKey, value: Any) -> str:
        """The value as it is; as JSON when it would not show as one line of text (local values are not checked for that)."""
        if isinstance(value, str) and value.strip() and not key.hides(value):
            return value
        return json.dumps(value)
