"""The Backends of destructive-guard: Clef and Jev settings, each read by `BackendConfig` (backend_config.py).

Model -> code (formal/SimpleGate.lean, `BState`, `Setting`, `enabled`):

| Lean                                   | Python                                                                  |
| -------------------------------------- | ----------------------------------------------------------------------- |
| `Backend.clef` / `Backend.jev`         | `BackendSpec.name` `"clef"` / `"jev"`; `Backends.ORDER` is `order`      |
| `BState.off`                           | `BackendState.kind == "off"` (`GATE_<NAME>_ENABLED` unset or false)     |
| `BState.bad`                           | `kind == "bad"`, `error` a `BackendConfigError` naming the problem          |
| `BState.ok`                            | `kind == "ok"`, `config` the settings dict                              |
| `Setting`                              | `Backends` (`clef`, `jev` states)                                       |
| `Setting.master`, `Setting.state`      | `DESTRUCTIVE_GATE_ENABLED` in `Backends.read`: off -> both `off`; unreadable -> enabled ones `bad` |
| `enabled s`                            | `Backends.enabled` (the non-`off` states, Clef first)                   |

A bad shared value (threshold, prompt) makes every enabled backend `bad`; an unreadable
`GATE_<NAME>_ENABLED` makes that backend `bad`; a disabled backend stays `off`.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ...config_error import ConfigError
from ...gate_config import GateConfig
from .backend_config import BackendConfig
from .backend_config_error import BackendConfigError
from .backend_spec import BackendSpec
from .backend_state import BackendState
from .jev_config import JevConfig
from .shared_settings import SharedSettings


class Backends:
    """Clef and Jev settings: the Lean `Setting`. Clef first."""

    CLEF = BackendSpec(
        name="clef",
        url_var="GATE_CLEF_URL",
        default_url="http://localhost:11434/v1/systemone",
        model_var="GATE_CLEF_MODEL",
        default_model="clef",
        timeout_var="GATE_CLEF_TIMEOUT_MS",
        default_timeout_ms=3000,
        key_var="GATE_CLEF_API_KEY",
        key_required=False,
    )
    JEV = BackendSpec(
        name="jev",
        url_var="GATE_JEV_URL",
        default_url=JevConfig.JEV_URL,
        model_var="GATE_JEV_MODEL",
        default_model=JevConfig.DEFAULTS["model"],
        timeout_var="GATE_JEV_TIMEOUT_MS",
        default_timeout_ms=JevConfig.DEFAULTS["timeoutMs"],
        key_var="TYPESAFE_API_KEY",
        key_required=True,
    )
    SPECS = (CLEF, JEV)
    # The plugin's master switch (default on).
    MASTER = "DESTRUCTIVE_GATE_ENABLED"
    ORDER = tuple(s.name for s in SPECS)

    def __init__(self, clef: BackendState, jev: BackendState) -> None:
        self.clef = clef
        self.jev = jev

    def state(self, name: str) -> BackendState:
        return {"clef": self.clef, "jev": self.jev}[name]

    @property
    def enabled(self) -> list[tuple[str, BackendState]]:
        """Lean `enabled`: the backends that are not `off`, in order (`ok` and `bad`)."""
        return [(n, st) for n in self.ORDER if (st := self.state(n)).kind != "off"]

    @property
    def usable(self) -> list[dict[str, Any]]:
        """The configs of the `ok` backends, in order."""
        return [st.config for n in self.ORDER if (st := self.state(n)).kind == "ok" and st.config is not None]

    @classmethod
    def read(cls, env: Mapping[str, str], *, cwd: str | Path | None = None) -> Backends:
        """env -> both backends' states. Never raises for a setting: a bad one is that backend's `bad` state."""
        cwd = cwd if cwd is not None else os.getcwd()
        # Lean `Setting.master`: off turns every backend off; an unreadable value makes every enabled
        # backend misconfigured (`Setting.state`).
        try:
            if not GateConfig.flag(env, cls.MASTER, True):
                return cls(BackendState("off"), BackendState("off"))
            master_error = None
        except ConfigError as e:
            master_error = str(e)
        shared = SharedSettings(env, cwd)
        states = {}
        for spec in cls.SPECS:
            flag = f"GATE_{spec.name.upper()}_ENABLED"
            try:
                on = GateConfig.flag(env, flag)
            except ConfigError as e:
                states[spec.name] = BackendState("bad", error=BackendConfigError(str(e)).for_backend(spec.name))
                continue
            if not on:
                states[spec.name] = BackendState("off")
                continue
            try:
                states[spec.name] = BackendState("ok", config=BackendConfig.read(spec, env, shared))
            except BackendConfigError as e:
                states[spec.name] = BackendState("bad", error=e.for_backend(spec.name))
        if master_error is not None:
            states = {
                n: st if st.kind == "off" else BackendState("bad", error=BackendConfigError(master_error).for_backend(n))
                for n, st in states.items()
            }
        return cls(states["clef"], states["jev"])
