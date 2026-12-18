"""The gate's own settings from environment variables: the master switch DESTRUCTIVE_GATE_ENABLED (on by
default; read by Backends.read and the hook scripts), the backend switches GATE_CLEF_ENABLED /
GATE_JEV_ENABLED (both off by default), GATE_ENV_GUARD (off by default) and GATE_LOG.

The per-backend variables are read by classifier/settings/backends.py. `flag` raises ConfigError for a value it does
not understand.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from .config_error import ConfigError
from .project_dir import ProjectDir


class GateConfig:
    _TRUE: ClassVar[set[str]] = {"1", "true", "yes", "on"}
    _FALSE: ClassVar[set[str]] = {"0", "false", "no", "off"}

    @staticmethod
    def _value(env: Mapping[str, str], name: str) -> str | None:
        """Unset or empty means "use the default"."""
        v = env.get(name)
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    @classmethod
    def flag(cls, env: Mapping[str, str], name: str, fallback: bool = False) -> bool:
        v = cls._value(env, name)
        if v is None:
            return fallback
        lower = v.lower()
        if lower in cls._TRUE:
            return True
        if lower in cls._FALSE:
            return False
        raise ConfigError(f'{name} must be 0 or 1, got "{v}"')

    @classmethod
    def is_off(cls, env: Mapping[str, str], name: str) -> bool:
        """The flag is unset, empty or a false value. An unreadable value is not off (it halts)."""
        v = cls._value(env, name)
        return v is None or v.lower() in cls._FALSE

    @classmethod
    def log_path(cls, env: Mapping[str, str], *, cwd: str | Path | None = None) -> str | None:
        """GATE_LOG as an absolute path, or None."""
        value = cls._value(env, "GATE_LOG")
        return None if value is None else ProjectDir.project_path(value, env, cwd if cwd is not None else os.getcwd())
