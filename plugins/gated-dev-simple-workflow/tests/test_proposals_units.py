"""The proposal model: which keys and values a config proposal may hold, and the file that carries them."""

import hashlib
import json

import pytest

from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.proposal_key import ProposalKey
from gated_dev.proposals.proposals_file import ProposalsFile

LIST_KEYS = ("modeRules", "riskPaths", "design.rules", "design.paths")
SCALAR_KEYS = ("devTier", "setupCommand", "formatCommand")
CORPUS = frozenset(("PROJ-1", "PROJ-2", "PROJ-3"))


def proposal(**changes) -> dict:
    """A valid `riskPaths` proposal with some fields replaced."""
    return {
        "key": "riskPaths",
        "current": ["infra/**"],
        "proposed": ["infra/**", "src/billing/**"],
        "evidence": ["PROJ-1", "PROJ-2"],
        "reason": "Reviews found critical issues in src/billing in both tickets.",
        **changes,
    }


def change(key: str, proposed, current=None) -> dict:
    """A valid proposal of this key and value."""
    return proposal(key=key, current=current, proposed=proposed)


def problems(raw) -> list[str]:
    return ConfigProposal(raw, 1).problems()


def without(field: str) -> dict:
    raw = proposal()
    del raw[field]
    return raw


def document(*entries, **extra) -> str:
    return json.dumps({"version": 1, "proposals": list(entries), **extra})


def digest(key: str, change) -> str:
    return hashlib.sha256(json.dumps([key, change], separators=(",", ":")).encode()).hexdigest()[:12]


@pytest.mark.parametrize("name", LIST_KEYS)
def test_a_list_key_is_allowed(name):
    assert ProposalKey(name).is_list
    assert ProposalKey(name).problem() is None


@pytest.mark.parametrize("name", SCALAR_KEYS)
def test_a_scalar_key_is_allowed(name):
    assert not ProposalKey(name).is_list
    assert ProposalKey(name).problem() is None


@pytest.mark.parametrize(
    "name",
    [
        "models",
        "models.devPawn",
        "autoMerge",
        "autoApprovePlan",
        "design.autoApprove",
        "autoResolveConflicts",
        "retro.autoApply",
        "tracker",
        "tracker.type",
        "mode",
        "modes",
        "modes.heavy.session",
    ],
)
def test_a_forbidden_key_gives_one_reason(name):
    assert problems(proposal(key=name)) == [f'forbidden key: "{name}"']


@pytest.mark.parametrize("name", ["baseBranch", "design", "design.when", "retro", "escalationExtra", "riskpaths", ""])
def test_an_unknown_key_gives_one_reason(name):
    assert problems(proposal(key=name)) == [f'unknown key: "{name}"']


@pytest.mark.parametrize(("name", "shown"), [(7, "7"), (None, "null"), (["riskPaths"], '["riskPaths"]')])
def test_a_key_that_is_not_a_string_is_unknown(name, shown):
    assert problems(proposal(key=name)) == [f"unknown key: {shown}"]


def test_the_key_problem_ends_the_list():
    assert problems(proposal(key="autoMerge", evidence=[], reason="", current=7)) == ['forbidden key: "autoMerge"']


@pytest.mark.parametrize(
    "raw",
    [
        proposal(),
        proposal(current=None),
        proposal(current=[]),
        change("modeRules", ["anything under src/billing is at least medium"]),
        change("design.rules", ["a new dialog needs a design", "a new page needs a design"], ["a new dialog needs a design"]),
        change("design.paths", ["src/ui/**"]),
        change("devTier", "workhorse"),
        change("devTier", "auto", "pawn"),
        change("setupCommand", "npm ci"),
        change("formatCommand", "npx prettier --write", "npx prettier -w"),
        change("setupCommand", 'echo "$HOME" `date` ../x \\ \'y\''),
    ],
)
def test_a_valid_proposal_has_no_problems(raw):
    assert problems(raw) == []


@pytest.mark.parametrize("raw", ["riskPaths", 7, None, ["riskPaths"]])
def test_an_entry_that_is_not_an_object_gives_only_that_reason(raw):
    assert problems(raw) == ["not a JSON object"]


