"""The release workflow and the PR version guard job, checked as text (no YAML dependency)."""

import re

import pytest

from rl_testkit import REPO

WORKFLOWS = REPO / ".github" / "workflows"
RUN_KEY = re.compile(r"^(?P<indent>\s*)(?:- )?run:\s*(?P<rest>.*)$")


@pytest.fixture(scope="module")
def release_text():
    return (WORKFLOWS / "release.yml").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def test_text():
    return (WORKFLOWS / "test.yml").read_text(encoding="utf-8")


def job_block(text, name):
    """The lines of one top-level job, from `  name:` to the next job."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line == f"  {name}:")
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if re.match(r"^  [A-Za-z0-9_-]+:\s*$", lines[i]):
            end = i
            break
    return "\n".join(lines[start:end])


def run_blocks(text):
    """Every `run:` value, inline or block scalar, as one string each."""
    lines = text.splitlines()
    blocks = []
    for i, line in enumerate(lines):
        match = RUN_KEY.match(line)
        if not match:
            continue
        rest = match.group("rest")
        if rest and rest[0] not in "|>":
            blocks.append(rest)
            continue
        indent = len(match.group("indent"))
        body = []
        for follow in lines[i + 1 :]:
            if follow.strip() and len(follow) - len(follow.lstrip()) <= indent:
                break
            body.append(follow)
        blocks.append("\n".join(body))
    return blocks


def test_release_runs_on_a_push_to_main_and_by_hand(release_text):
    assert re.search(r"^on:\n  push:\n    branches: \[main\]\n(?:  #.*\n)?  workflow_dispatch:", release_text, re.MULTILINE)


def test_release_serialises_its_runs_without_cancelling(release_text):
    assert re.search(r"^concurrency:\n  group: release-main\n  cancel-in-progress: false", release_text, re.MULTILINE)


def test_release_may_write_contents_and_read_pull_requests(release_text):
    assert re.search(r"^permissions:\n  contents: write\n  pull-requests: read", release_text, re.MULTILINE)


def test_release_skips_its_own_commit(release_text):
    assert "startsWith(github.event.head_commit.message, 'chore(release):')" in release_text
    assert "github.event_name == 'workflow_dispatch'" in release_text


def test_release_checks_out_main_with_the_whole_history(release_text):
    assert "fetch-depth: 0" in release_text
    assert "ref: main" in release_text


def test_release_calls_the_cli_with_push_attempts_and_checks(release_text):
    command = next(b for b in run_blocks(release_text) if "release/release.py run" in b)
    for part in ('--repo "$GITHUB_REPOSITORY"', "--branch main", "--push", "--attempts 3"):
        assert part in command
    assert '--check "jq -e . .claude-plugin/marketplace.json"' in command
    assert "release/tests/test_manifests_agree.py" in command


def test_release_gives_gh_the_built_in_token_and_a_bot_identity(release_text):
    assert "GH_TOKEN: ${{ github.token }}" in release_text
    assert 'git config user.name "github-actions[bot]"' in release_text
    assert "41898282+github-actions[bot]@users.noreply.github.com" in release_text


def test_release_documents_the_token_decision(release_text):
    comments = "\n".join(line for line in release_text.splitlines() if line.lstrip().startswith("#"))
    assert "GITHUB_TOKEN" in comments
    assert "[skip ci]" in comments
    assert "README" in comments


def test_release_uses_no_secret(release_text):
    assert "secrets." not in release_text


def test_the_pull_request_job_guards_versions(test_text):
    job = job_block(test_text, "version-guard")
    assert "if: github.event_name == 'pull_request'" in job
    assert "fetch-depth: 0" in job
    assert "ref: ${{ github.event.pull_request.head.sha }}" in job
    command = next(b for b in run_blocks(job) if "release/release.py guard" in b)
    assert '--base "$BASE_SHA" --head "$HEAD_SHA" --actor "$ACTOR"' in command
    for name in ("BASE_SHA: ${{ github.event.pull_request.base.sha }}", "ACTOR: ${{ github.actor }}"):
        assert name in job


def test_the_guard_job_leaves_the_other_jobs_alone(test_text):
    assert "  test:\n" in test_text
    assert "  python:\n" in test_text
    assert "  jev-live:\n" in test_text


@pytest.mark.parametrize("name", ["release.yml", "test.yml"])
def test_no_run_block_holds_an_expression(name):
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    blocks = run_blocks(text)
    assert blocks
    for block in blocks:
        assert "${{" not in block, block


def test_a_changes_job_maps_the_pull_request_diff_to_plugins(test_text):
    job = job_block(test_text, "changes")
    command = next(b for b in run_blocks(job) if "git diff --name-only" in b)
    assert '"$BASE_SHA...$HEAD_SHA"' in command
    assert '[ "$EVENT" = pull_request ]' in command
    assert "plugins/destructive-guard/*) dg=true ;;" in command
    assert "plugins/gated-dev-simple-workflow/*|docs/*) gd=true ;;" in command
    assert "*) dg=true; gd=true ;;" in command
    assert command.index("dg=true; gd=true") < command.index('if [ "$EVENT"')
    assert "fetch-depth: 0" in job


def test_the_python_job_tests_only_the_touched_plugins(test_text):
    job = job_block(test_text, "python")
    assert "needs: changes" in job
    command = next(b for b in run_blocks(job) if "uv run pytest" in b)
    assert "paths=(release)" in command
    assert '[ "$DG" = true ] && paths+=(plugins/destructive-guard)' in command
    assert '[ "$GD" = true ] && paths+=(plugins/gated-dev-simple-workflow)' in command
    assert 'uv run pytest "${paths[@]}"' in command
    assert "uv run ruff check ." in run_blocks(job)


@pytest.mark.parametrize("name", ["lean", "jev-live"])
def test_destructive_guard_only_jobs_skip_when_it_is_untouched(test_text, name):
    job = job_block(test_text, name)
    assert "needs: changes" in job
    assert "needs.changes.outputs.destructive-guard == 'true'" in job
