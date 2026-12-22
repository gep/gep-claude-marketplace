"""A sink that must never be built."""


class FailingSink:
    """Stands in for `TelemetrySink` where nothing may be sent: building it fails the test.

    The error is an `AssertionError`, which the telemetry code does not catch.
    """

    def __init__(self, endpoint: str) -> None:
        raise AssertionError(f"the sink must not be built (endpoint {endpoint!r})")
