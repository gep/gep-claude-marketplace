"""The config keys a bootstrap may propose: shown next to their current values, written only for the keys that are named."""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from gated_dev.launch.config_fill import ConfigFill
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.maint.maint_error import MaintError


class ConfigProposal:
    """A proposal file (`{"<key>": {"value", "evidence"}}`) against the config of the main checkout of `project`.

    The two commands run on the developer's machine, so their evidence is repository paths only, never a pull request. A list
    proposal only adds to the current list. Every failure raises `MaintError` before anything is written.
    """

    COMMAND_KEYS = ("setupCommand", "formatCommand")
    LIST_KEYS = ("riskPaths", "modeRules", "design.paths")
    KEYS = (*COMMAND_KEYS, *LIST_KEYS)
    PR_REFERENCE = re.compile(r"#[0-9]")
    REPO_PATH = re.compile(r"(?!/)(?!.*://)\S+")

    def __init__(self, project: TicketProject, err: Callable[[str], None]) -> None:
        self.project = project
        self.err = err

    def run(self, source: str | None, apply: Sequence[str] = ()) -> dict[str, Any]:
        """`{config, keys, applied}`; `source` is the proposal file, `apply` the keys to write."""
        proposal = self._proposal(source) if source is not None else {}
        for key in apply:
            if key not in self.KEYS:
                raise MaintError(f"unknown key {key!r} (use {', '.join(self.KEYS)})")
            if key not in proposal:
                raise MaintError(f"{key} is not in the proposal")
        file = self.project.config_file()[0]
        rows = self._rows(file, proposal)
        chosen = [row for row in rows if row["key"] in apply and row["changed"]]
        if chosen:
            file = self._write(chosen)
        return {"config": str(file), "keys": rows, "applied": [row["key"] for row in chosen]}

    def _proposal(self, source: str) -> dict[str, Any]:
        try:
            proposal = json.loads(Path(source).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise MaintError(f"cannot read {source}: {error}") from error
        if not isinstance(proposal, dict):
            raise MaintError(f"{source}: must be a JSON object")
        for key, entry in proposal.items():
            self._check(source, key, entry)
        return proposal

    def _check(self, source: str, key: str, entry: Any) -> None:
        if key not in self.KEYS:
            raise MaintError(f"{source}: unknown key {key!r} (use {', '.join(self.KEYS)})")
        where = f"{source}: {key}"
        if not isinstance(entry, dict) or set(entry) != {"value", "evidence"}:
            raise MaintError(f"{where} must be an object with value and evidence")
        value, evidence = entry["value"], entry["evidence"]
        if not (evidence and self._are_texts(evidence)):
            raise MaintError(f"{where}: evidence must be a non-empty list of strings")
        if key in self.LIST_KEYS:
            if not self._are_texts(value):
                raise MaintError(f"{where}: value must be a list of non-empty strings")
            return
        # isprintable: no line break, and no control or bidi character that would hide a part of the command from the developer.
        if not (isinstance(value, str) and value.strip() and value.isprintable()):
            raise MaintError(f"{where}: value must be a non-empty command on one line")
        if any(self.PR_REFERENCE.search(item) for item in evidence) or not any(self._is_repo_path(item) for item in evidence):
            raise MaintError(f"{where}: a command needs a repository path as evidence and takes no pull request")

    def _are_texts(self, items: Any) -> bool:
        return isinstance(items, list) and all(isinstance(item, str) and item.strip() for item in items)

    def _is_repo_path(self, item: str) -> bool:
        return self.REPO_PATH.fullmatch(item) is not None and ".." not in item.split("/")

    def _data(self, file: Path) -> dict[str, Any]:
        """The config object as written (`read_config` has already checked it); `{}` without a file."""
        if not file.exists():
            return {}
        return json.loads(file.read_text(encoding="utf-8"))

    def _value(self, data: Mapping[str, Any], key: str) -> Any:
        value: Any = data
        for part in key.split("."):
            value = value.get(part) if isinstance(value, Mapping) else None
        return value

    def _rows(self, file: Path, proposal: Mapping[str, Any]) -> list[dict[str, Any]]:
        data = self._data(file)
        template = self._data(TicketProject.CONFIG_TEMPLATE)
        rows = []
        for key in self.KEYS:
            current = self._value(data, key)
            if current is None:
                current = self._value(template, key)
            row = {"key": key, "current": current, "proposed": None, "added": [], "evidence": [], "changed": False}
            if key in proposal:
                value = proposal[key]["value"]
                row["evidence"] = proposal[key]["evidence"]
                if key in self.LIST_KEYS:
                    if not isinstance(current, list):
                        raise MaintError(f"{file}: {key} is not a list; correct it first")
                    row["added"] = [item for item in dict.fromkeys(value) if item not in current]
                    row["proposed"] = [*current, *row["added"]]
                    row["changed"] = bool(row["added"])
                else:
                    row["proposed"] = value
                    row["changed"] = value != current
            rows.append(row)
        return rows

    def _write(self, rows: Sequence[Mapping[str, Any]]) -> Path:
        """Writes the proposed values of `rows` into the config file, which `ensure_config` creates or moves first; returns it."""
        notice = self.project.ensure_config()
        if notice:
            self.err(notice)
        file = self.project.config_file()[0]
        data = self._data(file)
        for row in rows:
            *parents, name = row["key"].split(".")
            target = data
            for parent in parents:
                target[parent] = dict(target.get(parent) or {})
                target = target[parent]
            target[name] = row["proposed"]
        self.project.replace_file(file, ConfigFill(data, {}).text())
        return file
