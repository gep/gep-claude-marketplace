"""Contract: `launch.py --maint KIND` opens a maintenance session in its own worktree.

Real git repositories with a bare origin; `orca` and `osascript` are recording fakes on a PATH that holds nothing else but
git (`gh` is faked only where a test records a PR).
"""

import json
import re
from pathlib import Path

import pytest

from gated_dev.maint.maint_state import MaintState
from gd_testkit.flow_clock import FlowClock
from gd_testkit.git_repo import GitRepo
from gd_testkit.launch_project import LaunchProject

ORCA = {"TERM_PROGRAM": "Orca"}
ITERM = {"TERM_PROGRAM": "iTerm.app", "ITERM_SESSION_ID": "w0t1p0:ABC-123"}
DATE = r"\d{4}-\d{2}-\d{2}"


@pytest.fixture
def project(tmp_path):
    """A repository whose origin/HEAD is main, with fake `orca` (repo registered unless told) and `osascript`."""

    def make(*, registered: bool = True, **kw) -> LaunchProject:
        p = LaunchProject(tmp_path, **kw)
        p.orca(registered=registered)
        p.osascript()
        return p

    return make


def field(stdout: str, name: str) -> str:
    match = re.search(rf"^  {name}:\s+(.*)$", stdout, re.MULTILINE)
    assert match, f"no {name} in {stdout!r}"
    return match[1]


def state_dir(p: LaunchProject) -> Path:
    return p.root / ".git" / "gated-dev" / "maint"


def state(p: LaunchProject) -> dict:
    return json.loads((state_dir(p) / "state.json").read_text())


def origin_head(p: LaunchProject) -> str:
    return GitRepo.git(p.root, "rev-parse", "origin/main").strip()


def exclude_lines(p: LaunchProject) -> list[str]:
    exclude = p.root / ".git" / "info" / "exclude"
    return exclude.read_text().splitlines() if exclude.exists() else []


def publish_log(p: LaunchProject, log: dict) -> None:
    target = p.root / "docs" / "workflow" / "maint" / "log.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(log))
    GitRepo.git(p.root, "add", str(target))
    GitRepo.git(p.root, "commit", "-q", "-m", "maint log")
    GitRepo.git(p.root, "push", "-q", "origin", "main")


# --- dry run ------------------------------------------------------------------------


def test_dry_run_outside_orca_and_iterm_prints_the_plan_and_changes_nothing(project):
    p = project()
    r = p.launch("--maint", "retro", "--dry-run")
    assert r.status == 0, r.stderr
    assert r.stdout.startswith("maint-retro: git-worktree\n")
    worktree = str(p.root / ".claude" / "worktrees" / "maint-retro-1")
    assert field(r.stdout, "worktree") == worktree
    assert field(r.stdout, "branch") == "maint/retro-1"
    assert field(r.stdout, "model") == "opus"
    assert field(r.stdout, "base") == f"main at {origin_head(p)[:7]}"
    assert field(r.stdout, "host") == "none (dry run only)"
    command = field(r.stdout, "command")
    assert command == (
        f"cd '{worktree}' && TICKET_FLOW_KEY=maint-retro claude --model opus --name \"maint-retro · retro 1\" "
        f'--remote-control "maint-retro · retro 1" "/ticket-retro"'
    )
    assert p.worktrees() == 1
    assert not state_dir(p).exists()
    assert not p.fetched
    assert p.fb.calls() == []
    assert "/.claude/worktrees/" not in exclude_lines(p)
    assert not (p.root / ".claude" / "gated-dev-simple-workflow" / "config.json").exists()


def test_dry_run_of_claude_md_names_the_branch_by_date_and_uses_the_configured_model(project):
    p = project()
    r = p.launch("--maint", "claude-md", "--dry-run")
    assert r.status == 0, r.stderr
    assert re.fullmatch(rf"maint/claude-md-{DATE}", field(r.stdout, "branch"))
    assert field(r.stdout, "model") == "sonnet"
    assert 'TICKET_FLOW_KEY=maint-claude-md claude --model sonnet --name "maint-claude-md · claude-md ' in field(r.stdout, "command")
    assert field(r.stdout, "command").endswith('"/claude-md-review"')

    configured = LaunchProject(p.tmp / "other", config={"models": {"claudeMd": "opus"}})
    r = configured.launch("--maint", "claude-md", "--dry-run")
    assert r.status == 0, r.stderr
    assert field(r.stdout, "model") == "opus"
    assert "claude --model opus " in field(r.stdout, "command")


