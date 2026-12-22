"""The settings of this clone that a proposal may change."""

import json
from collections.abc import Sequence
from typing import Any

from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.proposal_key import ProposalKey


class LocalSettings:
    """The config file of the main checkout of `project`, read and changed for the keys of `ProposalKey` only.

    Every read is a fresh one: another session may have changed the file.
    """

    def __init__(self, project: TicketProject) -> None:
        self.project = project

    def value(self, key: str) -> Any:
        """The local value of `key`; one that is missing or null is the default of the config template."""
        return self._value(self._raw(), key)

    def holds(self, proposal: ConfigProposal) -> bool:
        """Whether the config already has what `proposal` would change."""
        value = self.value(proposal.key)
        if ProposalKey(proposal.key).is_list:
            return all(added in value for added in proposal.change)
        return value == proposal.proposed

    def missing(self, proposal: ConfigProposal) -> list[str]:
        """The entries that accepting the list proposal `proposal` adds here."""
        value = self.value(proposal.key)
        return [added for added in proposal.change if added not in value]

    def accept(self, proposals: Sequence[ConfigProposal]) -> str | None:
        """Writes the changes of `proposals` in one step, everything else unchanged; returns the notice of `ensure_config`.

        A list only grows, from its local value. A config that is not valid is left alone (`LaunchError`).
        """
        notice = self.project.ensure_config()
        self.project.read_config()
        raw = self._raw()
        for proposal in proposals:
            value = proposal.proposed
            if ProposalKey(proposal.key).is_list:
                local = self._value(raw, proposal.key)
                value = [*local, *(added for added in proposal.change if added not in local)]
            self._set(raw, proposal.key, value)
        self.project.write_config(raw)
        return notice

    def _raw(self) -> dict[str, Any]:
        file = self.project.config_file()[0]
        if not file.exists():
            return {}
        try:
            raw = json.loads(file.read_text(encoding="utf-8"))
        except ValueError as error:
            raise LaunchError(f"{file}: invalid JSON ({error})") from error
        if not isinstance(raw, dict):
            raise LaunchError(f"{file}: must contain a JSON object")
        return raw

    def _value(self, raw: dict[str, Any], key: str) -> Any:
        value = self._get(raw, key)
        if value is None:
            value = self._get(json.loads(TicketProject.CONFIG_TEMPLATE.read_text(encoding="utf-8")), key)
        if ProposalKey(key).is_list and not (isinstance(value, list) and all(isinstance(entry, str) for entry in value)):
            raise LaunchError(f"{self.project.config_file()[0]}: {key} must be a list of strings")
        return value

    def _get(self, raw: dict[str, Any], key: str) -> Any:
        """The value at the dotted `key`, or None."""
        value: Any = raw
        for part in key.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        return value

    def _set(self, raw: dict[str, Any], key: str, value: Any) -> None:
        *sections, name = key.split(".")
        for section in sections:
            if raw.get(section) is None:
                raw[section] = {}
            raw = raw[section]
        raw[name] = value
