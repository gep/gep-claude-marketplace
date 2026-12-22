"""The TelemetryError exception of the telemetry package."""


class TelemetryError(Exception):
    """A telemetry failure; the message is one line that never holds the endpoint, the key or the payload."""
