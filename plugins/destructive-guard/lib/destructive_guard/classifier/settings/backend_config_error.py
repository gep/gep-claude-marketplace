"""The BackendConfigError exception of destructive-guard."""


class BackendConfigError(Exception):
    """A backend (Clef or Jev) setting is missing or invalid. `kind` classifies it: noKey, badUrl,
    badPrompt, badValue. With `backend` set the text starts with its name (`clef: GATE_CLEF_URL must use https`)."""

    def __init__(self, message: str, kind: str = "badValue", backend: str | None = None) -> None:
        super().__init__(f"{backend}: {message}" if backend else message)
        self.kind = kind
        self.message = message
        self.backend = backend

    def for_backend(self, backend: str) -> BackendConfigError:
        """The same issue, labelled with the backend it belongs to."""
        return BackendConfigError(self.message, self.kind, backend)
