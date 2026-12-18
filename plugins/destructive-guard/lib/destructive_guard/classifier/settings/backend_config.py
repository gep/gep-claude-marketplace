"""The BackendConfig of destructive-guard: reads one backend's settings."""

import re
from collections.abc import Mapping
from typing import Any

from .backend_config_error import BackendConfigError
from .backend_spec import BackendSpec
from .jev_config import JevConfig
from .shared_settings import SharedSettings


class BackendConfig:
    """Reads one backend's settings."""

    @staticmethod
    def _timeout(spec: BackendSpec, env: Mapping[str, str]) -> int:
        msg = f"{spec.timeout_var} must be an integer from 1 to {JevConfig.MAX_TIMEOUT_MS}"
        raw = JevConfig._optional(env, spec.timeout_var)
        if raw is None:
            return spec.default_timeout_ms
        if not re.fullmatch(r"[0-9]+", raw):
            raise BackendConfigError(msg)
        n = int(raw)
        if n < 1 or n > JevConfig.MAX_TIMEOUT_MS:
            raise BackendConfigError(msg)
        return n

    @classmethod
    def read(cls, spec: BackendSpec, env: Mapping[str, str], shared: SharedSettings) -> dict[str, Any]:
        """The backend's settings dict (apiKey is None for an optional key that is unset).
        Raises BackendConfigError (unlabelled, with a `kind`) for a missing key or an invalid value."""
        api_key = JevConfig._optional(env, spec.key_var)
        if spec.key_required and not api_key:
            raise BackendConfigError(f"{spec.key_var} is not set", "noKey")
        timeout_ms = cls._timeout(spec, env)
        url = JevConfig._optional(env, spec.url_var) or spec.default_url
        JevConfig._check_url(url, spec.url_var)
        if shared.error is not None:
            raise shared.error
        return {
            "backend": spec.name,
            "apiKey": api_key,
            "url": url,
            "model": JevConfig._optional(env, spec.model_var) or spec.default_model,
            "escalateThreshold": shared.escalate_threshold,
            "timeoutMs": timeout_ms,
            "prompt": shared.prompt,
        }
