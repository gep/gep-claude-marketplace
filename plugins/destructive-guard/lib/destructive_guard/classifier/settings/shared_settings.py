"""The SharedSettings of destructive-guard: the values both backends use."""

from collections.abc import Mapping
from pathlib import Path

from .backend_config_error import BackendConfigError
from .jev_config import JevConfig


class SharedSettings:
    """The values both backends use (threshold, prompt), read once; a bad value is kept as the error."""

    def __init__(self, env: Mapping[str, str], cwd: str | Path) -> None:
        from ..client.classifier_prompt import ClassifierPrompt

        self.escalate_threshold: float | None = None
        self.prompt: dict | None = None
        self.error: BackendConfigError | None = None
        try:
            self.escalate_threshold = JevConfig._probability(
                env, "GATE_JEV_ESCALATE_THRESHOLD", JevConfig.DEFAULTS["escalateThreshold"]
            )
            try:
                self.prompt = ClassifierPrompt.prompt_from_env(env, cwd=cwd)
            except BackendConfigError as e:
                raise BackendConfigError(str(e), "badPrompt") from None
        except BackendConfigError as e:
            self.error = e
