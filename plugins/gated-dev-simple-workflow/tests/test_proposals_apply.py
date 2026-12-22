"""What a clone does with the proposals: its local settings, the answers it recorded, and what is still pending."""

import json
import os
from datetime import UTC, datetime

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.proposals.config_proposal import ConfigProposal
from gated_dev.proposals.local_settings import LocalSettings
from gated_dev.proposals.pending_proposals import PendingProposals
from gated_dev.proposals.proposal_answers import ProposalAnswers

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
DEFAULT_GLOBS = json.loads(TicketProject.CONFIG_TEMPLATE.read_text())["riskPaths"]


def raw(key: str, proposed, current=None, **changes) -> dict:
    return {"key": key, "current": current, "proposed": proposed, "evidence": ["PROJ-1", "PROJ-2"], "reason": "Seen in both tickets.", **changes}


def entry(key: str, proposed, current=None) -> ConfigProposal:
    return ConfigProposal(raw(key, proposed, current), 1)


def document(*entries) -> str:
    return json.dumps({"version": 1, "proposals": list(entries)})


@pytest.fixture
def project(tmp_path):
    """Builds the project at `tmp_path`, with this content (or none) as its config file."""

    def make(config=None) -> TicketProject:
        p = TicketProject(tmp_path, lambda file, argv: CompletedRun(".git\n", ""))
        if config is not None:
            path = tmp_path / TicketProject.CONFIG_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(config if isinstance(config, str) else json.dumps(config))
        return p

    return make


def written(project: TicketProject) -> dict:
    return json.loads(project.config_file()[0].read_text(encoding="utf-8"))


@pytest.fixture
def answers(tmp_path) -> ProposalAnswers:
    return ProposalAnswers(tmp_path / "answers", lambda: NOW, lambda pid: True)


# --- TicketProject.write_config -------------------------------------------------


def test_write_config_replaces_the_file_and_leaves_nothing_behind(project):
    p = project({"devTier": "auto"})
    p.write_config({"modeRules": ["é"], "devTier": "pawn"})
    file = p.config_file()[0]
    assert file.read_text(encoding="utf-8") == '{\n  "modeRules": [\n    "é"\n  ],\n  "devTier": "pawn"\n}\n'
    assert [x.name for x in file.parent.iterdir()] == ["config.json"]


def test_write_config_writes_through_a_link(project, tmp_path):
    p = project({})
    file = p.config_file()[0]
    target = tmp_path / "shared.json"
    file.replace(target)
    file.symlink_to(target)
    p.write_config({"devTier": "pawn"})
    assert file.is_symlink()
    assert json.loads(target.read_text()) == {"devTier": "pawn"}


# --- LocalSettings: reading ----------------------------------------------------


@pytest.mark.parametrize("config", [None, {}, {"riskPaths": None, "design": None}])
def test_a_missing_or_null_value_is_the_default(project, config):
    settings = LocalSettings(project(config))
    assert settings.value("riskPaths") == DEFAULT_GLOBS
    assert settings.value("modeRules") == []
    assert settings.value("design.paths") == []
    assert settings.value("devTier") == "auto"
    assert settings.value("setupCommand") is None


def test_a_set_value_is_the_local_one(project):
    settings = LocalSettings(project({"riskPaths": [], "design": {"rules": ["a"]}, "setupCommand": "make"}))
    assert settings.value("riskPaths") == []
    assert settings.value("design.rules") == ["a"]
    assert settings.value("setupCommand") == "make"


@pytest.mark.parametrize("value", ["infra/**", ["a", 1], {}, 0])
def test_a_list_setting_of_another_type_is_an_error_naming_the_key(project, value):
    with pytest.raises(LaunchError, match="riskPaths must be a list of strings"):
        LocalSettings(project({"riskPaths": value})).value("riskPaths")


def test_an_unreadable_config_is_an_error(project):
    with pytest.raises(LaunchError, match="invalid JSON"):
        LocalSettings(project("{")).value("devTier")


def test_a_list_proposal_is_held_when_everything_it_adds_is_there(project):
    settings = LocalSettings(project({"riskPaths": ["c", "b"]}))
    assert settings.holds(entry("riskPaths", ["a", "b"], ["a"]))
    assert not settings.holds(entry("riskPaths", ["b", "d"]))


