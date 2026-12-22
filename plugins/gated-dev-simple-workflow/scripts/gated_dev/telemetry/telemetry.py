"""Sends an event at most once, and shows what a send would post."""

import json
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from gated_dev.launch_error import LaunchError
from gated_dev.maint.maint_error import MaintError
from gated_dev.run_record.run_record_error import RunRecordError
from gated_dev.telemetry.install_id import InstallId
from gated_dev.telemetry.sent_events import SentEvents
from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_event import TelemetryEvent
from gated_dev.telemetry.telemetry_sink import TelemetrySink


class Telemetry:
    """The configured collector (`settings`, the `telemetry` config object), the sent markers in `directory` and the install id of `env`.

    `sink` makes the transport from the endpoint.
    """

    def __init__(
        self,
        settings: Mapping[str, Any],
        *,
        directory: Path,
        env: Mapping[str, str],
        now: Callable[[], datetime],
        is_alive: Callable[[int], bool],
        sink: Callable[[str], TelemetrySink] = TelemetrySink,
    ) -> None:
        self.settings = settings
        self.sent = SentEvents(directory, now, is_alive)
        self.install_id = InstallId(env)
        self.sink = sink

    @property
    def enabled(self) -> bool:
        """Switched on and given an endpoint; otherwise nothing is sent or written."""
        return bool(self.settings["enabled"] and self.settings["endpoint"])

    def send(self, marker: str, build: Callable[[], TelemetryEvent]) -> dict[str, str | None]:
        """Posts the event `build` returns, unless telemetry is off or `marker` was tried before.

        Returns `{"outcome": "sent" | "skipped" | "failed", "reason"}`. The marker is claimed before anything is built, so a
        failed or interrupted attempt is not repeated. The install id is created only once the sink accepts the endpoint and
        the event is built.
        """
        if not self.enabled:
            return self.skipped("disabled")
        try:
            if not self.sent.claim(marker):
                return self.skipped("already-sent")
            sink = self.sink(self.settings["endpoint"])
            event = build()
            sink.post(self._text(event, self.install_id.create()).encode("utf-8"))
        except (TelemetryError, RunRecordError, MaintError, LaunchError, OSError, UnicodeError) as error:
            return {"outcome": "failed", "reason": self._reason(error)}
        return {"outcome": "sent", "reason": None}

    def skipped(self, reason: str) -> dict[str, str | None]:
        return {"outcome": "skipped", "reason": reason}

    def preview(self, event: TelemetryEvent) -> str:
        """The body a send would post, with `distinct_id` null while there is no install id. Writes nothing."""
        return self._text(event, self.install_id.read())

    def _text(self, event: TelemetryEvent, install_id: str | None) -> str:
        return json.dumps(event.body(self.settings["key"], install_id))

    def _reason(self, error: Exception) -> str:
        """The error on one line, without the configured key."""
        text = str(error)
        key = self.settings["key"]
        return " ".join((text.replace(key, "<key>") if key else text).split())
