"""The proposals file in the retrospective check: what a run may add, and what it must keep."""

import json

import pytest

from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.proposals.proposals_check import ProposalsCheck
from gd_testkit.retro_repo import RetroRepo

PROPOSALS = f"{RetroRepo.WORKFLOW_DIR}/config-proposals.json"
CORPUS = frozenset(("PROJ-1", "PROJ-2", "PROJ-3"))


def proposal(**changes) -> dict:
    return {
        "key": "riskPaths",
        "current": None,
        "proposed": ["src/billing/**"],
        "evidence": ["PROJ-1", "PROJ-2"],
        "reason": "Reviews found critical issues in src/billing in both tickets.",
        **changes,
    }


def tier(value: str, **changes) -> dict:
    return proposal(key="devTier", proposed=value, **changes)


def document(*entries: dict) -> str:
    return json.dumps({"version": 1, "proposals": list(entries)}, indent=2) + "\n"


# Proposed by an earlier run: its tickets are not in the corpus of this one.
EARLIER = proposal(proposed=["db/**"], evidence=["OLD-1", "OLD-2"])
EARLIER_TIER = tier("pawn", evidence=["OLD-1", "OLD-2"])


def reasons(old: str | None, new: str | None) -> list[str]:
    return [p.reason for p in ProposalsCheck(PROPOSALS, old, new, CORPUS).problems()]


def test_a_new_valid_proposal_passes():
    assert reasons(None, document(proposal())) == []


def test_an_empty_list_passes():
    assert reasons(None, document()) == []


def test_a_problem_names_the_file_without_a_line():
    found = ProposalsCheck(PROPOSALS, None, document(proposal(reason="")), CORPUS).problems()
    assert [(p.file, p.line, p.reason) for p in found] == [(PROPOSALS, None, "proposal 1 (riskPaths): reason must be a non-blank string")]
    assert isinstance(found[0], GuidanceProblem)


def test_an_unreadable_file_is_one_problem():
    assert reasons(document(EARLIER), None) == ["not a readable UTF-8 file"]


def test_an_envelope_problem_is_one_problem():
    found = reasons(document(EARLIER), "{")
    assert len(found) == 1
    assert found[0].startswith("not valid JSON")


def test_an_earlier_proposal_is_not_judged_again():
    assert reasons(document(EARLIER), document(EARLIER, proposal())) == []


def test_an_invalid_earlier_proposal_is_not_judged_again():
    bad = proposal(key="autoMerge")
    assert reasons(document(bad), document(bad)) == []


def test_an_invalid_earlier_proposal_may_be_removed():
    assert reasons(document(proposal(key="autoMerge")), document()) == []


def test_a_new_proposal_needs_evidence_from_the_corpus():
    assert reasons(None, document(proposal(evidence=["PROJ-1", "OLD-1"]))) == ["proposal 1 (riskPaths): key not in the corpus: OLD-1"]


def test_a_changed_earlier_proposal_is_judged_and_reported_as_changed():
    changed = {**EARLIER, "reason": "Rewritten."}
    assert reasons(document(EARLIER), document(changed)) == [
        "proposal 1 (riskPaths): key not in the corpus: OLD-1",
        "proposal 1 (riskPaths): key not in the corpus: OLD-2",
        "earlier proposal removed or changed: riskPaths",
    ]


def test_a_removed_earlier_proposal_is_reported():
    assert reasons(document(EARLIER), document()) == ["earlier proposal removed or changed: riskPaths"]


def test_a_newer_scalar_replaces_the_older_one():
    assert reasons(document(EARLIER_TIER), document(tier("workhorse"))) == []


def test_an_older_scalar_that_stays_next_to_the_newer_one_is_reported():
    assert reasons(document(EARLIER_TIER), document(EARLIER_TIER, tier("workhorse"))) == [
        "proposal 1 (devTier): replaced by a later proposal: remove it"
    ]


def test_a_removed_scalar_needs_a_replacement_of_the_same_key():
    other = proposal(key="setupCommand", proposed="npm ci")
    assert reasons(document(EARLIER_TIER), document(other)) == ["earlier proposal removed or changed: devTier"]


def test_a_removed_list_proposal_is_not_replaced_by_another_one():
    assert reasons(document(EARLIER), document(proposal())) == ["earlier proposal removed or changed: riskPaths"]


def test_the_same_list_change_twice_is_reported():
    assert reasons(None, document(proposal(), proposal(reason="Again."))) == [
        "proposal 1 (riskPaths): replaced by a later proposal: remove it"
    ]


@pytest.mark.parametrize("old", [None, "{", '{"version": 2, "proposals": []}'])
def test_an_unreadable_earlier_file_counts_as_empty(old):
    assert reasons(old, document(proposal())) == []
