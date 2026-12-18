"""The BackendSpec of destructive-guard: what differs between the classifier backends."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BackendSpec:
    """What differs between the backends (Clef and Jev, see `Backends.CLEF` / `Backends.JEV`)."""

    name: str
    url_var: str
    default_url: str
    model_var: str
    default_model: str
    timeout_var: str
    default_timeout_ms: int
    key_var: str
    key_required: bool
