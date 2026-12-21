"""The due check: whether a maintenance session of a kind should run now."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gated_dev.maint.ticket_corpus import TicketCorpus


class DueCheck:
    """Decides from the committed log, the local state and the ticket corpus whether a kind is due. It never writes.

    A kind whose table entry has `id: number` counts completed tickets: it is due when at least `every` tickets came into the
    base branch since the later of the log's last `baseCommit` and the state's last covering run (`covered.baseCommit`). While
    the committed log has no entry of a kind that has the setting `firstAfter`, that number is the threshold instead of `every`.
    A kind with `id: date` is due when no run exists or the last run (the later of the log's last `at` and the state's last
    covering `finishedAt`) is at least `everyDays` days old.

    A `once` kind is due while the committed log has no entry of it. The state's covering run does not count, so a run whose
    PR was closed without a merge does not block a new one. Its report always has `lastAt` and `report` (of the last log
    entry, or None) and `guidanceDir`: whether `<workflowDir>/guidance/` has a file on the base branch.

    Whatever the kind: `enabled: false` is never due (and neither git nor `gh` is asked); an unfinished launch younger than
    `MaintState.STALE_HOURS` or a PR that `pr_state` reports `OPEN` blocks. A `pr_state` that answers None (`gh` failed) does not
    block; one warning line goes to `err`. `pr_state` takes the PR URL and returns its state text or None.
    """

    OPEN = "OPEN"
    DAY = timedelta(days=1)

    def __init__(
        self,
        *,
        kinds: MaintKinds,
        config: Mapping[str, Any],
        log: MaintLog,
        state: MaintState,
        corpus: TicketCorpus,
        now: Callable[[], datetime],
        pr_state: Callable[[str], str | None],
        err: Callable[[str], None],
    ) -> None:
        self.kinds = kinds
        self.config = config
        self.log = log
        self.state = state
        self.corpus = corpus
        self.now = now
        self.pr_state = pr_state
        self.err = err

    def settings(self, kind: str) -> dict[str, Any]:
        """The settings of `kind` from the config."""
        return self.kinds.settings(kind, self.config)

    def running(self, kind: str) -> dict[str, Any] | None:
        """The launch of `kind` that has not finished and is younger than the stale limit, or None."""
        return self.state.running(kind)

    def pr_open(self, kind: str) -> bool:
        """Whether the PR recorded in the state for `kind` is open. Not asked without a recorded PR; None from `pr_state` is no."""
        url = self.state.kind(kind)["prUrl"]
        if not url:
            return False
        answer = self.pr_state(url)
        if answer is None:
            self.err(f"warning: cannot read the state of {url} (gh failed); treating the {kind} PR as not open")
            return False
        return answer.upper() == self.OPEN

    def blocked(self, kind: str) -> str | None:
        """`running` or `pr-open` when a session of `kind` is under way, else None. Reads only the state (and `pr_state`)."""
        if self.running(kind) is not None:
            return "running"
        if self.pr_open(kind):
            return "pr-open"
        return None

    def window(self, kind: str) -> dict[str, Any]:
        """What the next session covers: `{"from": <commit hash or None>}` (a count kind) or `{"since": <ISO time>}` (a date kind).

        The count window starts at the later of the log's and the state's last `baseCommit`; the date window at the earlier of
        `now - everyDays` and the last run, so a long gap is covered in full.
        """
        if self._counts(kind):
            return {"from": self._window_start(kind)}
        last = self._last_run(kind)
        since = self.now() - self.settings(kind)["everyDays"] * self.DAY
        return {"since": LockedStateFile.iso(min(since, last) if last is not None else since)}

    def check(self, kind: str) -> dict[str, Any]:
        """The due report of `kind`: `kind`, `due`, `reason`, `enabled`, `running`, `prOpen` and the numbers of its rule."""
        settings = self.settings(kind)
        enabled = bool(settings.get("enabled", True))
        report: dict[str, Any] = {"kind": kind, "due": False, "reason": "", "enabled": enabled, "running": False, "prOpen": False}
        if not enabled:
            report["reason"] = f"disabled ({self.kinds.config_key(kind)}.enabled is false)"
            return report
        once = self.kinds.spec(kind).get("once", False)
        if once:
            report.update(self._once_fields(kind))
        stale = self.state.stale_launch(kind)
        if stale is not None:
            report["staleLaunch"] = stale["launchedAt"]
        blocked = self.blocked(kind)
        if blocked is not None:
            report["running" if blocked == "running" else "prOpen"] = True
            report["reason"] = blocked
            return report
        if once:
            report.update(self._once_rule(report))
        else:
            report.update(self._count_rule(kind, settings) if self._counts(kind) else self._date_rule(kind, settings))
        return report

    def _counts(self, kind: str) -> bool:
        return self.kinds.spec(kind)["id"] == "number"

    def _count_rule(self, kind: str, settings: Mapping[str, Any]) -> dict[str, Any]:
        since = self._window_start(kind)
        found = len(self.corpus.tickets(from_commit=since))
        every = settings["every"]
        first = "firstAfter" in settings and self.log.last(kind) is None
        needed = settings["firstAfter"] if first else every
        where = f"since {since[:7]}" if since else "in the whole history"
        due = found >= needed
        reason = f"{found} completed tickets {where}, {'at least' if due else 'fewer than'} {needed}"
        if first:
            reason += f" ({self.kinds.config_key(kind)}.firstAfter: no retrospective yet)"
        return {"due": due, "reason": reason, "tickets": found, "every": every, "needed": needed, "since": since}

    def _date_rule(self, kind: str, settings: Mapping[str, Any]) -> dict[str, Any]:
        every = settings["everyDays"]
        last = self._last_run(kind)
        if last is None:
            return {"due": True, "reason": "no run yet", "lastAt": None, "ageDays": None, "everyDays": every}
        age = self.now() - last
        due = age >= every * self.DAY
        reason = f"last run {age / self.DAY:.1f} days ago, {'at least' if due else 'less than'} {every}"
        return {"due": due, "reason": reason, "lastAt": LockedStateFile.iso(last), "ageDays": round(age / self.DAY, 2), "everyDays": every}

    def _once_fields(self, kind: str) -> dict[str, Any]:
        """`lastAt`, `report` and `guidanceDir` of a `once` kind: the log's last entry and the guidance on the base branch."""
        entry = self.log.last(kind)
        base = self.corpus.base
        directory = f"{self.config['workflowDir']}/{GuidanceRoles.DIRECTORY}"
        return {
            "lastAt": LockedStateFile.iso(self._moment(entry["at"])) if entry else None,
            "report": entry["report"] if entry else None,
            "guidanceDir": bool(base.tree_files(directory, at=base.head())),
        }

    def _once_rule(self, fields: Mapping[str, Any]) -> dict[str, Any]:
        if fields["lastAt"] is None:
            return {"due": True, "reason": "no run yet"}
        return {"due": False, "reason": f"already ran on {fields['lastAt']} ({fields['report']})"}

    def _window_start(self, kind: str) -> str | None:
        """The later of the log's last `baseCommit` and the state's covering `baseCommit`, as a full hash; None for neither."""
        entry = self.log.last(kind)
        covered = self.state.kind(kind)["covered"]
        found = [
            (source, self.corpus.base.resolve(commit))
            for source, commit in (("the log", entry["baseCommit"] if entry else None), ("the state", covered["baseCommit"] if covered else None))
            if commit
        ]
        if not found:
            return None
        (first_source, first), *rest = found
        for source, commit in rest:
            if commit == first:
                continue
            if self.corpus.base.is_ancestor(first, commit):
                first, first_source = commit, source
            elif not self.corpus.base.is_ancestor(commit, first):
                raise MaintError(f"{kind}: the baseCommit of the log and of the state are on different lines of history ({first_source}: {first[:7]}, {source}: {commit[:7]})")
        return first

    def _last_run(self, kind: str) -> datetime | None:
        """The later of the log's last `at` and the state's last covering `finishedAt`, or None."""
        entry = self.log.last(kind)
        covered = self.state.kind(kind)["covered"]
        times = [self._moment(text) for text in (entry["at"] if entry else None, covered["finishedAt"] if covered else None) if text]
        return max(times) if times else None

    def _moment(self, text: str) -> datetime:
        moment = datetime.fromisoformat(text)
        return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
