"""Why the gate could not check a call (the Lean model's `Down`). Every one halts: deny + stop Claude.

Lean model (formal/SimpleGate.lean) -> code:

| Lean                                          | Here                                                  |
| --------------------------------------------- | ----------------------------------------------------- |
| `Down.timeout/http/network/malformed`         | `Down.TIMEOUT/HTTP/NETWORK/MALFORMED` (any backend)   |
| `Down.misconfigured`                          | `Down.MISCONFIGURED` (enabled backend, bad setting)   |
| `Down.badInput/pythonMissing/internalError`   | `Down.BAD_INPUT/PYTHON_MISSING/INTERNAL_ERROR`        |
| `Down.backend`, `Down.pluginFault`            | the properties of the same names                      |
"""

from enum import StrEnum


class Down(StrEnum):
    """Why there is no classifier answer. Each one is shown as the halt's error."""

    TIMEOUT = "timeout"
    HTTP = "http"
    NETWORK = "network"
    MALFORMED = "malformed"
    MISCONFIGURED = "misconfigured"
    BAD_INPUT = "badInput"
    PYTHON_MISSING = "pythonMissing"
    INTERNAL_ERROR = "internalError"

    @property
    def backend(self) -> bool:
        """An enabled backend (Clef or Jev) gave no answer: it was down or misconfigured."""
        return self in (Down.TIMEOUT, Down.HTTP, Down.NETWORK, Down.MALFORMED, Down.MISCONFIGURED)

    @property
    def plugin_fault(self) -> bool:
        """The plugin itself failed."""
        return self in (Down.BAD_INPUT, Down.PYTHON_MISSING, Down.INTERNAL_ERROR)
