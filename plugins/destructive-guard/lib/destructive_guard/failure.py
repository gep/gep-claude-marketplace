"""The Failure of destructive-guard: one enabled backend that gave no answer."""

from dataclasses import dataclass
from typing import ClassVar

from .down import Down


@dataclass(frozen=True)
class Failure:
    """One enabled backend that gave no answer: its name, why, and the detail for the reason."""

    # Display names of the backends in user-facing messages.
    BACKEND_NAMES: ClassVar[dict[str, str]] = {"clef": "Clef", "jev": "Jev"}

    backend: str  # "clef" | "jev"
    kind: Down
    detail: str  # e.g. "http 503", "timeout after 1500 ms", "network error", "TYPESAFE_API_KEY is not set"

    def __post_init__(self) -> None:
        if not self.kind.backend:
            raise ValueError(f"{self.kind} is not a backend failure")

    @property
    def text(self) -> str:
        """The failure for the error message, naming the backend."""
        name = self.BACKEND_NAMES.get(self.backend, self.backend)
        return {
            Down.TIMEOUT: f"{name} did not answer in time ({self.detail.removeprefix('timeout after ')})",
            Down.HTTP: f"{name} returned {self.detail}",
            Down.NETWORK: f"{name} could not be reached",
            Down.MALFORMED: f"{name}'s answer was malformed",
            Down.MISCONFIGURED: f"{name} is misconfigured ({self.detail})",
        }[self.kind]
