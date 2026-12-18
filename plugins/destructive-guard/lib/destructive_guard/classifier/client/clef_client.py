"""The ClefClient of destructive-guard: the client of Clef, the classifier typically served locally."""

from collections.abc import Mapping
from typing import Any

from .classifier_client import ClassifierClient


class ClefClient(ClassifierClient):
    """Clef's key (GATE_CLEF_API_KEY) is optional: `Authorization` is sent only when one is set."""

    def auth_headers(self, cfg: Mapping[str, Any]) -> dict[str, str]:
        key = cfg.get("apiKey")
        return {"authorization": f"Bearer {key}"} if key else {}
