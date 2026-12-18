"""The JevClient of destructive-guard: the client of the hosted Jev service."""

from collections.abc import Mapping
from typing import Any

from .classifier_client import ClassifierClient


class JevClient(ClassifierClient):
    """Jev always needs its key (TYPESAFE_API_KEY), so every request carries it. The settings refuse a Jev
    without one (`noKey`); should one get here anyway, no request is sent and `ask` reports a failed call (it never raises)."""

    def auth_headers(self, cfg: Mapping[str, Any]) -> dict[str, str]:
        key = cfg.get("apiKey")
        if not key:
            raise ValueError("Jev needs an API key (TYPESAFE_API_KEY)")
        return {"authorization": f"Bearer {key}"}
