"""Publishing a released plugin to a repository that holds only that plugin."""

import json
import sys
import tempfile
from pathlib import Path
from typing import TextIO

from marketplace_release.git_runner import GitRunner
from marketplace_release.last_release import LastRelease
from marketplace_release.plugin_package import PluginPackage
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_version import ReleaseVersion


class PluginPublisher:
    """Replaces the content of the `target` repository with the newest release of `plugin`, as one commit."""

    MANIFEST = ".claude-plugin/plugin.json"

    def __init__(
        self,
        git: GitRunner,
        plugin: str,
        target: str,
        marketplace_url: str,
        marketplace_name: str,
        remote: str = "origin",
        branch: str = "main",
        out: TextIO | None = None,
    ):
        self._git = git
        self._plugin = plugin
        self._target = target
        self._marketplace = (marketplace_url, marketplace_name)
        self._remote = remote
        self._branch = branch
        self._out = out

    def publish(self, push: bool = False) -> int:
        self._git.run("fetch", "-q", "--tags", self._remote, self._branch)
        tag = LastRelease(self._git, self._plugin, "FETCH_HEAD").tag()
        if tag is None:
            raise ReleaseError(f"{self._plugin}: no release tag on {self._remote}/{self._branch}")
        with tempfile.TemporaryDirectory() as scratch:
            self._git.run("clone", "-q", self._target, str(Path(scratch) / "copy"))
            return self._update(self._git.at(Path(scratch) / "copy"), tag, push)

    def _update(self, copy: GitRunner, tag: str, push: bool) -> int:
        self._check_target(copy, ReleaseVersion(tag.removeprefix(f"{self._plugin}/v")))
        copy.run("rm", "-r", "-q", "--ignore-unmatch", ".")
        PluginPackage(self._git, self._plugin, tag, *self._marketplace).write(copy.cwd)
        copy.run("add", "-A", "--force")
        if not copy.run("status", "--porcelain").strip():
            self._say(f"{tag}: already published")
            return 0
        self._commit(copy, tag)
        self._say(copy.run("show", "--stat", "--format=%s", "HEAD").strip())
        if not push:
            self._say("not pushed (add --push)")
            return 0
        branch = copy.run("symbolic-ref", "--short", "HEAD").strip()
        copy.run("push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        self._say(f"{tag}: pushed to {branch}")
        return 0

    def _check_target(self, copy: GitRunner, version: ReleaseVersion) -> None:
        """The target is empty or holds this plugin, in no newer version."""
        if not copy.ok("rev-parse", "--verify", "-q", "HEAD"):
            return
        try:
            data = json.loads(copy.show("HEAD", self.MANIFEST) or "")
        except ValueError:
            data = None
        if not isinstance(data, dict) or data.get("name") != self._plugin:
            raise ReleaseError(f"the target repository does not hold the plugin {self._plugin}")
        if ReleaseVersion(data.get("version")) > version:
            raise ReleaseError(f"the target repository has {data['version']}, newer than the release {version}")

    def _commit(self, copy: GitRunner, tag: str) -> None:
        for key in ("user.name", "user.email"):
            value = self._git.run("config", key, check=False).strip()
            if value:
                copy.run("config", key, value)
        source = self._git.run("rev-parse", f"{tag}^{{commit}}").strip()
        subject = f"chore(release): {tag.replace('/', ' ')}"
        copy.run("commit", "-q", "-m", subject, "-m", f"Packaged from {tag} ({source}), without the tests.")

    def _say(self, text: str) -> None:
        print(text, file=self._out or sys.stdout, flush=True)