def test_a_disabled_claude_md_review_still_launches_on_request(project):
    """`claudeMd.enabled: false` only stops the due check; `/claude-md-review --force` launches through `--maint` as always."""
    p = project()
    configured = LaunchProject(p.tmp / "off", config={"claudeMd": {"enabled": False}})
    r = configured.launch("--maint", "claude-md", "--dry-run")
    assert r.status == 0, r.stderr
    assert re.fullmatch(rf"maint/claude-md-{DATE}", field(r.stdout, "branch"))
    assert field(r.stdout, "command").endswith('"/claude-md-review"')


def test_dry_run_of_bootstrap_names_the_branch_by_date_and_writes_nothing(project):
    p = project()
    r = p.launch("--maint", "bootstrap", "--dry-run")
    assert r.status == 0, r.stderr
    assert r.stdout.startswith("maint-bootstrap: git-worktree\n")
    branch = field(r.stdout, "branch")
    assert re.fullmatch(rf"maint/bootstrap-{DATE}", branch)
    worktree = str(p.root / ".claude" / "worktrees" / branch.replace("maint/", "maint-"))
    assert field(r.stdout, "worktree") == worktree
    assert field(r.stdout, "model") == "opus"
    command = field(r.stdout, "command")
    assert command.startswith(f"cd '{worktree}' && TICKET_FLOW_KEY=maint-bootstrap claude --model opus --name \"maint-bootstrap · bootstrap ")
    assert command.endswith('"/ticket-init"')
    assert p.worktrees() == 1
    assert not state_dir(p).exists()
    assert not p.fetched
    assert p.fb.calls() == []
    assert "/.claude/worktrees/" not in exclude_lines(p)
    assert not (p.root / ".claude" / "gated-dev-simple-workflow" / "config.json").exists()

    configured = LaunchProject(p.tmp / "other", config={"models": {"bootstrap": "sonnet"}})
    r = configured.launch("--maint", "bootstrap", "--dry-run")
    assert r.status == 0, r.stderr
    assert field(r.stdout, "model") == "sonnet"
    assert "claude --model sonnet " in field(r.stdout, "command")


def test_a_bootstrap_launch_is_refused_while_one_is_running(project):
    p = project()
    assert p.launch("--maint", "bootstrap", host=ITERM).status == 0
    before = state(p)
    assert re.fullmatch(rf"maint/bootstrap-{DATE}", before["kinds"]["bootstrap"]["launch"]["branch"])
    again = p.launch("--maint", "bootstrap", host=ITERM)
    assert again.status == 1
    assert "a bootstrap session is running" in again.stderr
    assert len(p.fb.calls("osascript")) == 1
    assert p.worktrees() == 2
    assert state(p) == before


def test_a_bootstrap_launch_is_refused_while_its_pr_is_open(project):
    p = project()
    url = "https://example.com/acme/my-app/pull/7"
    maint = MaintState(directory=state_dir(p), now=FlowClock().now, is_alive=lambda pid: False)
    with maint.transaction():
        maint.set_pr("bootstrap", url)
        maint.save()
    p.fb.add("gh", stdout=json.dumps({"state": "OPEN"}))
    r = p.launch("--maint", "bootstrap", host=ITERM)
    assert r.status == 1
    assert f"the PR of the last bootstrap session is open ({url})" in r.stderr
    assert p.fb.calls("osascript") == []
    assert p.worktrees() == 1
    p.fb.add("gh", stdout=json.dumps({"state": "CLOSED"}))  # closed without a merge: a new run is allowed
    assert p.launch("--maint", "bootstrap", host=ITERM).status == 0


def test_retro_takes_the_next_number_of_the_log_on_the_base_branch(project):
    p = project()
    entry = {"at": "2026-11-20T09:00:00Z", "baseCommit": origin_head(p), "report": "retro/retro-3.md", "tickets": ["PROJ-1"]}
    publish_log(p, {"version": 1, "retro": [{"n": 3, **entry}], "claudeMd": []})
    r = p.launch("--maint", "retro", "--dry-run")
    assert r.status == 0, r.stderr
    assert field(r.stdout, "branch") == "maint/retro-4"


