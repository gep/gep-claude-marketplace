"""The committed maintenance log: what each retrospective, CLAUDE.md review and bootstrap delivered."""

import json
import os
import re
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime
from typing import Any, ClassVar

from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds


class MaintLog:
    """`<workflowDir>/maint/log.json`: `{"version": 1, "<logKey>": [entry, ...]}`, one list per kind.

    `text` is the file content, or None when there is no file (an empty log). `source` names the file in error messages
    (`origin/main:<path>` or the working tree path). Parsing checks everything; a problem raises `MaintError("<source>: ...")`.
    Keys the class does not know are kept when the log is written again.

    Every entry has `at` (ISO 8601), `baseCommit` (hex, 7 to 40 characters) and `report` (relative path). The entries of the
    log key `retro` also have `n` (integer >= 1) and `tickets` (list of keys), those of `claudeMd` also `changed` (list of paths).
    """

    VERSION = 1
    RELATIVE_PATH = "maint/log.json"
    COMMIT = re.compile(r"[0-9a-f]{7,40}")
    EXTRA_FIELDS: ClassVar[dict[str, dict[str, str]]] = {
        "retro": {"n": "number", "tickets": "strings"},
        "claudeMd": {"changed": "strings"},
    }

    def __init__(self, text: str | None, *, source: str, kinds: MaintKinds | None = None) -> None:
        self.source = source
        self.kinds = kinds if kinds is not None else MaintKinds()
        self.data: dict[str, Any] = {"version": self.VERSION}
        if text is not None:
            self._parse(text)

    def entries(self, kind: str) -> list[dict[str, Any]]:
        """A copy of the entries of `kind`, oldest first."""
        return deepcopy(self.data.get(self.kinds.log_key(kind), []))

    def last(self, kind: str) -> dict[str, Any] | None:
        """The newest entry of `kind`, or None."""
        entries = self.data.get(self.kinds.log_key(kind), [])
        return deepcopy(entries[-1]) if entries else None

    def next_number(self, kind: str) -> int:
        """The highest `n` of `kind` plus one; 1 for an empty log."""
        return max((entry.get("n", 0) for entry in self.data.get(self.kinds.log_key(kind), [])), default=0) + 1

    def append(self, kind: str, entry: Mapping[str, Any]) -> None:
        """Adds a checked entry to the end of the list of `kind`."""
        key = self.kinds.log_key(kind)
        self._check_entry(key, len(self.data.get(key, [])), entry)
        self.data.setdefault(key, []).append(deepcopy(dict(entry)))

    def text(self) -> str:
        """The file content: JSON with a trailing newline."""
        return json.dumps(self.data, indent=2) + "\n"

    def _fail(self, message: str) -> MaintError:
        return MaintError(f"{self.source}: {message}")

    def _parse(self, text: str) -> None:
        try:
            data = json.loads(text)
        except ValueError as error:
            raise self._fail(f"not valid JSON ({error})") from error
        if not isinstance(data, dict):
            raise self._fail("must be a JSON object")
        if data.get("version") != self.VERSION or isinstance(data.get("version"), bool):
            raise self._fail(f"version must be {self.VERSION}")
        for kind in self.kinds.names():
            key = self.kinds.log_key(kind)
            if key not in data:
                continue
            if not isinstance(data[key], list):
                raise self._fail(f'"{key}" must be a list')
            for index, entry in enumerate(data[key]):
                self._check_entry(key, index, entry)
        self.data = data

    def _check_entry(self, key: str, index: int, entry: Any) -> None:
        where = f"{key}[{index}]"
        if not isinstance(entry, dict):
            raise self._fail(f"{where} must be an object")
        at = entry.get("at")
        if not isinstance(at, str) or not self._is_time(at):
            raise self._fail(f'{where}.at must be an ISO 8601 time string')
        commit = entry.get("baseCommit")
        if not isinstance(commit, str) or not self.COMMIT.fullmatch(commit):
            raise self._fail(f"{where}.baseCommit must be a commit hash (7 to 40 hex characters)")
        report = entry.get("report")
        if not isinstance(report, str) or not self._is_relative(report):
            raise self._fail(f"{where}.report must be a relative path inside the repo")
        for field, shape in self.EXTRA_FIELDS.get(key, {}).items():
            value = entry.get(field)
            if shape == "number" and (not isinstance(value, int) or isinstance(value, bool) or value < 1):
                raise self._fail(f"{where}.{field} must be an integer >= 1")
            if shape == "strings" and not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
                raise self._fail(f"{where}.{field} must be a list of strings")

    def _is_time(self, text: str) -> bool:
        try:
            datetime.fromisoformat(text)
        except ValueError:
            return False
        return True

    def _is_relative(self, path: str) -> bool:
        return path != "" and not os.path.isabs(path) and ".." not in re.split(r"[\\/]", path)
