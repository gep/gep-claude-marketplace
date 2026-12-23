"""Waits for something the /ticket-flow driver has to act on (plan 5.4)."""

import copy
import sys
import time
from collections.abc import Callable, Mapping
from datetime import datetime

from gated_dev.flow.flow_observer import FlowObserver
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.source_watch import SourceWatch
from gated_dev.flow_error import FlowError


class FlowWaiter:
    """Polls the runs of one flow and returns one outcome (first match wins, in this order).

    - `slot-free`: a run finished, went to review or is gone, so its slot is free.
    - `lost-watch`: a run in review whose PR watch is gone.
    - `merged-orphan`: a merged PR whose run has no watch to clean it up.
    - `stale`: a run without a change for `stale_hours`.
    - `new-ready` (file and GitHub flows) or `idle-check` (Jira): from the source check, only with a free slot.
    - `idle`: nothing runs or is in review. Without `watch_new` whenever that is so; with it once per change to that,
      also across waits (`FlowState.idle_reported`), and the polls go on.

    `error` ends the wait after MAX_FAILURES failed polls, or failed source checks, in a row, and at once when the state is
    unreadable. Every poll reloads the state and saves it (under its lock) when an observation changed it; without a
    state file the polls write none.
    """

    MAX_FAILURES = 5
    """Polls in a row with a failed `gh` or git call (or a lock held by another process) before `error`."""
    RELAUNCH_CAP = 3
    """Relaunches (`/ticket KEY --resume`) the driver is asked for per ticket, then it is reported and left."""
    CONFLICT_FOR_A_PERSON = ("asking", "manual")
    """`prConflicts.current.status` values of a run that waits for a person, like a plan approval."""
    CONFLICT_RESOLVING = "resolving"
    """The `prConflicts.current.status` of a session that is resolving: its watch is off on purpose."""

    @staticmethod
    def _default_sleep(seconds: float) -> None:
        time.sleep(seconds)

    @staticmethod
    def _default_log(line: str) -> None:
        sys.stderr.write(f"{line}\n")

    def __init__(
        self,
        observer: FlowObserver,
        *,
        sleep: Callable[[float], None] = _default_sleep,
        log: Callable[[str], None] = _default_log,
        source: SourceWatch | None = None,
    ) -> None:
        self.observer = observer
        self.sleep = sleep
        self.log = log
        self.source = source

    @staticmethod
    def _parse(stamp: object) -> datetime | None:
        try:
            return datetime.fromisoformat(stamp) if isinstance(stamp, str) else None
        except ValueError:
            return None

    @classmethod
    def _age_seconds(cls, stamp: object, now: datetime) -> float | None:
        moment = cls._parse(stamp)
        # A stamp without a time zone (written by hand or by a session) cannot be compared: unreadable.
        return (now - moment).total_seconds() if moment is not None and moment.tzinfo is not None else None

    def wait(
        self,
        *,
        state: FlowState,
        config: Mapping,
        poll_seconds: float = 60,
        stale_hours: float = 3,
        lost_watch_minutes: float = 10,
        watch_new: bool = False,
    ) -> dict:
        """Returns `{outcome, parent, tickets: [...], at}` (`error` has `message` instead of tickets)."""
        failures = 0
        while True:
            try:
                state.acquire()
            except FlowError as error:
                failures += 1
                self.log(f"poll failed ({failures}/{self.MAX_FAILURES}): {error}")
                if failures >= self.MAX_FAILURES:
                    return self._done(state, "error", message=str(error))
                self.sleep(poll_seconds)
                continue
            try:
                state.load()
                before = copy.deepcopy(state.tickets)
                result = self._poll(state, config, stale_hours * 3600, lost_watch_minutes * 60)
                if state.tickets != before:
                    state.save()
            except FlowError as error:
                return self._done(state, "error", message=str(error))
            finally:
                state.release()
            failures = failures + 1 if result["failed"] else 0
            if result["failed"]:
                self.log(f"poll failed ({failures}/{self.MAX_FAILURES}): {result['failed']}")
            if result["outcome"]:
                return self._done(state, result["outcome"], tickets=result["tickets"])
            if failures >= self.MAX_FAILURES:
                return self._done(state, "error", message=result["failed"])
            found = self.source.check(state) if self.source else None  # the lock is released: this may use the network
            if found:
                return self._done(state, **found)
            if self._idle(state, watch_new):
                return self._done(state, "idle", tickets=[])
            self.sleep(poll_seconds)

    def _idle(self, state: FlowState, watch_new: bool) -> bool:
        """Whether to return `idle` now; records it, so that a watching flow is told once per change."""
        if self.observer.active(state) or (watch_new and state.idle_reported):
            return False
        try:
            with state.transaction():
                if self.observer.active(state):
                    return False  # launched from another session since this poll
                state.idle_reported = True
                state.save()
        except FlowError as error:
            self.log(f"cannot record that the flow is idle, trying again with the next poll: {error}")
            return False
        return True

    def _done(self, state: FlowState, outcome: str, **extra: object) -> dict:
        return {"outcome": outcome, "parent": state.parent, **extra, "at": state.iso(state.now())}

    def _poll(self, state: FlowState, config: Mapping, stale_seconds: float, lost_seconds: float) -> dict:
        now = state.now()
        previous = {key: (ticket["status"], FlowObserver.holds_slot(ticket)) for key, ticket in state.tickets.items()}
        report = self.observer.observe(state, config=config)
        observed = report["observations"]
        failed = "; ".join(report["errors"])

        freed = [
            {"key": key, "status": state.tickets[key]["status"], "stage": state.tickets[key].get("stage"), "prUrl": state.tickets[key].get("prUrl")}
            for key, (_, held) in previous.items()
            if held and not FlowObserver.holds_slot(state.tickets[key])
        ]
        for key, (status, _) in previous.items():
            ticket = state.tickets[key]
            if status == "launched" and ticket["status"] == "merged":
                ticket["orphan"] = self._orphan(ticket, observed.get(key, {}), now, lost_seconds)

        outcome, tickets = None, []
        if freed:
            outcome, tickets = "slot-free", freed
        if outcome is None:
            outcome, tickets = self._relaunches(state, observed, now, lost_seconds, stale_seconds)
        if outcome is None:
            tickets = self._stale(state, observed, now, stale_seconds)
            outcome = "stale" if tickets else None
        return {"outcome": outcome, "tickets": tickets, "failed": failed}

    def _orphan(self, ticket: Mapping, seen: Mapping, now: datetime, lost_seconds: float) -> bool:
        """A merged PR whose run is still waiting in a PR stage and has no live watch to run its cleanup.

        A run that is gone already had its cleanup (a merge removes the worktree), and an auto-merge
        has no PR and no watch: neither is an orphan, and relaunching one would start the ticket anew.
        """
        if not seen.get("run") or not ticket.get("prUrl") or ticket.get("stage") not in FlowObserver.PR_STAGES:
            return False
        age = self._age_seconds(seen.get("heartbeatAt"), now)
        return age is None or age > lost_seconds

    def _relaunch_entry(self, state: FlowState, key: str, now: datetime) -> dict:
        """Counts a relaunch the driver is asked for; past the cap the ticket is reported once and left."""
        ticket = state.tickets[key]
        ticket.pop("orphan", None)
        entry = {"key": key, "prUrl": ticket.get("prUrl"), "stage": ticket.get("stage")}
        if ticket["relaunches"] >= self.RELAUNCH_CAP:
            ticket["relaunchCapReported"] = True
            return {**entry, "capped": True, "relaunches": ticket["relaunches"]}
        ticket["relaunches"] += 1
        ticket["lastRelaunchAt"] = state.iso(now)
        return {**entry, "capped": False, "relaunches": ticket["relaunches"]}

    def _conflict_open(self, conflict: Mapping | None, now: datetime, stale_seconds: float) -> bool:
        """A `done` run without a watch on purpose: its session asks about a PR conflict or is resolving one.

        A resolution older than `stale_seconds` (or without a readable time) counts as a dead session.
        """
        if conflict is None:
            return False
        status = conflict.get("status")
        if status in self.CONFLICT_FOR_A_PERSON:
            return True
        age = self._age_seconds(conflict.get("at"), now)
        return status == self.CONFLICT_RESOLVING and age is not None and age <= stale_seconds

    def _watch_lost(self, seen: Mapping, now: datetime, lost_seconds: float) -> bool:
        """The heartbeat and the last write of `state.json` are both older than `lost_seconds`.

        A session between two watches (a PR conflict just resolved or answered) has an old heartbeat but
        has just written `state.json`; a dead session writes nothing. No readable time at all: not lost.
        """
        ages = [age for stamp in (seen["heartbeatAt"], seen["changedAt"]) if (age := self._age_seconds(stamp, now)) is not None]
        return bool(ages) and min(ages) > lost_seconds

    def _relaunches(
        self, state: FlowState, observed: Mapping, now: datetime, lost_seconds: float, stale_seconds: float
    ) -> tuple[str | None, list[dict]]:
        lost, orphans = [], []
        for key, ticket in state.tickets.items():
            if ticket.get("relaunchCapReported"):
                continue
            recent = self._age_seconds(ticket.get("lastRelaunchAt"), now)
            if recent is not None and recent <= lost_seconds:
                continue  # a relaunched session needs time to start its watch
            if ticket["status"] == "launched" and ticket.get("stage") == "done" and ticket.get("prUrl") and key in observed:
                seen = observed[key]
                if self._watch_lost(seen, now, lost_seconds) and not self._conflict_open(seen["conflict"], now, stale_seconds):
                    lost.append(key)
            elif ticket["status"] == "merged" and ticket.get("orphan"):
                orphans.append(key)
        if lost:
            return "lost-watch", [self._relaunch_entry(state, key, now) for key in lost]
        if orphans:
            return "merged-orphan", [self._relaunch_entry(state, key, now) for key in orphans]
        return None, []

    def _stale(self, state: FlowState, observed: Mapping, now: datetime, stale_seconds: float) -> list[dict]:
        found = []
        for key, seen in observed.items():
            ticket = state.tickets[key]
            if not seen["slot"] or ticket.get("stage") in FlowObserver.WAITING_STAGES or ticket.get("staleWarnedAt"):
                continue
            age = self._age_seconds(seen["changedAt"] or ticket.get("launchedAt"), now)
            if age is not None and age > stale_seconds:
                ticket["staleWarnedAt"] = state.iso(now)
                found.append({"key": key, "stage": ticket.get("stage"), "idleHours": round(age / 3600, 1)})
        return found
