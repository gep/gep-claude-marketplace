"""A temporary copy of the real manifests."""

import json
import shutil
from pathlib import Path

from rl_testkit import REPO


class ManifestCopy:
    """The catalog and every plugin.json of the repo, copied under a temporary root."""

    def __init__(self, root: Path):
        self.root = Path(root)
        shutil.copytree(REPO / ".claude-plugin", self.root / ".claude-plugin")
        for plugin in sorted((REPO / "plugins").iterdir()):
            source = plugin / ".claude-plugin"
            if source.is_dir():
                shutil.copytree(source, self.root / "plugins" / plugin.name / ".claude-plugin")

    def text(self, relative: str) -> str:
        return (self.root / relative).read_text(encoding="utf-8")

    def data(self, relative: str) -> dict:
        return json.loads(self.text(relative))

    def write(self, relative: str, text: str) -> None:
        (self.root / relative).write_text(text, encoding="utf-8")

    def edit(self, relative: str, change) -> None:
        """Load a manifest, let `change(data)` alter it and write it back in the tool's format."""
        data = self.data(relative)
        change(data)
        self.write(relative, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
