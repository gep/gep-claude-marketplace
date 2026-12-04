"""Subprocess environments that never inherit the developer's gate settings."""

import os
import re
from collections.abc import Mapping


class IsolatedEnv:
    _DROP = re.compile(r"^(GATE_|TYPESAFE_)")

    @classmethod
    def clean(cls, *overlays: Mapping[str, str]) -> dict[str, str]:
        """os.environ minus GATE_*, TYPESAFE_* and CLAUDE_PROJECT_DIR, then each overlay in order.

        GATE_WRITE_DEFAULTS=0 keeps the session hook away from the developer's real settings files;
        the tests of that feature turn it back on with temporary ones."""
        env = {k: v for k, v in os.environ.items() if not cls._DROP.match(k) and k != "CLAUDE_PROJECT_DIR"}
        env["GATE_WRITE_DEFAULTS"] = "0"
        for overlay in overlays:
            env.update({k: str(v) for k, v in overlay.items()})
        return env
