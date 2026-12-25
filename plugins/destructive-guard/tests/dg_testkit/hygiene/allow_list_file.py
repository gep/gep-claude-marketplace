"""The file that holds an allow-list."""

import json
from pathlib import Path

from dg_testkit.hygiene.allow_list import AllowList
from dg_testkit.hygiene.allow_list_error import AllowListError


class AllowListFile:
    """An allow-list in a JSON file; without a path, the one next to this module."""

    NAME = "allow_list.json"

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(__file__).with_name(self.NAME) if path is None else path

    def read(self) -> AllowList:
        """The allow-list of the file; raises AllowListError when the file cannot be read or is invalid."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise AllowListError(f"cannot read the allow-list {self.path}: {error}") from error
        return AllowList(data)