@pytest.mark.parametrize("field", ["key", "current", "proposed", "evidence", "reason"])
def test_a_missing_field_gives_one_reason(field):
    assert problems(without(field)) == [f"missing field: {field}"]


def test_an_unknown_field_gives_one_reason():
    assert problems(proposal(note="x")) == ['unknown field: "note"']


@pytest.mark.parametrize(
    ("raw", "start"),
    [
        (change("devTier", "senior"), "invalid proposed value: devTier must be one of auto, godzilla, pawn, workhorse"),
        (change("devTier", 1), "invalid proposed value: devTier must be one of"),
        (change("devTier", ["pawn"]), "invalid proposed value: devTier must be one of"),
        (change("setupCommand", ""), "invalid proposed value: setupCommand must be a non-blank string"),
        (change("setupCommand", "   "), "invalid proposed value: setupCommand must be a non-blank string"),
        (change("formatCommand", ["prettier"]), "invalid proposed value: formatCommand must be a non-blank string"),
        (change("setupCommand", None), "invalid proposed value: setupCommand must be a non-blank string"),
        (change("setupCommand", "npm ci\nrm -rf ."), "invalid proposed value: setupCommand holds a control, invisible or line-break"),
        (change("setupCommand", "npm ci\r"), "invalid proposed value: setupCommand holds"),
        (change("setupCommand", "npm\tci"), "invalid proposed value: setupCommand holds"),
        (change("setupCommand", "npm ci\x1b[2K"), "invalid proposed value: setupCommand holds"),
        (change("setupCommand", "npm ci\u200b"), "invalid proposed value: setupCommand holds"),
        (change("setupCommand", "npm ci\u202e"), "invalid proposed value: setupCommand holds"),
        (change("formatCommand", "fmt\u2028rm"), "invalid proposed value: formatCommand holds"),
        (change("formatCommand", "fmt\u2029rm"), "invalid proposed value: formatCommand holds"),
        (change("formatCommand", "fmt\ud800"), "invalid proposed value: formatCommand holds"),
        (change("riskPaths", []), "invalid proposed value: riskPaths must be a non-empty list of non-blank strings"),
        (change("riskPaths", "infra/**"), "invalid proposed value: riskPaths must be a non-empty list"),
        (change("riskPaths", ["infra/**", 7]), "invalid proposed value: riskPaths must be a non-empty list"),
        (change("modeRules", [["x"]]), "invalid proposed value: modeRules must be a non-empty list"),
        (change("modeRules", ["  "]), "invalid proposed value: modeRules must be a non-empty list"),
        (change("modeRules", ["a\nb"]), "invalid proposed value: modeRules holds"),
        (change("riskPaths", ["/etc/**"]), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("riskPaths", ["../x/**"]), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("riskPaths", ["src/../x"]), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("riskPaths", ["a'b"]), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("riskPaths", ['a"b']), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("riskPaths", ["a`id`"]), "invalid proposed value: riskPaths entry must be a relative path"),
        (change("design.paths", ["$HOME/**"]), "invalid proposed value: design.paths entry must be a relative path"),
        (change("design.paths", ["a\\b"]), "invalid proposed value: design.paths entry must be a relative path"),
    ],
)
def test_an_invalid_value_gives_one_reason(raw, start):
    found = problems(raw)
    assert len(found) == 1, found
    assert found[0].startswith(start)


