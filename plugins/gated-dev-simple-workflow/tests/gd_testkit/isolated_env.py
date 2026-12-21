"""Subprocess environments that never inherit the developer's gate or launcher settings.

Dropped: the gate settings (GATE_*, TYPESAFE_*), CLAUDE_PROJECT_DIR and the launcher's
TICKET_FLOW_KEY, so a session started by the launcher does not leak its ticket key into tests.
"""

import os
import re
from collections.abc import Mapping


class IsolatedEnv:
    _DROP = re.compile(r"^(GATE_|TYPESAFE_)")

    @classmethod
    def clean(cls, *overlays: Mapping[str, str]) -> dict[str, str]:
        """os.environ minus GATE_*, TYPESAFE_*, CLAUDE_PROJECT_DIR and TICKET_FLOW_KEY, then each overlay in order."""
        env = {
            k: v
            for k, v in os.environ.items()
            if not cls._DROP.match(k)
            and k not in ("CLAUDE_PROJECT_DIR", "TICKET_FLOW_KEY")
        }
        for overlay in overlays:
            env.update({k: str(v) for k, v in overlay.items()})
        return env
