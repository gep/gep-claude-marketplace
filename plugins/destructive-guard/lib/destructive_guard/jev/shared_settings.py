"""The SharedSettings of destructive-guard: the values both backends use."""

from collections.abc import Mapping
from pathlib import Path

from ..jev_config_error import JevConfigError
from .jev_config import JevConfig


class SharedSettings:
    """The values both backends use (threshold, prompt), read once; a bad value is kept as the error."""

    def __init__(self, env: Mapping[str, str], cwd: str | Path) -> None:
        from .jev_prompt import JevPrompt

        self.escalate_threshold: float | None = None
        self.prompt: dict | None = None
        self.error: JevConfigError | None = None
        try:
            self.escalate_threshold = JevConfig._probability(
                env, "GATE_JEV_ESCALATE_THRESHOLD", JevConfig.DEFAULTS["escalateThreshold"]
            )
            try:
                self.prompt = JevPrompt.prompt_from_env(env, cwd=cwd)
            except JevConfigError as e:
                raise JevConfigError(str(e), "badPrompt") from None
        except JevConfigError as e:
            self.error = e