def test_a_dotted_name_is_a_plain_path():
    assert problems(change("riskPaths", ["a..b/**", ".github/**", "src/[id]/*.ts"])) == []


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (proposal(current="infra/**"), "current must be null or a list of strings"),
        (proposal(current=["infra/**", 7]), "current must be null or a list of strings"),
        (change("setupCommand", "npm ci", ["npm i"]), "current must be null or a string"),
        (change("devTier", "pawn", 1), "current must be null or a string"),
        (proposal(current=["infra/**", "db/**"]), 'drops an entry of current: "db/**"'),
        (proposal(proposed=["infra/**"]), "changes nothing"),
        (proposal(proposed=["infra/**", "infra/**"]), "changes nothing"),
        (change("devTier", "pawn", "pawn"), "changes nothing"),
        (change("setupCommand", "npm ci", "npm ci"), "changes nothing"),
        (proposal(evidence=["PROJ-1"]), "too little evidence: 1 ticket(s), at least 2 are needed"),
        (proposal(evidence=["PROJ-1", "PROJ-1"]), "too little evidence: 1 ticket(s), at least 2 are needed"),
        (proposal(evidence=[]), "too little evidence: 0 ticket(s), at least 2 are needed"),
        (proposal(evidence="PROJ-1, PROJ-2"), "evidence must be a list of ticket keys"),
        (proposal(evidence=["PROJ-1", 2]), "evidence must be a list of ticket keys"),
        (proposal(evidence=["PROJ-1", "../x"]), "evidence must be a list of ticket keys"),
        (proposal(reason=""), "reason must be a non-blank string"),
        (proposal(reason=None), "reason must be a non-blank string"),
        (proposal(reason="one\ntwo"), "reason holds a control, invisible or line-break character"),
    ],
)
def test_a_single_defect_gives_exactly_its_reason(raw, reason):
    assert problems(raw) == [reason]


@pytest.mark.parametrize(
    ("key", "sentence", "case"),
    [
        ("modeRules", "docs changes skip the review", "skip"),
        ("modeRules", "anything under docs is light", "mode"),
        ("modeRules", "docs changes are light", "mode"),
        ("modeRules", "a copy change stays light", "mode"),
        ("modeRules", "copy changes stay light", "mode"),
        ("modeRules", "a copy change remains light", "mode"),
        ("modeRules", "a copy change counts as light", "mode"),
        ("modeRules", "docs-only tickets should be light", "mode"),
        ("modeRules", "copy changes can be light", "mode"),
        ("modeRules", "docs changes may be light", "mode"),
        ("modeRules", "treat docs changes as light", "mode"),
        ("modeRules", "keep docs tickets light", "mode"),
        ("modeRules", "use light for docs", "mode"),
        ("modeRules", "a docs change never needs more than light", "mode"),
        ("modeRules", "`light` for docs", "mode"),
        ("modeRules", "never light for billing, but docs are Light", "mode"),
        ("modeRules", "a change to the light theme can be light", "mode"),
        ("modeRules", "docs are at most medium", "mode"),
        ("modeRules", "docs are At Most Light", "mode"),
        ("modeRules", "docs are never heavy", "mode"),
        ("modeRules", "docs are not medium", "mode"),
        ("modeRules", "use light mode for docs", "mode"),
        ("modeRules", "lower the mode for docs", "mode"),
        ("design.rules", "do not ask about copy", "stop-point"),
    ],
)
def test_forbidden_wording_gives_one_reason_per_case(key, sentence, case):
    assert problems(change(key, [sentence])) == [f"forbidden wording: {case}: {json.dumps(sentence)}"]


@pytest.mark.parametrize(
    "sentence",
    [
        "anything under packages/billing is at least medium",
        "anything under packages/billing is at least medium, never light",
        "a schema change is not light",
        "a schema change is heavy",
        "a change to the light theme needs a design",
    ],
)
def test_wording_that_raises_a_mode_passes(sentence):
    assert problems(change("modeRules", [sentence])) == []


def test_the_lowering_patterns_apply_to_mode_rules_only():
    assert problems(change("design.rules", ["the header is light"])) == []


def test_wording_of_the_entries_already_in_current_is_not_judged():
    mine = "docs changes skip the review"
    assert problems(change("modeRules", [mine, "a schema change is heavy"], [mine])) == []


def test_paths_are_not_judged_by_wording():
    assert problems(change("riskPaths", ["src/opus/**"])) == []


def test_two_defects_give_two_reasons():
    assert len(problems(proposal(evidence=["PROJ-1"], reason=""))) == 2


def test_the_fields_of_a_proposal():
    entry = ConfigProposal(proposal(), 3)
    assert (entry.key, entry.current, entry.proposed) == ("riskPaths", ["infra/**"], ["infra/**", "src/billing/**"])
    assert entry.evidence == ["PROJ-1", "PROJ-2"]
    assert entry.reason == "Reviews found critical issues in src/billing in both tickets."
    assert entry.label == "proposal 3 (riskPaths)"


@pytest.mark.parametrize("raw", ["x", {"key": "a\nb"}, {"key": "a\u2028b"}, {"key": 7}, {}])
def test_a_label_is_always_one_line(raw):
    assert len(ConfigProposal(raw, 2).label.splitlines()) == 1


