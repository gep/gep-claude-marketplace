"""A sink that keeps what it is given and sends nothing."""

from typing import Self

from gated_dev.telemetry.telemetry_error import TelemetryError


class RecordingSink:
    """Pass the object as `sink`: it takes each endpoint as `TelemetrySink` would and keeps every posted body.

    With `failure`, every post raises `TelemetryError(failure)` after keeping the body.
    """

    def __init__(self, failure: str | None = None) -> None:
        self.failure = failure
        self.endpoints: list[str] = []
        self.bodies: list[bytes] = []

    def __call__(self, endpoint: str) -> Self:
        self.endpoints.append(endpoint)
        return self

    def post(self, body: bytes) -> None:
        self.bodies.append(body)
        if self.failure is not None:
            raise TelemetryError(self.failure)
