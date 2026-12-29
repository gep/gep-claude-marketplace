"""The files of one released plugin as a repository of its own."""

import json
import re
import shutil
import tarfile
import tempfile
from pathlib import Path

from marketplace_release.git_runner import GitRunner
from marketplace_release.manifests import Manifests
from marketplace_release.release_error import ReleaseError


class PluginPackage:
    """The plugin directory at `tag`, without its tests, with the LICENSE and another marketplace's install commands."""

    LEFT_OUT = "tests"
    LICENSE = "LICENSE"
    README = "README.md"
    ADD_COMMAND = re.compile(r"^/plugin marketplace add \S+$", re.MULTILINE)

    def __init__(self, git: GitRunner, plugin: str, tag: str, marketplace_url: str, marketplace_name: str):
        self._git = git
        self._plugin = plugin
        self._tag = tag
        self._url = marketplace_url
        self._name = marketplace_name

    def write(self, directory: Path) -> None:
        """Write the package into `directory`, next to what is there."""
        with tempfile.TemporaryDirectory() as scratch:
            archive = Path(scratch) / "plugin.tar"
            self._git.run("archive", "--format=tar", "-o", str(archive), f"{self._tag}:plugins/{self._plugin}")
            with tarfile.open(archive) as tar:
                tar.extractall(directory, filter="data")
        shutil.rmtree(directory / self.LEFT_OUT, ignore_errors=True)
        self._add_license(directory / self.LICENSE)
        self._set_install_commands(directory / self.README)

    def _add_license(self, path: Path) -> None:
        if path.exists():
            return
        text = self._git.show(self._tag, self.LICENSE)
        if text is None:
            raise ReleaseError(f"{self._tag}: no {self.LICENSE}")
        path.write_text(text, encoding="utf-8")

    def _set_install_commands(self, path: Path) -> None:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        old = f"{self._plugin}@{self._catalog_name()}"
        if not self.ADD_COMMAND.search(text) or old not in text:
            raise ReleaseError(f"{self._tag}: {self.README} has no install commands to replace")
        text = self.ADD_COMMAND.sub(lambda _: f"/plugin marketplace add {self._url}", text)
        path.write_text(text.replace(old, f"{self._plugin}@{self._name}"), encoding="utf-8")

    def _catalog_name(self) -> str:
        return json.loads(self._git.show(self._tag, Manifests.CATALOG) or "{}").get("name", "")
