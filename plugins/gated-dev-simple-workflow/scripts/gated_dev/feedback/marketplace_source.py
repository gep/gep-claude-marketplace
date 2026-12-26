"""The default target of the feedback: the repository the plugin was installed from."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from gated_dev.feedback.feedback_unavailable import FeedbackUnavailable
from gated_dev.hygiene.remote_reference import RemoteReference
from gated_dev.launch.plugin_feedback_config import PluginFeedbackConfig


class MarketplaceSource:
    """Reads Claude Code's records of installed plugins and marketplaces for the plugin at `plugin_root`; writes nothing.

    The records are no documented interface: whatever does not have the expected shape raises `FeedbackUnavailable`.
    `env` gives `CLAUDE_CONFIG_DIR` and `HOME`.
    """

    CONFIG_DIR_VARIABLE = "CLAUDE_CONFIG_DIR"
    PLUGIN_JSON = ".claude-plugin/plugin.json"
    INSTALLED = "plugins/installed_plugins.json"
    MARKETPLACES = "plugins/known_marketplaces.json"
    HINT = 'set pluginFeedback.repo in the config to "<owner>/<name>"'

    def __init__(self, plugin_root: str | Path, env: Mapping[str, str]) -> None:
        self.plugin_root = Path(plugin_root)
        self.env = env

    def repo(self) -> str:
        """`owner/name` of the GitHub repository of the plugin's marketplace."""
        marketplace = self._marketplace()
        entry = self._read(self._config_dir() / self.MARKETPLACES).get(marketplace)
        found = self._repo_of(entry.get("source") if isinstance(entry, dict) else None)
        if found is None:
            raise self._fail(f"the source of the marketplace {marketplace} is not a GitHub repository")
        return found

    def _marketplace(self) -> str:
        """The one marketplace with an install of this plugin in the directory that holds `plugin_root`.

        The version directory may differ: an update installs beside the running one.
        """
        name = self._read(self.plugin_root / self.PLUGIN_JSON).get("name")
        plugins = self._read(self._config_dir() / self.INSTALLED).get("plugins")
        directory = self.plugin_root.resolve().parent
        found: set[str] = set()
        for key, installs in plugins.items() if isinstance(plugins, dict) else ():
            plugin, _, marketplace = key.partition("@")
            listed = installs if isinstance(installs, list) else [installs]
            if plugin == name and marketplace and any(self._is_in(install, directory) for install in listed):
                found.add(marketplace)
        if len(found) != 1:
            raise self._fail(f"{'more than one' if found else 'no'} marketplace has this plugin installed here")
        return found.pop()

    def _is_in(self, install: Any, directory: Path) -> bool:
        path = install.get("installPath") if isinstance(install, dict) else None
        if not isinstance(path, str) or not Path(path).is_absolute():
            return False
        try:
            return Path(path).resolve().parent == directory
        except (OSError, ValueError):
            return False

    def _repo_of(self, source: Any) -> str | None:
        if not isinstance(source, dict):
            return None
        kind = source.get("source")
        if kind == "github":
            name = source.get("repo")
        else:
            name = self._of_url(source.get("url")) if kind == "git" else None
        match = PluginFeedbackConfig.REPO.fullmatch(name) if isinstance(name, str) else None
        return name if match and match["name"] not in PluginFeedbackConfig.NO_NAMES else None

    def _of_url(self, url: Any) -> str | None:
        """`owner/name` of a git address on a GitHub host."""
        if not isinstance(url, str):
            return None
        # `RemoteReference` cuts trailing punctuation, as for a URL in prose; the `.git` keeps a name that ends in it whole.
        remote = RemoteReference(f"{url.rstrip('/').removesuffix('.git')}.git")
        return f"{remote.owner}/{remote.repository}" if remote.github and remote.owner and remote.repository else None

    def _config_dir(self) -> Path:
        configured = self.env.get(self.CONFIG_DIR_VARIABLE)
        if configured:
            return Path(configured)
        home = self.env.get("HOME")
        return (Path(home) if home else Path.home()) / ".claude"

    def _read(self, file: Path) -> dict[str, Any]:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise self._fail(f"cannot read {file.name}") from error
        if not isinstance(data, dict):
            raise self._fail(f"{file.name} is not a JSON object")
        return data

    def _fail(self, reason: str) -> FeedbackUnavailable:
        return FeedbackUnavailable(f"cannot tell the plugin's repository: {reason}; {self.HINT}")
