"""PR merge conflicts in the /ticket skill: section 9f and the places that lead to it (sections 0, 2, 6, 9, 9c, 9d)."""

import json
import re

from gd_testkit import GD

SKILL = GD / "skills" / "ticket" / "SKILL.md"
OPTIONS = ("**Take over manually (recommended)**", "**Retry**", "**Leave the PR as it is**")


def _text() -> str:
    return SKILL.read_text(encoding="utf-8")


def _section(heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=\n## |\Z)", _text(), re.DOTALL | re.MULTILINE)
    assert match, heading
    return match.group(1)


def _step(section: str, number: int) -> str:
    match = re.search(rf"^{number}\. (.*?)(?=\n\d+\. |\Z)", section, re.DOTALL | re.MULTILINE)
    assert match, number
    return match.group(0)


def _conflicts() -> str:
    return _section("9f. Resolve PR merge conflicts")


def _intro() -> str:
    return _conflicts().split("\n1. ")[0]


def _in_order(text: str, *needles: str) -> None:
    position = -1
    for needle in needles:
        found = text.find(needle, position + 1)
        assert found > position, needle
        position = found


def _contains(text: str, *needles: str) -> None:
    for needle in needles:
        assert needle in text, needle


# Section 9f


def test_section_sits_between_auto_merge_and_abort():
    _in_order(_text(), "\n## 9e. ", "\n## 9f. Resolve PR merge conflicts", "\n## 10. Abort")


def test_section_has_the_seven_steps_in_order():
    names = ["Check", "Pick up an interrupted resolution", "Merge", "Resolve", "Verify, then push", "Record", "Ask"]
    assert re.findall(r"^(\d)\. \*\*(.+?)\.\*\*", _conflicts(), re.MULTILINE) == [(str(n), name) for n, name in enumerate(names, 1)]


def test_intro_sets_who_resolves_and_what_is_never_done():
    _contains(
        _intro(),
        "no subagent",
        "stays `done`",
        "Never rebase, force push or `reset`",
        "`-X ours`/`theirs`",
        "`checkout --ours`/`--theirs`",
        "push only the ticket branch",
    )


def test_light_mode_resolves_without_asking_too():
    _contains(_intro(), "same in every mode", "light mode resolves without asking", "no review stage")


def test_intro_gives_the_shape_of_the_state_field():
    block = re.search(r"```json\n(.*?)```", _intro(), re.DOTALL)
    assert block
    record = json.loads("{" + block.group(1) + "}")["prConflicts"]
    assert list(record) == ["handledBaseHead", "rounds", "current"]
    assert list(record["rounds"][0]) == ["base", "baseHead", "commit", "paths", "at"]
    assert list(record["current"]) == ["status", "baseHead", "commit", "at"]
    assert record["current"]["status"] == "resolving | asking | manual"


def test_check_reads_the_pr_the_config_and_the_tree_before_anything_changes():
    step = _step(_conflicts(), 1)
    _in_order(step, "--json state,baseRefName", "`resolvePrConflicts` is `false`", "step 2", "`baseRefName` differs", "**Limit.**")
    _contains(step, "status --porcelain", "`MERGE_HEAD`", "never aborted here", "section 9d")


def test_limit_is_the_configured_number_of_rounds_kept_in_the_state():
    step = _step(_conflicts(), 1)
    limit = step.split("**Limit.**")[1]
    _contains(limit, "`prConflicts.rounds`", "`maxConflictRounds`", "default 5", "with `2` the third conflict asks", "do not resolve", "step 7", "`state.json`", "**Retry**")


def test_pick_up_records_a_finished_push_and_drops_only_its_own_merge():
    step = _step(_conflicts(), 2)
    _in_order(step, "`current.commit`", "merge-base --is-ancestor", "step 6", "only when `HEAD` is detached", "merge --abort", "switch <branch>")
    _contains(step, "`resolving`", "No question", "the developer's")


def test_merge_is_built_on_a_detached_head_from_an_up_to_date_branch():
    step = _step(_conflicts(), 3)
    _in_order(
        step,
        '`{status: "resolving"',
        "fetch origin <branch> <baseBranch>",
        "merge --ff-only origin/<branch>",
        "rev-parse origin/<baseBranch>",
        "switch --detach <branch>",
        "merge --no-ff --no-commit origin/<baseBranch>",
    )


def test_a_merge_without_a_conflict_pushes_and_counts_nothing():
    step = _step(_conflicts(), 3)
    bullet = next(line for line in step.splitlines() if "nothing to resolve" in line)
    _contains(bullet, "`handledBaseHead`", "`current: null`", "push nothing", "count nothing", "section 9c")


def test_resolve_keeps_both_sides_and_makes_one_merge_commit():
    step = _step(_conflicts(), 4)
    _in_order(step, "section 9e step 3", "diff --check", "add -- <paths>", "--diff-filter=U", "merge commit")
    _contains(
        step,
        "`:2:` is the ticket branch",
        "`:3:` the base",
        "intent of both sides",
        "lockfiles",
        "chore(<KEY>): merge origin/<baseBranch> into the ticket branch",
        "`Resolved conflicts:`",
        "`<path>: <how>`",
        "trailer",
        "contradict each other",
        "`escalationExtra`",
        "step 7",
    )


def test_verification_runs_before_the_plain_push():
    step = _step(_conflicts(), 5)
    _in_order(step, "`## Verification`", "`current.commit`", "push origin HEAD:refs/heads/<branch>", "merge --ff-only <commit>")
    _contains(step, "a plain push", "at most 3 times", "not H6", "never retry a denied call")


def test_no_command_of_the_section_forces_or_resets():
    commands = re.findall(r"`(git [^`]*)`", _conflicts())
    assert commands
    for command in commands:
        assert not re.search(r"--force|\s-f\b|\breset\b|\brebase\b|-X |--ours|--theirs|--hard", command), command


def test_every_push_goes_to_the_ticket_branch():
    pushes = re.findall(r"`(git [^`]*\bpush\b[^`]*)`", _conflicts())
    assert pushes == ["git -C <wt> push origin HEAD:refs/heads/<branch>"]


def test_record_counts_the_round_and_posts_one_marked_comment():
    step = _step(_conflicts(), 6)
    _in_order(step, "`prConflicts.rounds`", "`handledBaseHead`", "`current: null`", "gh pr comment <prUrl> --body-file <file>", "section 9c")
    _contains(step, "`<!-- gated-dev -->`", "the base branch", "resolved path", "`state.warnings`", "never a stop", "`2 of 5`", "already names the commit")


def test_ask_pushes_nothing_notifies_and_offers_the_three_options():
    step = _step(_conflicts(), 7)
    _in_order(step, "Nothing is pushed", "merge --abort", "switch <branch>", '`current.status: "asking"`', "hooks/notify.py", *OPTIONS)
    _contains(step, "`AskUserQuestion`", "Neither `--auto-approve` nor `autoApprovePlan` answers it", "never force it", "`decisions.md`")


def test_the_same_base_head_does_not_wake_the_session_again():
    step = _step(_conflicts(), 7)
    assert "the same base head does not wake the session again" in step
    for option in ("**Take over manually:**", "**Leave the PR as it is:**"):
        bullet = next(line for line in step.splitlines() if option in line)
        assert "`handledBaseHead` = `current.baseHead`" in bullet, option
    retry = next(line for line in step.splitlines() if "**Retry:**" in line)
    _contains(retry, "step 1", "`rounds` is not reset")


# The callers


def test_both_exceptions_to_never_writing_product_code_are_named():
    opening = _text().split("| Stage | Agent")[0]
    rule = next(line for line in _text().splitlines() if "Do not edit product files yourself" in line)
    for text in (opening, rule):
        _contains(text, "9e", "9f")


def test_state_rule_keeps_pr_conflicts():
    rule = next(line for line in _text().splitlines() if line.startswith("- Keep `state.json` current"))
    assert "`prConflicts`" in rule


def test_a_detached_worktree_of_a_resolution_is_found_as_the_run():
    step = _step(_section("1. Arguments"), 3)
    _contains(step, "section 9e", "section 9f")


def test_section_0_lists_both_keys_with_defaults_and_valid_values():
    step = _step(_section("0. Configuration and host"), 2)
    _contains(
        step,
        "`resolvePrConflicts` `true` (must be a boolean)",
        "`maxConflictRounds` `5` (must be a positive integer",
        "`0` does not turn resolution off",
        "`resolvePrConflicts: false` does",
    )
    rule = step.split("`0` does not turn resolution off")[0].rsplit("`maxConflictRounds`", 1)[1]
    assert "report it and stop" in rule
    assert "A key set to `null` counts as not set" in step


def test_status_shows_the_rounds_and_an_open_conflict():
    _contains(_section("2. Status"), "`prConflicts.rounds`", "`maxConflictRounds`", "`prConflicts.current`")


def test_h2_delivery_line_and_approval_name_the_conflict_resolution():
    section = _section("6. Plan stage and the plan gate (H2)")
    assert "`Delivery: PR into <baseBranch>, its merge conflicts resolved without asking (up to <maxConflictRounds> rounds)`" in section
    delivery = next(line for line in section.splitlines() if line.startswith("- the delivery, one line"))
    assert "`resolvePrConflicts`" in delivery
    approval = section.split("Approving the plan, by the developer or by auto-approval")[1]
    _contains(approval, "section 9f", "merge commit", "ticket branch", "PR comment")


def test_resume_redoes_its_own_resolution_and_keeps_the_developers_merge():
    step = _step(_section("9. Resume"), 2)
    _in_order(step, "`prConflicts.current.status` is `resolving`", "section 9f step 2", "without a question", "`MERGE_HEAD` on `<branch>`")
    developer = step.split("`MERGE_HEAD` on `<branch>`")[1]
    _contains(developer, "prints nothing", "developer's own merge", "**Take over manually**", "Never abort or stash it without asking", "leaves it as it is")


def test_watch_passes_the_config_value_and_handles_the_outcome():
    section = _section("9c. Watch the PR")
    assert "`prConflicts.current`" in _step(section, 1)
    _contains(_step(section, 2), "`resolvePrConflicts`", "main checkout's config", "`--no-conflicts`", "`false`")
    assert "merge conflicts" in _step(section, 3)
    bullet = next(line for line in _step(section, 4).splitlines() if line.startswith("   - `conflict`"))
    _contains(bullet, "section 9f", "`baseHead`", "comes back here")


def test_final_report_lists_the_resolved_rounds():
    assert "`prConflicts.rounds`" in _step(_section("9d. Merge cleanup"), 2)


def test_auto_merge_keeps_its_own_key():
    section = _section("9e. Auto-merge into the base branch")
    assert "`autoResolveConflicts`" in section
    assert "resolvePrConflicts" not in section
