"""A fake clock for the flow waiter."""

from datetime import UTC, datetime, timedelta

from gd_testkit.flow_wait_stop import FlowWaitStop


class FlowClock:
    """A fake clock: `sleep` moves it and runs the next scripted event; none left raises FlowWaitStop."""

    T0 = datetime(2026, 11, 22, 9, 0, 0, tzinfo=UTC)

    def __init__(self):
        self.t = self.T0
        self.sleeps: list[float] = []
        self.events: list = []  # one callable per sleep, run after the clock moved

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += timedelta(seconds=seconds)
        if not self.events:
            raise FlowWaitStop
        self.events.pop(0)()
