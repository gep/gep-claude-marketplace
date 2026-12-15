"""Adds the template's missing keys to a project config."""

import json
from collections.abc import Mapping
from typing import Any


class ConfigFill:
    """`config` plus every key only `template` has, objects (`models`, `modes`) key by key.

    Values that are set, `null` and lists included, are never changed. `added` names the new keys (`models.devPawn`) in template order.
    """

    def __init__(self, config: Mapping[str, Any], template: Mapping[str, Any]) -> None:
        self.added: list[str] = []
        self.config = self._fill(config, template, "")

    def _fill(self, config: Mapping[str, Any], template: Mapping[str, Any], prefix: str) -> dict[str, Any]:
        filled = dict(config)
        for key, default in template.items():
            if key not in filled:
                filled[key] = default
                self.added.append(f"{prefix}{key}")
            elif isinstance(filled[key], dict) and isinstance(default, dict):
                filled[key] = self._fill(filled[key], default, f"{prefix}{key}.")
        return filled

    def text(self) -> str:
        """The filled config as the content of the config file."""
        return json.dumps(self.config, indent=2, ensure_ascii=False) + "\n"
