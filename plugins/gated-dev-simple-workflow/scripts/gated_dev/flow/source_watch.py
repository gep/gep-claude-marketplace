"""Checks the ticket source of a flow for ready tickets the flow has not seen yet."""

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import ClassVar

from gated_dev.flow.flow_observer import FlowObserver
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow_error import FlowError
from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError


class SourceWatch:
    """One check at most every `seconds`, the first one `seconds` after `started`, and only while a slot is free.

    `ready` returns the keys that pass the hard filter for a state; None means the source cannot be read from Python
    (Jira), so a due check only asks the driver to look. A reported key is recorded in the flow state and never reported
    again. Failed checks have a counter of their own: the polls of the runs do not reset it.
    """

    MAX_FAILURES = 5
    """Checks in a row that fail before `error`."""
    FAILURES: ClassVar[tuple[type[Exception], ...]] = (FlowError, LaunchError, MaintError, RuntimeError, OSError, ValueError)

    def __init__(
        self,
        ready: Callable[[FlowState], list[str]] | None,
        *,
        seconds: float,
        started: datetime,
        log: Callable[[str], None],
    ) -> None:
        self.ready = ready
        self.seconds = seconds
        self.last_check = started
        self.log = log
        self.failures = 0

    def check(self, state: FlowState) -> dict | None:
        """`{outcome: new-ready | idle-check, tickets}` or `{outcome: error, message}`; None when nothing is due or new.

        The caller must not hold the state lock: the source is read without it, and recording the keys takes it.
        """
        now = state.now()
        if not FlowObserver.free_slots(state) or (now - self.last_check).total_seconds() < self.seconds:
            return None
        self.last_check = now
        if self.ready is None:
            return {"outcome": "idle-check", "tickets": []}
        try:
            keys = self._record(state, self.ready(state))
        except self.FAILURES as error:
            self.failures += 1
            message = " ".join(str(error).split())
            self.log(f"source check failed ({self.failures}/{self.MAX_FAILURES}): {message}")
            return {"outcome": "error", "message": message} if self.failures >= self.MAX_FAILURES else None
        self.failures = 0
        return {"outcome": "new-ready", "tickets": [{"key": key} for key in keys]} if keys else None

    def _record(self, state: FlowState, ready: Iterable[str]) -> list[str]:
        """Marks the new keys of `ready` as reported and returns them; the state may have changed while the source was read."""
        keys = self._unseen(state, ready)
        if not keys:
            return []
        with state.transaction():
            keys = self._unseen(state, keys) if FlowObserver.free_slots(state) else []
            if keys:
                for key in keys:
                    state.mark_seen(key, by="reported")
                state.save()
        return keys

    def _unseen(self, state: FlowState, keys: Iterable[str]) -> list[str]:
        return [key for key in keys if key not in state.tickets and key not in state.seen]
