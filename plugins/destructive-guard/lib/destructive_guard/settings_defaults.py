"""Writes the default settings into the settings file the plugin is installed in (SessionStart).

The gate is configured only through env variables, so the defaults are invisible until someone reads
the README. At session start this adds every variable that has a default value and is not set yet to
the `env` block of the settings file that enables the plugin, so the effective configuration shows up
where the user edits it:

| Install scope | File                                           |
| ------------- | ---------------------------------------------- |
| local         | `<project>/.claude/settings.local.json`        |
| project       | `<project>/.claude/settings.json`              |
| user          | `~/.claude/settings.json` (`CLAUDE_CONFIG_DIR`) |

The scope is the most specific file whose `enabledPlugins` turns `destructive-guard@<marketplace>`
on. A variable that is already set (in the session's environment, so in any settings file or the
shell, or in the target file itself) is never touched. Variables without a default (`GATE_LOG`,
`TYPESAFE_API_KEY`, ...) are not written. `GATE_WRITE_DEFAULTS=0` turns this off.

Outside the Lean model: it never changes a decision of this session, which already runs on these
values. It only reports what it wrote, as a notice in the session message.
"""

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .config import GateConfig
from .config_error import ConfigError
from .jev.config import JevConfig
from .paths import ProjectDir


class SettingsDefaults:
    PLUGIN = "destructive-guard"
    SWITCH = "GATE_WRITE_DEFAULTS"

    @staticmethod
    def _flag_text(value: bool) -> str:
        return "1" if value else "0"

    @classmethod
    def values(cls) -> dict[str, str]:
        """Every variable with a default value, in the README's order, as the string to write."""
        gate, jev = GateConfig.DEFAULTS, JevConfig.DEFAULTS
        from .jev.prompt import JevPrompt

        return {
            "GATE_ENABLED": cls._flag_text(gate["enabled"]),
            "GATE_ENV_GUARD": cls._flag_text(gate["envGuard"]),
            cls.SWITCH: "1",
            "GATE_JEV_URL": JevConfig.JEV_URL,
            "GATE_JEV_MODEL": jev["model"],
            "GATE_JEV_TIMEOUT_MS": str(jev["timeoutMs"]),
            "GATE_JEV_ESCALATE_THRESHOLD": str(jev["escalateThreshold"]),
            "GATE_JEV_PROMPT": JevPrompt.DEFAULT_PROMPT,
        }

    @staticmethod
    def user_dir(env: Mapping[str, str]) -> Path:
        configured = (env.get("CLAUDE_CONFIG_DIR") or "").strip()
        if configured:
            return Path(configured).expanduser()
        home = (env.get("HOME") or "").strip()
        return (Path(home) if home else Path.home()) / ".claude"

    @classmethod
    def candidates(cls, env: Mapping[str, str], cwd: str | Path) -> list[Path]:
        """Settings files from the most specific scope to the least: local, project, user."""
        project = Path(ProjectDir.project_dir(env, cwd)) / ".claude"
        return [project / "settings.local.json", project / "settings.json", cls.user_dir(env) / "settings.json"]

    @staticmethod
    def _load(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    @classmethod
    def _enables_plugin(cls, settings: Any) -> bool:
        plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
        if not isinstance(plugins, dict):
            return False
        return any(k.split("@", 1)[0] == cls.PLUGIN and v is True for k, v in plugins.items())

    @classmethod
    def target(cls, env: Mapping[str, str], cwd: str | Path) -> Path | None:
        """The settings file of the install scope, or None when no settings file enables the plugin."""
        for path in cls.candidates(env, cwd):
            try:
                settings = cls._load(path)
            except (OSError, ValueError):
                continue
            if cls._enables_plugin(settings):
                return path
        return None

    @staticmethod
    def _write(path: Path, data: Any) -> None:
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

    @classmethod
    def apply(cls, env: Mapping[str, str], cwd: str | Path | None = None) -> str | None:
        """Add the missing defaults to the install scope's settings file. Returns a notice, or None."""
        try:
            if not GateConfig._flag(env, cls.SWITCH, True):
                return None
        except ConfigError as e:
            return f"{e}: no default settings written"
        cwd = cwd if cwd is not None else os.getcwd()
        path = cls.target(env, cwd)
        if path is None:
            return None
        try:
            settings = cls._load(path)
            block = settings.setdefault("env", {})
            if not isinstance(block, dict):
                return f"cannot write the default settings to {path}: its env is not an object"
            added = [
                name
                for name in cls.values()
                if name not in block and not (env.get(name) or "").strip()
            ]
            if not added:
                return None
            defaults = cls.values()
            for name in added:
                block[name] = defaults[name]
            cls._write(path, settings)
        except (OSError, ValueError) as e:
            return f"cannot write the default settings to {path} ({e.__class__.__name__}: {e})"
        return f"added the default settings {', '.join(added)} to {path}"
