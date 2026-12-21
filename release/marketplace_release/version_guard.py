"""The guard for pull requests: versions are set by the release workflow, not by a PR."""

import json
import re

from marketplace_release.git_runner import GitRunner
from marketplace_release.manifests import Manifests


class VersionGuard:
    """Compares the manifests at the merge-base of `base` and `head` with `head`."""

    BOT = "github-actions[bot]"
    PLUGIN_JSON = re.compile(r"^plugins/([^/]+)/\.claude-plugin/plugin\.json$")
    ADVICE = (
        "Versions are set by the release workflow after the merge (see README \"Releases\"). "
        "Revert the version change; to choose the bump level, add one label: "
        "release:major, release:minor, release:patch or release:none."
    )

    def __init__(self, git: GitRunner, base: str, head: str, actor: str):
        self._git = git
        self._base = base
        self._head = head
        self._actor = actor
        self._origin: str | None = None

    def violations(self) -> list[str]:
        if self._actor == self.BOT:
            return []
        found = self._catalog_violations()
        for name in self._plugins_at_head():
            found.extend(self._plugin_violations(name))
        return found

    def message(self) -> str:
        return "\n".join([*self.violations(), self.ADVICE])

    def _merge_base(self) -> str:
        if self._origin is None:
            self._origin = self._git.run("merge-base", self._base, self._head).strip()
        return self._origin

    def _json(self, rev: str, path: str) -> dict | None:
        text = self._git.show(rev, path)
        if text is None:
            return None
        try:
            data = json.loads(text)
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def _plugins_at_head(self) -> list[str]:
        listing = self._git.run("ls-tree", "-r", "--name-only", self._head, "plugins", ".claude-plugin")
        names = []
        for path in listing.splitlines():
            match = self.PLUGIN_JSON.match(path)
            if match:
                names.append(match.group(1))
        return sorted(names)

    def _plugin_violations(self, name: str) -> list[str]:
        path = Manifests.PLUGIN_MANIFEST.format(name=name)
        before_text = self._git.show(self._merge_base(), path)
        if before_text is None:
            return []
        after = self._json(self._head, path)
        if after is None:
            return [f"{path}: cannot be read as a JSON object at {self._head}"]
        before = self._json(self._merge_base(), path)
        if before is not None and before.get("version") != after.get("version"):
            return [self._line(path, "version", before.get("version"), after.get("version"))]
        return []

    def _catalog_violations(self) -> list[str]:
        path = Manifests.CATALOG
        before = self._json(self._merge_base(), path)
        if before is None:
            return []
        after = self._json(self._head, path)
        if after is None:
            return [f"{path}: cannot be read as a JSON object at {self._head}"]
        found = []
        old_meta = (before.get("metadata") or {}).get("version")
        new_meta = (after.get("metadata") or {}).get("version")
        if old_meta != new_meta:
            found.append(self._line(path, "metadata.version", old_meta, new_meta))
        old_entries = self._entries(before)
        for name, entry in self._entries(after).items():
            if name in old_entries and old_entries[name].get("version") != entry.get("version"):
                found.append(
                    self._line(path, f"plugins[{name}].version", old_entries[name].get("version"), entry.get("version"))
                )
        return found

    def _entries(self, catalog: dict) -> dict[str, dict]:
        entries = {}
        for entry in catalog.get("plugins") or []:
            if isinstance(entry, dict) and "name" in entry:
                entries[entry["name"]] = entry
        return entries

    def _line(self, path: str, field: str, before: object, after: object) -> str:
        return f"{path}: {field} changed from {before!r} to {after!r}"
