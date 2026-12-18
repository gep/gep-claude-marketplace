"""The BackendState of destructive-guard: one backend's state, the Lean `BState`."""

from dataclasses import dataclass
from typing import Any

from .backend_config_error import BackendConfigError


@dataclass(frozen=True)
class BackendState:
    """Mirrors Lean `BState`: `off`, `bad` (with `error`) or `ok` (with `config`)."""

    kind: str
    config: dict[str, Any] | None = None
    error: BackendConfigError | None = None
