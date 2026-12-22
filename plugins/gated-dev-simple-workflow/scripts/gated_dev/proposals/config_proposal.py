"""One entry of the proposals file."""

import hashlib
import json
from typing import Any

from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.proposals.proposal_key import ProposalKey


class ConfigProposal:
    """The entry `raw` at `position` (from 1) of the proposals file: `{key, current, proposed, evidence, reason}`.

    The entry is untrusted: the properties give what it holds, `problems` says why it may not be offered.
    A list proposal is what it adds to `current`, so the same addition is the same proposal (`id`) on every clone.
    """

    FIELDS = ("key", "current", "proposed", "evidence", "reason")
    MIN_KEYS = 2
    ID_LENGTH = 12

    def __init__(self, raw: Any, position: int) -> None:
        self.raw = raw
        self.position = position
        self._fields: dict = raw if isinstance(raw, dict) else {}

    @property
    def key(self) -> Any:
        return self._fields.get("key")

    @property
    def current(self) -> Any:
        return self._fields.get("current")

    @property
    def proposed(self) -> Any:
        return self._fields.get("proposed")

    @property
    def evidence(self) -> Any:
        return self._fields.get("evidence")

    @property
    def reason(self) -> Any:
        return self._fields.get("reason")

    @property
    def change(self) -> Any:
        """For a list key the entries of `proposed` that are not in `current` (in order, each once), else `proposed`."""
        if not ProposalKey(self.key).is_list:
            return self.proposed
        current = self.current if isinstance(self.current, list) else []
        added: list = []
        for entry in self.proposed if isinstance(self.proposed, list) else []:
            if entry not in current and entry not in added:
                added.append(entry)
        return added

    @property
    def id(self) -> str:
        """The first hex characters of the SHA-256 of the canonical JSON of `[key, change]` (a list change sorted)."""
        change = self.change
        if ProposalKey(self.key).is_list:
            change = sorted(change, key=lambda entry: entry if isinstance(entry, str) else json.dumps(entry, sort_keys=True))
        canonical = json.dumps([self.key, change], sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("ascii")).hexdigest()[: self.ID_LENGTH]

    @property
    def label(self) -> str:
        """`proposal <position> (<key>)`, always one line."""
        name = self.key if isinstance(self.key, str) and self.key.isprintable() else json.dumps(self.key)
        return f"proposal {self.position} ({name})"

    def problems(self) -> list[str]:
        """Every reason against the entry, none twice for one cause; a key that may not be proposed ends the list."""
        if not isinstance(self.raw, dict):
            return ["not a JSON object"]
        found = [f"missing field: {field}" for field in self.FIELDS if field not in self.raw]
        found.extend(f"unknown field: {json.dumps(field)}" for field in self.raw if field not in self.FIELDS)
        if "key" in self.raw:
            key = ProposalKey(self.key)
            if problem := key.problem():
                return [*found, problem]
            found.extend(self._value_problems(key))
        if "evidence" in self.raw:
            keys = self._evidence_keys()
            if keys is None:
                found.append("evidence must be a list of ticket keys")
            elif len(keys) < self.MIN_KEYS:
                found.append(f"too little evidence: {len(keys)} ticket(s), at least {self.MIN_KEYS} are needed")
        if "reason" in self.raw:
            if not (isinstance(self.reason, str) and self.reason.strip()):
                found.append("reason must be a non-blank string")
            elif ProposalKey(self.key).hides(self.reason):
                found.append("reason holds a control, invisible or line-break character")
        return list(dict.fromkeys(found))

    def corpus_problems(self, keys: frozenset[str]) -> list[str]:
        """One reason per distinct evidence key outside the corpus `keys`; none when the evidence is not a list of keys."""
        return [f"key not in the corpus: {key}" for key in self._evidence_keys() or [] if key not in keys]

    def _value_problems(self, key: ProposalKey) -> list[str]:
        """The reasons against `current` and `proposed`; what `current` already has is never judged for its wording."""
        found: list[str] = []
        comparable = False
        if "current" in self.raw:
            if key.is_list:
                comparable = self.current is None or (isinstance(self.current, list) and all(isinstance(e, str) for e in self.current))
            else:
                comparable = self.current is None or isinstance(self.current, str)
            if not comparable:
                found.append(f"current must be null or {'a list of strings' if key.is_list else 'a string'}")
        if "proposed" not in self.raw:
            return found
        if problem := key.value_problem(self.proposed):
            return [*found, f"invalid proposed value: {problem}"]
        if not comparable:
            return found
        if not key.is_list:
            return ["changes nothing"] if self.proposed == self.current else []
        dropped = [entry for entry in self.current or [] if entry not in self.proposed]
        if dropped:
            found.append(f"drops an entry of current: {', '.join(json.dumps(entry) for entry in dropped)}")
        elif not self.change:
            found.append("changes nothing")
        return [*found, *key.wording_problems(self.change)]

    def _evidence_keys(self) -> list[str] | None:
        """The distinct evidence keys in order, or None when `evidence` is not a list of ticket keys."""
        evidence = self.evidence
        if not (isinstance(evidence, list) and all(LaunchNaming.is_safe_key(key) for key in evidence)):
            return None
        return list(dict.fromkeys(evidence))