def test_dry_run_on_orca_plans_the_orca_worktree(project):
    p = project()
    r = p.launch("--maint", "retro", "--dry-run", host=ORCA)
    assert r.status == 0, r.stderr
    assert r.stdout.startswith("maint-retro: orca-worktree\n")
    assert field(r.stdout, "worktree") == "<new Orca worktree maint-retro-1>"
    assert field(r.stdout, "command").startswith("cd <new Orca worktree maint-retro-1> && TICKET_FLOW_KEY=maint-retro claude --model opus ")
    assert "--name maint-retro-1 --branch maint/retro-1 --base-branch origin/main" in field(r.stdout, "creates")
    assert [c[:2] for c in p.orca_calls()] == [["repo", "show"]]
    assert not state_dir(p).exists()
    assert not p.fetched


def test_a_real_launch_outside_orca_and_iterm_fails_with_the_ticket_message(project):
    p = project()
    r = p.launch("--maint", "retro")
    assert r.status == 1
    assert "open sessions from Orca or iTerm2" in r.stderr
    assert p.fb.calls() == []
    assert not state_dir(p).exists()
    assert p.worktrees() == 1


# --- real launches ------------------------------------------------------------------


def test_orca_launch_creates_the_orca_worktree_opens_the_tab_and_records_the_launch(project):
    p = project()
    r = p.launch("--maint", "retro", host=ORCA)
    assert r.status == 0, r.stderr
    assert r.stdout.startswith("maint-retro: orca-worktree (opened)\n")
    assert p.fetched
    [create] = [c for c in p.orca_calls() if c[:2] == ["worktree", "create"]]
    assert create[create.index("--branch") + 1] == "maint/retro-1"
    assert create[create.index("--base-branch") + 1] == "origin/main"
    assert create[create.index("--name") + 1] == "maint-retro-1"
    [terminal] = [c for c in p.orca_calls() if c[:2] == ["terminal", "create"]]
    assert terminal[terminal.index("--worktree") + 1] == "id:w9"
    command = terminal[terminal.index("--command") + 1]
    assert command.startswith(f"cd '{p.wt_path}' && TICKET_FLOW_KEY=maint-retro claude --model opus --name \"maint-retro · retro 1\" ")
    assert command.endswith('"/ticket-retro"')
    launch = state(p)["kinds"]["retro"]["launch"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", launch.pop("launchedAt"))
    assert launch == {"branch": "maint/retro-1", "worktree": str(p.wt_path), "baseCommit": origin_head(p)}
    assert p.worktrees() == 1  # the fake Orca made no git worktree
    assert "/.claude/worktrees/" not in exclude_lines(p)


@pytest.mark.parametrize(("host", "registered"), [(ITERM, True), (ORCA, False)])
def test_iterm_or_an_unregistered_orca_repo_gets_a_git_worktree(project, host, registered):
    p = project(registered=registered)
    (p.root / ".claude").mkdir()
    (p.root / ".claude" / "settings.local.json").write_text('{"permissions": {}}')
    r = p.launch("--maint", "retro", host=host)
    assert r.status == 0, r.stderr
    assert r.stdout.startswith("maint-retro: git-worktree (opened)\n")
    worktree = p.root / ".claude" / "worktrees" / "maint-retro-1"
    assert GitRepo.git(worktree, "symbolic-ref", "--short", "HEAD").strip() == "maint/retro-1"
    assert GitRepo.git(worktree, "rev-parse", "HEAD").strip() == origin_head(p)
    assert "/.claude/worktrees/" in exclude_lines(p)
    assert (worktree / ".claude" / "settings.local.json").read_text() == '{"permissions": {}}'
    assert "worktrees" not in GitRepo.git(p.root, "status", "--porcelain")
    if host is ITERM:
        [call] = p.fb.calls("osascript")
        assert f"cd '{worktree}' && TICKET_FLOW_KEY=maint-retro claude --model opus " in "\n".join(call["argv"])
    else:
        assert "is not an Orca repo" in field(r.stdout, "note")
        [terminal] = [c for c in p.orca_calls() if c[:2] == ["terminal", "create"]]
        assert terminal[terminal.index("--command") + 1].startswith(f"cd '{worktree}' && TICKET_FLOW_KEY=maint-retro ")
    launch = state(p)["kinds"]["retro"]["launch"]
    assert (launch["branch"], launch["worktree"], launch["baseCommit"]) == ("maint/retro-1", str(worktree), origin_head(p))


def test_the_new_branch_does_not_track_the_base_branch(project):
    p = project()
    assert p.launch("--maint", "retro", host=ITERM).status == 0
    upstream = GitRepo.git(p.root, "for-each-ref", "--format=%(upstream)", "refs/heads/maint/retro-1").strip()
    assert upstream == ""


def test_a_second_launch_while_one_is_running_is_refused_and_opens_nothing(project):
    p = project()
    assert p.launch("--maint", "retro", host=ITERM).status == 0
    before = state(p)
    again = p.launch("--maint", "retro", host=ITERM)
    assert again.status == 1
    assert "a retro session is running" in again.stderr
    assert "maint/retro-1" in again.stderr
    assert len(p.fb.calls("osascript")) == 1
    assert p.worktrees() == 2
    assert state(p) == before
    dry = p.launch("--maint", "retro", "--dry-run", host=ITERM)
    assert dry.status == 1
    assert "a retro session is running" in dry.stderr

    other = p.launch("--maint", "claude-md", host=ITERM)
    assert other.status == 0, other.stderr
    assert len(p.fb.calls("osascript")) == 2
    assert set(state(p)["kinds"]) == {"retro", "claude-md"}


@pytest.mark.parametrize("where", ["local", "origin"])
def test_an_existing_branch_gives_the_next_free_suffix(project, where):
    p = project()
    if where == "local":
        GitRepo.git(p.root, "branch", "maint/retro-1")
    else:
        GitRepo.git(p.root, "push", "-q", "origin", "HEAD:refs/heads/maint/retro-1")
    r = p.launch("--maint", "retro", "--dry-run", host=ITERM)
    assert r.status == 0, r.stderr
    assert field(r.stdout, "branch") == "maint/retro-1-2"
    assert field(r.stdout, "worktree").endswith("/maint-retro-1-2")
    GitRepo.git(p.root, "branch", "maint/retro-1-2")
    assert field(p.launch("--maint", "retro", "--dry-run", host=ITERM).stdout, "branch") == "maint/retro-1-3"


def test_a_leftover_worktree_directory_also_moves_to_the_next_suffix(project):
    p = project()
    (p.root / ".claude" / "worktrees" / "maint-retro-1").mkdir(parents=True)
    r = p.launch("--maint", "retro", host=ITERM)
    assert r.status == 0, r.stderr
    assert field(r.stdout, "branch") == "maint/retro-1-2"
    assert state(p)["kinds"]["retro"]["launch"]["branch"] == "maint/retro-1-2"


def test_remote_control_from_the_config_and_the_flags(tmp_path):
    on = LaunchProject(tmp_path / "on")
    assert '--remote-control "maint-retro · retro 1"' in field(on.launch("--maint", "retro", "--dry-run").stdout, "command")
    assert "--remote-control" not in field(on.launch("--maint", "retro", "--dry-run", "--no-remote-control").stdout, "command")
    off = LaunchProject(tmp_path / "off", config={"remoteControl": False})
    assert "--remote-control" not in field(off.launch("--maint", "retro", "--dry-run").stdout, "command")
    assert "--remote-control" in field(off.launch("--maint", "retro", "--dry-run", "--remote-control").stdout, "command")


# --- usage --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--maint"], "--maint needs a kind"),
        (["--maint", "--dry-run"], "--maint needs a kind"),
        (["--maint", "lint"], "unknown kind 'lint'"),
        (["--maint", "retro", "K-1"], "--maint takes only"),
        (["--maint", "retro", "--all"], "--maint takes only"),
        (["--maint", "retro", "--mode", "heavy"], "--maint takes only"),
        (["--maint", "retro", "--resume"], "--maint takes only"),
        (["--maint", "retro", "--auto-approve"], "--maint takes only"),
        (["--maint", "retro", "--auto-merge"], "--maint takes only"),
        (["--maint", "retro", "--ensure-config"], "--maint takes only"),
    ],
)
def test_usage_errors_exit_2(project, argv, message):
    p = project()
    r = p.launch(*argv, "--dry-run")
    assert r.status == 2
    assert message in r.stderr
    assert "--maint KIND" in r.stderr  # the usage text follows
    assert p.fb.calls() == []
