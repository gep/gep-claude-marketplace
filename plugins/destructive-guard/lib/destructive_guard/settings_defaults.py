"""Writes the default settings into the settings file the plugin is installed in (SessionStart).

The gate is configured only through env variables, so its defaults are invisible until someone reads the
README, and a plugin update that adds a variable would go unnoticed. At every session start this adds each
variable that has a default and is not set yet to the `env` block of the settings file that enables the
plugin, so the effective configuration shows up where the user edits it, new variables included:

| Install scope | File                                            |
| ------------- | ----------------------------------------------- |
| local         | `<project>/.claude/settings.local.json`         |
| project       | `<project>/.claude/settings.json`               |
| user          | `~/.claude/settings.json` (`CLAUDE_CONFIG_DIR`) |

The scope is the most specific file whose `enabledPlugins` turns `destructive-guard@<marketplace>` on. A
variable that is already set (in the session's environment, so in any settings file or the shell, or in the
target file itself, even as an empty string) is never touched, so written values are pinned: a later plugin
version with another default does not change them. Variables without a default (`GATE_LOG`, the keys,
`GATE_INFRA_PYTHON`) are not written. The prompt texts (GATE_JEV_INSTRUCTIONS, ...) get the texts of the
prompt GATE_JEV_PROMPT selects at that moment. `GATE_WRITE_DEFAULTS=0` turns this off.

Outside the Lean model: it never changes a decision of this session, which already runs on these values,
and it runs whether or not a classifier is enabled. It reports what it wrote as a `systemMessage`.
"""

import json
import os
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .classifier.client.classifier_prompt import ClassifierPrompt
from .classifier.settings.backend_config_error import BackendConfigError
from .classifier.settings.backends import Backends
from .classifier.settings.jev_config import JevConfig
from .config_error import ConfigError
from .gate_config import GateConfig
from .project_dir import ProjectDir


class SettingsDefaults:
    """The default settings of one session (its environment and project directory) and where they go."""

    PLUGIN = "destructive-guard"
    SWITCH = "GATE_WRITE_DEFAULTS"

    def __init__(self, env: Mapping[str, str], cwd: str | Path | None = None) -> None:
        self.env = env
        self.cwd = cwd if cwd is not None else os.getcwd()

    def _prompt_texts(self) -> dict[str, str]:
        """The texts of the prompt GATE_JEV_PROMPT selects, one per override variable the prompt has a text
        for. Empty when that prompt cannot be read (then the texts are left for a later session)."""
        try:
            prompt = ClassifierPrompt.prompt_from_env(self.env, cwd=self.cwd)
        except BackendConfigError:
            return {}
        texts: dict[str, str] = {}
        for var, path in ClassifierPrompt.TEXT_OVERRIDES:
            value = prompt.get(path[0]) if len(path) == 1 else prompt["context"].get(path[1])
            if isinstance(value, str) and value:
                texts[var] = value
        return texts

    def values(self) -> dict[str, str]:
        """Every variable with a default value, in the README's order, as the string to write."""
        clef, jev = Backends.CLEF, Backends.JEV
        return {
            Backends.MASTER: "1",
            "GATE_CLEF_ENABLED": "0",
            "GATE_JEV_ENABLED": "0",
            "GATE_ENV_GUARD": "0",
            self.SWITCH: "1",
            clef.url_var: clef.default_url,
            clef.model_var: clef.default_model,
            clef.timeout_var: str(clef.default_timeout_ms),
            jev.url_var: jev.default_url,
            jev.model_var: jev.default_model,
            jev.timeout_var: str(jev.default_timeout_ms),
            "GATE_JEV_ESCALATE_THRESHOLD": str(JevConfig.DEFAULTS["escalateThreshold"]),
            "GATE_JEV_PROMPT": ClassifierPrompt.DEFAULT_PROMPT,
            **self._prompt_texts(),
        }

    def _user_dir(self) -> Path:
        configured = (self.env.get("CLAUDE_CONFIG_DIR") or "").strip()
        if configured:
            return Path(configured).expanduser()
        home = (self.env.get("HOME") or "").strip()
        return (Path(home) if home else Path.home()) / ".claude"

    def candidates(self) -> list[Path]:
        """Settings files from the most specific scope to the least: local, project, user."""
        project = Path(ProjectDir.project_dir(self.env, self.cwd)) / ".claude"
        return [project / "settings.local.json", project / "settings.json", self._user_dir() / "settings.json"]

    def _load(self, path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    def _enables_plugin(self, settings: Any) -> bool:
        plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
        if not isinstance(plugins, dict):
            return False
        return any(k.split("@", 1)[0] == self.PLUGIN and v is True for k, v in plugins.items())

    def target(self) -> Path | None:
        """The settings file of the install scope, or None when no settings file enables the plugin."""
        for path in self.candidates():
            try:
                settings = self._load(path)
            except (OSError, ValueError):
                continue
            if self._enables_plugin(settings):
                return path
        return None

    def _write(self, path: Path, data: Any) -> None:
        """Replace the file in one step, keeping its permissions."""
        mode = path.stat().st_mode & 0o7777
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(tmp, mode)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def apply(self) -> str | None:
        """Add the missing defaults to the install scope's settings file. Returns a notice, or None."""
        try:
            if not GateConfig.flag(self.env, self.SWITCH, True):
                return None
        except ConfigError as e:
            return f"{e}: no default settings written"
        path = self.target()
        if path is None:
            return None
        try:
            settings = self._load(path)
            block = settings.setdefault("env", {})
            if not isinstance(block, dict):
                return f"cannot write the default settings to {path}: its env is not an object"
            defaults = self.values()
            added = [name for name in defaults if name not in block and not (self.env.get(name) or "").strip()]
            if not added:
                return None
            for name in added:
                block[name] = defaults[name]
            self._write(path, settings)
        except (OSError, ValueError) as e:
            return f"cannot write the default settings to {path} ({e.__class__.__name__}: {e})"
        return f"added the default settings {', '.join(added)} to {path}"

    def main(self) -> int:
        """SessionStart: print the notice as a systemMessage, or nothing. Never fails the session."""
        try:
            notice = self.apply()
        except Exception as e:  # noqa: BLE001 - a session start must never break
            notice = f"cannot write the default settings ({e.__class__.__name__})"
        if notice:
            sys.stdout.write(json.dumps({"systemMessage": f"destructive-guard: {notice}"}, ensure_ascii=False))
        return 0