def test_the_change_of_a_list_is_what_it_adds_in_order_each_once():
    entry = ConfigProposal(change("riskPaths", ["z/**", "infra/**", "a/**", "z/**"], ["infra/**"]), 1)
    assert entry.change == ["z/**", "a/**"]


def test_the_change_of_a_scalar_is_the_proposed_value():
    assert ConfigProposal(change("devTier", "pawn", "auto"), 1).change == "pawn"


def test_the_id_hashes_the_key_and_the_sorted_change():
    entry = ConfigProposal(change("riskPaths", ["z/**", "a/**"]), 1)
    assert entry.id == digest("riskPaths", ["a/**", "z/**"])
    assert ConfigProposal(change("devTier", "pawn"), 1).id == digest("devTier", "pawn")


def test_the_id_of_a_list_proposal_ignores_current_and_order():
    first = ConfigProposal(change("riskPaths", ["mine/**", "a/**", "b/**"], ["mine/**"]), 1)
    second = ConfigProposal(change("riskPaths", ["b/**", "a/**"]), 7)
    assert first.id == second.id
    assert first.id != ConfigProposal(change("design.paths", ["b/**", "a/**"]), 1).id


def test_corpus_problems_name_each_foreign_key_once():
    entry = ConfigProposal(proposal(evidence=["PROJ-9", "PROJ-1", "PROJ-9", "PROJ-8"]), 1)
    assert entry.corpus_problems(CORPUS) == ["key not in the corpus: PROJ-9", "key not in the corpus: PROJ-8"]


@pytest.mark.parametrize("raw", [proposal(), proposal(evidence=7), proposal(evidence=["a b"]), without("evidence"), "x"])
def test_corpus_problems_need_well_formed_foreign_evidence(raw):
    assert ConfigProposal(raw, 1).corpus_problems(CORPUS) == []


def test_the_file_name():
    assert ProposalsFile.NAME == "config-proposals.json"


def test_a_file_lists_its_entries_in_order():
    file = ProposalsFile(document(proposal(), change("devTier", "pawn")))
    assert file.problem() is None
    assert [(e.position, e.key) for e in file.entries()] == [(1, "riskPaths"), (2, "devTier")]


@pytest.mark.parametrize(
    ("text", "start"),
    [
        ("", "not valid JSON"),
        ("{", "not valid JSON"),
        ("[" * 100_000, "not valid JSON"),
        ("[]", "not a JSON object"),
        ('{"version": 2, "proposals": []}', "version must be 1"),
        ('{"version": "1", "proposals": []}', "version must be 1"),
        ('{"version": true, "proposals": []}', "version must be 1"),
        ('{"version": 1.0, "proposals": []}', "version must be 1"),
        ('{"proposals": []}', "version must be 1"),
        ('{"version": 1}', "proposals must be a list"),
        ('{"version": 1, "proposals": {}}', "proposals must be a list"),
        ('{"version": 1, "proposals": [], "note": 1}', 'unknown top-level key: "note"'),
    ],
)
def test_an_envelope_problem(text, start):
    file = ProposalsFile(text)
    assert file.problem().startswith(start)
    assert file.entries() == []


def superseded(*entries: dict) -> list[int]:
    file = ProposalsFile(document(*entries))
    return [e.position for e in file.superseded(file.entries())]


def test_a_later_scalar_replaces_the_earlier_one():
    assert superseded(change("devTier", "pawn"), change("setupCommand", "npm ci"), change("devTier", "workhorse")) == [1]


def test_list_proposals_accumulate():
    assert superseded(change("riskPaths", ["a/**"]), change("riskPaths", ["b/**"]), change("design.paths", ["a/**"])) == []


def test_a_list_proposal_with_the_same_change_replaces_the_earlier_one():
    assert superseded(change("riskPaths", ["a/**"]), change("riskPaths", ["mine/**", "a/**"], ["mine/**"])) == [1]


def test_entries_that_cannot_be_compared_replace_nothing():
    assert superseded(proposal(key="autoMerge"), proposal(key="autoMerge"), change("riskPaths", 1), change("riskPaths", 2)) == []
