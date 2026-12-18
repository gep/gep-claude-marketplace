"""Subprocess environments that never inherit the developer's gate settings."""

import os
import re
from collections.abc import Mapping
from typing import ClassVar


class IsolatedEnv:
    _DROP = re.compile(r"^(GATE_|TYPESAFE_|DESTRUCTIVE_GATE_)")
    # Clef's default URL is a local service (localhost:11434) that may really run on a developer's machine.
    # Tests point it at a closed loopback port instead: Clef is usable but refuses the connection
    # ("no local Clef"). A test that wants a Clef mock or no Clef overrides it.
    NO_CLEF_URL = "http://127.0.0.1:1/v1/systemone"
    # Both backends are off by default; most tests exercise the gate, so they start with both enabled.
    # A test of the defaults overlays {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}.
    BOTH_ON: ClassVar[dict[str, str]] = {"GATE_CLEF_ENABLED": "1", "GATE_JEV_ENABLED": "1"}

    @classmethod
    def clean(cls, *overlays: Mapping[str, str]) -> dict[str, str]:
        """os.environ minus GATE_*, TYPESAFE_*, DESTRUCTIVE_GATE_* and CLAUDE_PROJECT_DIR, plus GATE_CLEF_URL at a closed port and
        both backends enabled, then each overlay in order."""
        env = {k: v for k, v in os.environ.items() if not cls._DROP.match(k) and k != "CLAUDE_PROJECT_DIR"}
        env["GATE_CLEF_URL"] = cls.NO_CLEF_URL
        env.update(cls.BOTH_ON)
        for overlay in overlays:
            env.update({k: str(v) for k, v in overlay.items()})
        return env