def test_a_scalar_proposal_is_held_when_it_is_equal(project):
    settings = LocalSettings(project({"devTier": "pawn"}))
    assert settings.holds(entry("devTier", "pawn"))
    assert not settings.holds(entry("devTier", "workhorse"))
    assert not settings.holds(entry("setupCommand", "make"))


# --- LocalSettings: accepting ---------------------------------------------------


def test_accepting_a_list_adds_only_what_is_missing_and_keeps_the_rest(project):
    p = project()
    p.ensure_config()
    p.write_config({**written(p), "riskPaths": ["mine/**", "b/**"], "baseBranch": "develop"})
    before = written(p)
    # `theirs/**` is in the `current` of the developer whose retrospective proposed it: it is not part of the change.
    notice = LocalSettings(p).accept([entry("riskPaths", ["theirs/**", "a/**", "b/**"], ["theirs/**"])])
    assert notice is None
    assert written(p) == {**before, "riskPaths": ["mine/**", "b/**", "a/**"]}


@pytest.mark.parametrize("config", [{}, {"riskPaths": None}])
def test_accepting_keeps_the_default_globs_when_none_are_set(project, config):
    p = project(config)
    LocalSettings(p).accept([entry("riskPaths", ["src/billing/**"])])
    assert written(p)["riskPaths"] == [*DEFAULT_GLOBS, "src/billing/**"]


@pytest.mark.parametrize("design", [None, {}, {"when": "never", "paths": ["web/**"]}])
def test_accepting_a_design_list_sets_it_inside_design(project, design):
    p = project({"design": design})
    LocalSettings(p).accept([entry("design.paths", ["app/**"])])
    assert written(p)["design"]["paths"] == [*(design or {}).get("paths", []), "app/**"]
    assert p.read_config()["design"]["when"] == ("never" if design else "auto")


def test_accepting_several_proposals_writes_once(project, monkeypatch):
    p = project({})
    writes = []
    write = p.write_config
    p.ensure_config()
    monkeypatch.setattr(p, "write_config", lambda config: (writes.append(config), write(config)))
    LocalSettings(p).accept([entry("modeRules", ["a"]), entry("modeRules", ["b", "a"]), entry("setupCommand", "npm ci && make"), entry("devTier", "workhorse")])
    assert len(writes) == 1
    assert (written(p)["modeRules"], written(p)["setupCommand"], written(p)["devTier"]) == (["a", "b"], "npm ci && make", "workhorse")
    p.read_config()


def test_accepting_creates_a_missing_config_and_returns_the_notice(project):
    p = project()
    assert "from the template" in LocalSettings(p).accept([entry("devTier", "pawn")])
    assert written(p) == {**json.loads(TicketProject.CONFIG_TEMPLATE.read_text()), "devTier": "pawn"}


def test_accepting_into_an_invalid_config_changes_nothing(project):
    text = '{"nope": 1}'
    p = project(text)
    with pytest.raises(LaunchError, match="unknown key"):
        LocalSettings(p).accept([entry("devTier", "pawn")])
    assert p.config_file()[0].read_text() == text


# --- ProposalAnswers -----------------------------------------------------------


def test_answers_round_trip(answers, tmp_path):
    answers.load()
    listed, scalar = entry("riskPaths", ["b", "a"]), entry("setupCommand", "make")
    with answers.locked():
        answers.record(listed, "accepted")
        answers.record(scalar, "declined")
        answers.save()
    at = "2026-12-22T09:00:00Z"
    assert json.loads((tmp_path / "answers" / "answers.json").read_text()) == {
        "version": 1,
        "answers": [
            {"id": listed.id, "key": "riskPaths", "change": ["b", "a"], "answer": "accepted", "at": at},
            {"id": scalar.id, "key": "setupCommand", "change": "make", "answer": "declined", "at": at},
        ],
    }
    assert [x.name for x in (tmp_path / "answers").iterdir()] == ["answers.json"]
    again = ProposalAnswers(tmp_path / "answers", lambda: NOW, lambda pid: True)
    again.load()
    assert again.answered(listed.id) and again.answered(scalar.id)
    assert not again.answered("0" * 12)


