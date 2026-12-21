"""The version manifests of the marketplace: the catalog and every plugin.json."""

import json
from pathlib import Path

from marketplace_release.release_error import ReleaseError
from marketplace_release.release_version import ReleaseVersion


class Manifests:
    """Reads, checks and rewrites .claude-plugin/marketplace.json and plugins/*/.claude-plugin/plugin.json."""

    CATALOG = ".claude-plugin/marketplace.json"
    PLUGIN_MANIFEST = "plugins/{name}/.claude-plugin/plugin.json"

    def __init__(self, root: Path):
        self._root = Path(root)

    def plugins(self) -> list[str]:
        directory = self._root / "plugins"
        if not directory.is_dir():
            return []
        return sorted(
            entry.name for entry in directory.iterdir() if (entry / ".claude-plugin" / "plugin.json").is_file()
        )

    def version(self, plugin: str) -> ReleaseVersion:
        data = self._load(self.PLUGIN_MANIFEST.format(name=plugin))
        return ReleaseVersion(data.get("version"))

    def metadata_version(self) -> ReleaseVersion:
        metadata = self._load(self.CATALOG).get("metadata")
        if not isinstance(metadata, dict):
            raise ReleaseError(f"{self.CATALOG}: no metadata object")
        return ReleaseVersion(metadata.get("version"))

    def problems(self) -> list[str]:
        problems = []
        try:
            catalog = self._load(self.CATALOG)
        except ReleaseError as error:
            return [str(error)]
        metadata = catalog.get("metadata")
        self._check_version(problems, f"{self.CATALOG} metadata.version", (metadata or {}).get("version"))
        entries = {}
        for entry in catalog.get("plugins") or []:
            if isinstance(entry, dict) and "name" in entry:
                entries[entry["name"]] = entry
        for name in self._plugin_directories():
            path = self.PLUGIN_MANIFEST.format(name=name)
            try:
                data = self._load(path)
            except ReleaseError as error:
                problems.append(str(error))
                continue
            self._check_version(problems, f"{path} version", data.get("version"))
            entry = entries.get(name)
            if entry is None:
                problems.append(f"{name}: no entry in {self.CATALOG}")
                continue
            self._check_version(problems, f"{self.CATALOG} entry {name} version", entry.get("version"))
            for key in ("version", "description"):
                if data.get(key) != entry.get(key):
                    problems.append(f"{name}: {key} differs between {path} and {self.CATALOG}")
        return problems

    def apply(self, versions: dict[str, ReleaseVersion], metadata: ReleaseVersion | None) -> list[str]:
        changed = []
        catalog = self._load(self.CATALOG)
        catalog_changed = False
        entries = {entry.get("name"): entry for entry in catalog.get("plugins") or [] if isinstance(entry, dict)}
        for name in sorted(versions):
            path = self.PLUGIN_MANIFEST.format(name=name)
            data = self._load(path)
            entry = entries.get(name)
            if entry is None:
                raise ReleaseError(f"{name}: no entry in {self.CATALOG}")
            new = str(versions[name])
            if data.get("version") != new:
                data["version"] = new
                self._write(path, data)
                changed.append(path)
            if entry.get("version") != new:
                entry["version"] = new
                catalog_changed = True
        if metadata is not None:
            target = catalog.get("metadata")
            if not isinstance(target, dict):
                raise ReleaseError(f"{self.CATALOG}: no metadata object")
            if target.get("version") != str(metadata):
                target["version"] = str(metadata)
                catalog_changed = True
        if catalog_changed:
            self._write(self.CATALOG, catalog)
            changed.append(self.CATALOG)
        return sorted(changed)

    def _plugin_directories(self) -> list[str]:
        directory = self._root / "plugins"
        if not directory.is_dir():
            return []
        return sorted(entry.name for entry in directory.iterdir() if entry.is_dir())

    def _check_version(self, problems: list[str], where: str, value: object) -> None:
        try:
            ReleaseVersion(value)
        except ReleaseError:
            problems.append(f"{where} is not X.Y.Z: {value!r}")

    def _load(self, relative: str) -> dict:
        path = self._root / relative
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ReleaseError(f"{relative}: file not found") from None
        except (OSError, ValueError) as error:
            raise ReleaseError(f"{relative}: cannot read JSON ({error})") from None
        if not isinstance(data, dict):
            raise ReleaseError(f"{relative}: not a JSON object")
        return data

    def _write(self, relative: str, data: dict) -> None:
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        (self._root / relative).write_text(text, encoding="utf-8")