def test_loading_without_a_file_creates_nothing(answers, tmp_path):
    answers.load()
    assert not answers.answered("0" * 12)
    assert not (tmp_path / "answers").exists()


def test_an_unknown_answer_is_refused(answers):
    with pytest.raises(LaunchError, match="unknown answer"):
        answers.record(entry("devTier", "pawn"), "maybe")


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "{}",
        '{"version": 2, "answers": []}',
        '{"version": true, "answers": []}',
        '{"version": 1}',
        '{"version": 1, "answers": {}}',
        '{"version": 1, "answers": [1]}',
        '{"version": 1, "answers": [{"answer": "accepted"}]}',
        '{"version": 1, "answers": [{"id": "000000000000", "answer": "maybe"}]}',
        '{"version": 1, "answers": [{"id": "000000000000", "answer": []}]}',
    ],
)
def test_a_broken_answers_file_is_an_error_and_stays(answers, tmp_path, text):
    path = tmp_path / "answers" / "answers.json"
    path.parent.mkdir()
    path.write_text(text)
    with pytest.raises(LaunchError, match=r"answers\.json"):
        answers.load()
    assert path.read_text() == text


def test_a_held_lock_is_an_error(answers, tmp_path):
    (tmp_path / "answers").mkdir()
    (tmp_path / "answers" / "answers.lock").write_text(f"{os.getpid()}\n")
    with pytest.raises(LaunchError, match="another command is answering config proposals"), answers.locked():
        pass


# --- PendingProposals ----------------------------------------------------------


@pytest.fixture
def pending(project, answers):
    """The `PendingProposals` of this text over this config."""
    return lambda text, config=None: PendingProposals(text, LocalSettings(project(config)), answers)


def test_no_file_means_nothing_pending(pending):
    assert (pending(None).pending, pending(None).ignored) == ([], None)


def test_valid_proposals_are_pending_in_file_order(pending):
    found = pending(document(raw("setupCommand", "make"), raw("riskPaths", ["a"]), raw("modeRules", ["b"])))
    assert [p.key for p in found.pending] == ["setupCommand", "riskPaths", "modeRules"]
    assert found.ignored is None


def test_an_answered_proposal_is_not_pending(pending, answers):
    text = document(raw("setupCommand", "make"), raw("riskPaths", ["a"]))
    answers.record(entry("setupCommand", "make"), "declined")
    answers.record(entry("riskPaths", ["x", "a"], ["x"]), "accepted")
    assert pending(text).pending == []
    assert [p.proposed for p in pending(document(raw("setupCommand", "make all"))).pending] == ["make all"]


def test_a_held_proposal_is_not_pending(pending):
    assert pending(document(raw("devTier", "pawn"), raw("riskPaths", ["a"])), {"devTier": "pawn", "riskPaths": ["a"]}).pending == []


def test_only_the_last_valid_proposal_of_a_scalar_key_is_pending(pending):
    text = document(raw("devTier", "pawn"), raw("devTier", "workhorse"), raw("devTier", "giant"))
    assert [p.proposed for p in pending(text).pending] == ["workhorse"]


def test_an_answered_newer_proposal_still_replaces_the_older(pending, answers):
    answers.record(entry("devTier", "workhorse"), "declined")
    assert pending(document(raw("devTier", "pawn"), raw("devTier", "workhorse"))).pending == []


def test_invalid_entries_are_ignored_in_one_line(pending):
    found = pending(document(raw("autoMerge", True), raw("devTier", "pawn"), raw("setupCommand", "a\nb", reason=""), 7))
    assert [p.key for p in found.pending] == ["devTier"]
    assert found.ignored == (
        'ignored config proposals: proposal 1 (autoMerge): forbidden key: "autoMerge"; '
        "proposal 3 (setupCommand): invalid proposed value: setupCommand holds a control, invisible or line-break character; "
        "proposal 4 (null): not a JSON object"
    )


@pytest.mark.parametrize("text", ["{", "[]", '{"version": 2, "proposals": []}', '{"version": 1, "proposals": [], "a\\nb": 1}'])
def test_an_unusable_file_is_ignored_in_one_line(pending, text):
    found = pending(text)
    assert found.pending == []
    assert found.ignored.startswith("ignored config proposals: config-proposals.json: ")
    assert "\n" not in found.ignored
