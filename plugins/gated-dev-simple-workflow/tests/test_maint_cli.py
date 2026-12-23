"""The `maint.py` command line: in process against a MaintRepo, plus one run of the entry stub."""

import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gated_dev.maint.maint_state import MaintState
from gd_testkit.entrypoints import Entrypoints
from gd_testkit.flow_clock import FlowClock
from gd_testkit.maint_repo import MaintRepo

LOG = "docs/workflow/maint/log.json"
PR = "https://example.com/acme/my-app/pull/7"
CLAUDE_MD = "# Project\n\n## Rules (binding)\n\n- Rule one.\n\n## Commands\n\nRun the tests.\n"
CLAUDE_MD_REPORT = "docs/workflow/claude-md/2026-11-22.md"
CLAUDE_MD_REPORT_TEXT = (
    "# CLAUDE.md review 2026-11-22\n\n## Window\n\nLast week.\n\n## Findings\n\n- stale: the test command (PROJ-1).\n\n"
    "## Changes\n\n- CLAUDE.md: the test command.\n\n## Proposed, not applied\n\n_None._\n\n## Notes for the retrospective\n\n_None._\n"
)


def day(number: int, hour: int = 9) -> datetime:
    return datetime(2026, 11, number, hour, 0, 0, tzinfo=UTC)


class Harness:
    """A MaintRepo with a clock and a fake `gh`, and a runner for `MaintCli.main`."""

    def __init__(self, tmp_path):
        self.repo = MaintRepo(tmp_path)
        self.clock = FlowClock()
        self.pr_states: dict[str, str] = {}
        self.gh_calls: list[list[str]] = []
        self.commits: list[str] = []
        self.err: list[str] = []

    def gh(self, cmd, args, *, cwd=None):
        self.gh_calls.append([cmd, *args])
        if args[2] not in self.pr_states:
            raise RuntimeError("gh failed")
        return json.dumps({"state": self.pr_states[args[2]]})

    def tickets(self, count: int, start: int = 1) -> None:
        for number in range(start, start + count):
            self.commits.append(self.repo.add_ticket(f"PROJ-{number}", at=day(1) + timedelta(hours=number)))

    def config(self, data: dict) -> None:
        """Writes the local config file of the main checkout."""
        path = self.repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def run(self, *argv):
        """Runs the CLI; returns the exit code, the JSON documents printed and the stdout lines."""
        out: list[str] = []
        self.err.clear()
        code = MaintCli.main(
            list(argv),
            env={},
            run=self.repo.run,
            gh_run=self.gh,
            now=self.clock.now,
            is_alive=lambda pid: False,
            out=out.append,
            err=self.err.append,
        )
        return code, [json.loads(line) for line in out if line.startswith("{")], out

    def worktree(self, branch: str) -> Path:
        """A worktree on a new `branch` from `origin/main`."""
        path = self.repo.tmp.resolve() / branch.replace("/", "-")
        self.repo.git("worktree", "add", "-q", "-b", branch, str(path), "origin/main")
        return path

    def state(self) -> MaintState:
        state = MaintState(directory=self.repo.root / ".git" / "gated-dev" / "maint", now=self.clock.now, is_alive=lambda pid: False)
        state.load()
        return state

    def launch(self, kind: str, base_commit: str, branch: str) -> None:
        state = MaintState(directory=self.repo.root / ".git" / "gated-dev" / "maint", now=self.clock.now, is_alive=lambda pid: False)
        with state.transaction():
            state.record_launch(kind, branch=branch, worktree="/wt", base_commit=base_commit)
            state.save()

    def publish(self, worktree: Path, message: str) -> None:
        """Commits what the worktree changed and pushes it to `origin/main`."""
        self.repo.git("-C", str(worktree), "add", "-A")
        self.repo.git("-C", str(worktree), "commit", "-q", "-m", message)
        self.repo.git("-C", str(worktree), "push", "-q", "origin", "HEAD:main")


@pytest.fixture
def h(tmp_path) -> Harness:
    return Harness(tmp_path)


# --- due and corpus -----------------------------------------------------------


def test_due_prints_one_line_per_kind_or_one_for_a_kind(h):
    h.tickets(10)
    code, docs, _ = h.run("due", "--cwd", str(h.repo.root))
    assert code == 0
    assert [d["kind"] for d in docs] == ["retro", "claude-md", "bootstrap"]
    assert (docs[0]["due"], docs[0]["tickets"], docs[0]["every"], docs[0]["since"]) == (True, 10, 10, None)
    assert docs[1]["due"] is True
    code, docs, out = h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))
    assert (code, len(out), docs[0]["kind"]) == (0, 1, "retro")


def test_due_gives_the_same_answer_from_a_worktree_on_another_branch(h):
    h.tickets(10)
    wt = h.worktree("other-branch")
    assert h.run("due", "--kind", "retro", "--cwd", str(wt))[1] == h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))[1]


def test_corpus_of_retro_prints_one_document(h):
    h.tickets(3)
    code, docs, out = h.run("corpus", "--kind", "retro", "--cwd", str(h.repo.root))
    assert (code, len(out)) == (0, 1)
    doc = docs[0]
    assert (doc["kind"], doc["baseRef"], doc["from"], doc["to"]) == ("retro", "origin/main", None, h.repo.head())
    assert [t["key"] for t in doc["tickets"]] == ["PROJ-1", "PROJ-2", "PROJ-3"]
    assert doc["tickets"][0]["commit"] == h.commits[0]
    assert "since" not in doc


def test_corpus_of_retro_takes_from_and_to(h):
    h.tickets(4)
    code, docs, _ = h.run("corpus", "--kind", "retro", "--from", h.commits[0], "--to", h.commits[2], "--cwd", str(h.repo.root))
    assert code == 0
    assert (docs[0]["from"], docs[0]["to"]) == (h.commits[0], h.commits[2])
    assert [t["key"] for t in docs[0]["tickets"]] == ["PROJ-2", "PROJ-3"]


def test_corpus_of_claude_md_has_since_and_lists_the_last_days(h):
    h.repo.add_ticket("PROJ-1", at=day(1))
    h.repo.add_ticket("PROJ-2", at=day(20))
    code, docs, _ = h.run("corpus", "--kind", "claude-md", "--cwd", str(h.repo.root))  # now is 2026-11-22: 7 days back
    assert code == 0
    assert docs[0]["since"] == "2026-11-15T09:00:00Z"
    assert "from" not in docs[0]
    assert [t["key"] for t in docs[0]["tickets"]] == ["PROJ-2"]


# --- record -------------------------------------------------------------------


def test_record_writes_the_log_and_the_state_and_due_reads_it_back(h):
    h.tickets(12)
    h.launch("retro", h.commits[3], "maint/retro-1")
    wt = h.worktree("maint/retro-1")
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "PROJ-1,PROJ-2", "--report", "retro/retro-1.md", "--cwd", str(wt))
    assert code == 0, docs
    log = json.loads((wt / LOG).read_text())
    assert log == {
        "version": 1,
        "retro": [
            {
                "n": 1,
                "at": "2026-11-22T09:00:00Z",
                "baseCommit": h.commits[3],
                "tickets": ["PROJ-1", "PROJ-2"],
                "report": "retro/retro-1.md",
            }
        ],
    }
    assert docs[0]["entry"] == log["retro"][0]
    kind = h.state().kind("retro")
    assert kind["finished"]["outcome"] == "delivered"
    assert kind["covered"]["baseCommit"] == h.commits[3]
    assert h.state().running("retro") is None
    h.publish(wt, "docs: retro 1")
    report = h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))[1][0]
    assert (report["since"], report["tickets"], report["due"]) == (h.commits[3], 8, False)


def test_record_numbers_the_next_entry_and_falls_back_to_the_base_head(h):
    h.tickets(2)
    wt = h.worktree("maint/retro-1")
    assert h.run("record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "retro/retro-1.md", "--cwd", str(wt))[0] == 0
    h.clock.t += timedelta(hours=1)
    assert h.run("record", "--kind", "retro", "--tickets", "PROJ-2", "--report", "retro/retro-2.md", "--cwd", str(wt))[0] == 0
    entries = json.loads((wt / LOG).read_text())["retro"]
    assert [e["n"] for e in entries] == [1, 2]
    assert entries[0]["baseCommit"] == h.repo.head()
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "PROJ-2", "--n", "9", "--report", "retro/retro-9.md", "--base-commit", h.commits[0][:7].upper(), "--cwd", str(wt))
    assert (code, docs[0]["entry"]["n"], docs[0]["entry"]["baseCommit"]) == (0, 9, h.commits[0][:7])


def test_record_of_claude_md_writes_a_claude_md_entry(h):
    h.tickets(1)
    wt = h.worktree("maint/claude-md-2026-11-22")
    code, _, _ = h.run("record", "--kind", "claude-md", "--report", "claude-md/2026-11-22.md", "--changed", "CLAUDE.md", "--cwd", str(wt))
    assert code == 0
    assert json.loads((wt / LOG).read_text()) == {
        "version": 1,
        "claudeMd": [{"at": "2026-11-22T09:00:00Z", "baseCommit": h.repo.head(), "changed": ["CLAUDE.md"], "report": "claude-md/2026-11-22.md"}],
    }
    assert h.state().kind("claude-md")["finished"]["outcome"] == "delivered"


def test_record_outside_a_maintenance_branch_exits_1_and_writes_nothing(h):
    h.tickets(1)
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "retro/retro-1.md", "--cwd", str(h.repo.root))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert "maintenance worktree" in docs[0]["message"]
    assert not (h.repo.root / LOG).exists()
    wrong_kind = h.worktree("maint/claude-md-2026-11-22")
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "retro/retro-1.md", "--cwd", str(wrong_kind))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert not (wrong_kind / LOG).exists()


def test_record_refuses_a_ticket_key_that_is_not_valid(h):
    h.tickets(1)
    wt = h.worktree("maint/retro-1")
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "not a key", "--report", "retro/retro-1.md", "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert not (wt / LOG).exists()


def test_record_of_claude_md_with_report_only_writes_no_changed_file(h):
    h.tickets(1)
    wt = h.worktree("maint/claude-md-2026-11-22")
    code, docs, _ = h.run("record", "--kind", "claude-md", "--report", CLAUDE_MD_REPORT, "--report-only", "--cwd", str(wt))
    assert code == 0, docs
    assert json.loads((wt / LOG).read_text()) == {
        "version": 1,
        "claudeMd": [{"at": "2026-11-22T09:00:00Z", "baseCommit": h.repo.head(), "changed": [], "report": CLAUDE_MD_REPORT}],
    }
    assert docs[0]["entry"]["changed"] == []
    assert h.state().kind("claude-md")["finished"]["outcome"] == "delivered"


# --- finish and pr ----------------------------------------------------------------


def test_finish_changes_only_the_state(h):
    h.tickets(1)
    wt = h.worktree("maint/claude-md-2026-11-22")
    assert h.run("record", "--kind", "claude-md", "--report", "claude-md/a.md", "--changed", "CLAUDE.md", "--cwd", str(wt))[0] == 0
    before = (wt / LOG).read_bytes()
    h.clock.t += timedelta(days=8)
    code, docs, _ = h.run("finish", "--kind", "claude-md", "--outcome", "no-change", "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (0, "no-change")
    assert (wt / LOG).read_bytes() == before
    kind = h.state().kind("claude-md")
    assert kind["finished"]["outcome"] == "no-change"
    assert kind["covered"]["finishedAt"] == "2026-11-30T09:00:00Z"
    report = h.run("due", "--kind", "claude-md", "--cwd", str(h.repo.root))[1][0]
    assert (report["due"], report["lastAt"]) == (False, "2026-11-30T09:00:00Z")  # the state's run is later than the log's


def test_a_claude_md_run_without_change_leaves_no_log_and_is_due_again_after_seven_days(h):
    h.tickets(1)
    wt = h.worktree("maint/claude-md-2026-11-22")
    code, docs, _ = h.run("finish", "--kind", "claude-md", "--outcome", "no-change", "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (0, "no-change")
    assert not (wt / LOG).exists()
    assert h.repo.git("ls-tree", "-r", "--name-only", "origin/main", "--", "docs/workflow") == ""
    h.clock.t += timedelta(days=6)
    report = h.run("due", "--kind", "claude-md", "--cwd", str(h.repo.root))[1][0]
    assert (report["due"], report["lastAt"]) == (False, "2026-11-22T09:00:00Z")
    h.clock.t += timedelta(days=1)
    assert h.run("due", "--kind", "claude-md", "--cwd", str(h.repo.root))[1][0]["due"] is True


def test_a_failed_finish_does_not_cover_the_window(h):
    h.tickets(1)
    h.launch("retro", h.commits[0], "maint/retro-1")
    assert h.run("finish", "--kind", "retro", "--outcome", "failed", "--cwd", str(h.repo.root))[0] == 0
    kind = h.state().kind("retro")
    assert (kind["finished"]["outcome"], kind["finished"]["baseCommit"], kind["covered"]) == ("failed", h.commits[0], None)


def test_pr_stores_the_url_and_a_new_launch_forgets_it(h):
    code, docs, _ = h.run("pr", "--kind", "retro", "--url", PR, "--cwd", str(h.repo.root))
    assert (code, docs[0]["prUrl"]) == (0, PR)
    assert h.state().kind("retro")["prUrl"] == PR
    h.launch("retro", "abc1234", "maint/retro-2")
    assert h.state().kind("retro")["prUrl"] is None


def test_an_open_pr_makes_due_false_through_the_fake_gh(h):
    h.tickets(10)
    h.run("pr", "--kind", "retro", "--url", PR, "--cwd", str(h.repo.root))
    h.pr_states[PR] = "OPEN"
    report = h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))[1][0]
    assert (report["due"], report["reason"], report["prOpen"]) == (False, "pr-open", True)
    assert h.gh_calls == [["gh", "pr", "view", PR, "--json", "state"]]
    h.pr_states[PR] = "MERGED"
    assert h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))[1][0]["due"] is True


def test_gh_failing_does_not_block_and_warns_on_stderr(h):
    h.tickets(10)
    h.run("pr", "--kind", "retro", "--url", PR, "--cwd", str(h.repo.root))
    code, docs, _ = h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))
    assert (code, docs[0]["due"]) == (0, True)
    assert any(PR in line for line in h.err)


# --- status -------------------------------------------------------------------------


def test_status_prints_one_line_per_kind_with_log_state_running_and_pr(h):
    h.tickets(2)
    h.launch("retro", h.commits[0], "maint/retro-1")
    wt = h.worktree("maint/claude-md-2026-11-22")
    h.run("record", "--kind", "claude-md", "--report", "claude-md/a.md", "--changed", "CLAUDE.md", "--cwd", str(wt))
    h.publish(wt, "docs: claude-md")
    h.run("pr", "--kind", "claude-md", "--url", PR, "--cwd", str(h.repo.root))
    h.pr_states[PR] = "OPEN"
    code, docs, out = h.run("status", "--cwd", str(h.repo.root))
    assert (code, len(out)) == (0, 3)
    retro, claude_md, bootstrap = docs
    assert (bootstrap["kind"], bootstrap["enabled"], bootstrap["log"], bootstrap["running"], bootstrap["prOpen"]) == ("bootstrap", True, None, False, False)
    assert (retro["kind"], retro["log"], retro["running"], retro["prOpen"]) == ("retro", None, True, False)
    assert retro["state"]["launch"]["branch"] == "maint/retro-1"
    assert (retro["state"]["finished"], retro["state"]["prUrl"]) == (None, None)
    assert (claude_md["kind"], claude_md["running"], claude_md["prOpen"]) == ("claude-md", False, True)
    assert claude_md["log"]["changed"] == ["CLAUDE.md"]
    assert (claude_md["state"]["finished"]["outcome"], claude_md["state"]["prUrl"]) == ("delivered", PR)


# --- check-claude-md -------------------------------------------------------------------


def claude_md_worktree(h: Harness) -> Path:
    """Commits CLAUDE.md to origin/main and returns a new review worktree on it."""
    (h.repo.root / "CLAUDE.md").write_text(CLAUDE_MD)
    h.repo.git("add", "CLAUDE.md")
    h.repo.git("commit", "-q", "-m", "docs: CLAUDE.md")
    h.repo.git("push", "-q", "origin", "main")
    return h.worktree("maint/claude-md-2026-11-22")


def review(wt: Path, *, report: bool = True) -> None:
    """What a review does: one changed line in CLAUDE.md and the report."""
    (wt / "CLAUDE.md").write_text(CLAUDE_MD.replace("Run the tests.", "Run the tests with `make test`."))
    if report:
        (wt / CLAUDE_MD_REPORT).parent.mkdir(parents=True, exist_ok=True)
        (wt / CLAUDE_MD_REPORT).write_text(CLAUDE_MD_REPORT_TEXT)


def test_check_claude_md_accepts_a_clean_review_and_prints_the_pr_body(h):
    wt = claude_md_worktree(h)
    review(wt)
    code, docs, out = h.run("check-claude-md", "--report", CLAUDE_MD_REPORT, "--cwd", str(wt))
    assert (code, len(out)) == (0, 1), docs
    doc = docs[0]
    assert (doc["command"], doc["outcome"], doc["baseRef"], doc["baseCommit"], doc["budget"]) == ("check-claude-md", "ok", "origin/main", h.repo.head(), 40)
    assert (doc["targets"], doc["missingTargets"]) == (["CLAUDE.md"], [])
    assert (doc["changed"], doc["changedTargets"], doc["problems"]) == (["CLAUDE.md", CLAUDE_MD_REPORT], ["CLAUDE.md"], [])
    assert doc["report"] == {"path": CLAUDE_MD_REPORT, "missingSections": []}
    assert doc["prBody"].startswith("## Findings\n\n- stale: the test command (PROJ-1).")


def test_check_claude_md_without_a_report_lists_the_targets(h):
    wt = claude_md_worktree(h)
    code, docs, _ = h.run("check-claude-md", "--cwd", str(wt))
    assert code == 0
    assert (docs[0]["targets"], docs[0]["changed"], docs[0]["report"], docs[0]["prBody"]) == (["CLAUDE.md"], [], None, None)


def test_check_claude_md_rejects_with_exit_1_and_lists_the_problems(h):
    wt = claude_md_worktree(h)
    review(wt)
    (wt / "README.md").write_text("# demo, edited\n")
    (wt / "CLAUDE.md").write_text(CLAUDE_MD.replace("- Rule one.", "- Rule one, reworded."))
    code, docs, _ = h.run("check-claude-md", "--report", CLAUDE_MD_REPORT, "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (1, "rejected")
    assert sorted((p["file"], p["reason"]) for p in docs[0]["problems"]) == [("CLAUDE.md", "binding-section-changed"), ("README.md", "not-a-target")]


def test_check_claude_md_takes_the_budget(h):
    wt = claude_md_worktree(h)
    review(wt, report=False)
    (wt / "CLAUDE.md").write_text((wt / "CLAUDE.md").read_text() + "One more line.\n")
    code, docs, _ = h.run("check-claude-md", "--budget", "0", "--cwd", str(wt))
    assert (code, docs[0]["budget"], [p["reason"] for p in docs[0]["problems"]]) == (1, 0, ["over-budget"])
    assert h.run("check-claude-md", "--budget", "1", "--cwd", str(wt))[0] == 0


def test_check_claude_md_compares_with_the_merge_base_when_the_base_moved(h):
    wt = claude_md_worktree(h)
    start = h.repo.head()
    review(wt, report=False)
    (h.repo.root / "README.md").write_text("# demo, changed on the base\n")
    h.repo.git("commit", "-q", "-am", "docs: readme")
    h.repo.git("push", "-q", "origin", "main")
    assert h.repo.head() != start
    code, docs, _ = h.run("check-claude-md", "--cwd", str(wt))
    assert (code, docs[0]["baseCommit"], docs[0]["changed"]) == (0, start, ["CLAUDE.md"])
    code, docs, _ = h.run("check-claude-md", "--base-commit", h.repo.head(), "--cwd", str(wt))
    assert (code, docs[0]["baseCommit"]) == (1, h.repo.head())
    assert ("README.md", "not-a-target") in [(p["file"], p["reason"]) for p in docs[0]["problems"]]


def test_check_claude_md_resolves_the_targets_of_a_newer_base_commit_from_a_stale_checkout(h):
    wt = claude_md_worktree(h)
    (h.repo.root / "apps" / "web").mkdir(parents=True)
    (h.repo.root / "apps" / "web" / "CLAUDE.md").write_text("# web\n")
    h.repo.git("add", "apps/web/CLAUDE.md")
    h.repo.git("commit", "-q", "-m", "docs: web CLAUDE.md")
    h.repo.git("push", "-q", "origin", "main")
    code, docs, _ = h.run("check-claude-md", "--cwd", str(wt))
    assert (code, docs[0]["targets"]) == (0, ["CLAUDE.md"])
    code, docs, _ = h.run("check-claude-md", "--base-commit", h.repo.head(), "--cwd", str(wt))
    assert (code, docs[0]["outcome"], docs[0]["baseCommit"]) == (1, "rejected", h.repo.head())
    assert docs[0]["targets"] == ["CLAUDE.md", "apps/web/CLAUDE.md"]


def test_check_claude_md_reports_listed_targets_that_do_not_exist(h):
    wt = claude_md_worktree(h)
    config = h.repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"claudeMd": {"files": ["CLAUDE.md", "apps/web/CLAUDE.md"]}}))
    code, docs, _ = h.run("check-claude-md", "--cwd", str(wt))
    assert (code, docs[0]["targets"], docs[0]["missingTargets"]) == (0, ["CLAUDE.md"], ["apps/web/CLAUDE.md"])


def test_check_claude_md_writes_no_config_no_state_and_no_file(h):
    wt = claude_md_worktree(h)
    review(wt)
    before = (h.repo.git("-C", str(wt), "status", "--porcelain"), h.repo.git("status", "--porcelain"))
    assert h.run("check-claude-md", "--report", CLAUDE_MD_REPORT, "--cwd", str(wt))[0] == 0
    assert h.run("check-claude-md", "--cwd", str(h.repo.root))[0] == 0
    assert not (h.repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json").exists()
    assert not (h.repo.root / ".git" / "gated-dev").exists()
    assert (h.repo.git("-C", str(wt), "status", "--porcelain"), h.repo.git("status", "--porcelain")) == before


def test_check_claude_md_without_the_origin_branch_names_the_fetch_command(h):
    wt = claude_md_worktree(h)
    h.repo.git("update-ref", "-d", "refs/remotes/origin/main")
    code, docs, _ = h.run("check-claude-md", "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert "git fetch origin main" in docs[0]["message"]


# --- invalid log ---------------------------------------------------------------------


@pytest.mark.parametrize("text", ["{not json", "[]", '{"version": 2}', '{"version": 1, "retro": 5}'])
@pytest.mark.parametrize("command", [["due"], ["corpus", "--kind", "retro"], ["status"]])
def test_an_invalid_log_on_the_base_branch_makes_the_read_commands_exit_1(h, text, command):
    h.tickets(1)
    wt = h.worktree("fix-log")
    (wt / LOG).parent.mkdir(parents=True)
    (wt / LOG).write_text(text)
    h.publish(wt, "docs: bad log")
    code, docs, _ = h.run(*command, "--cwd", str(h.repo.root))
    assert code == 1
    assert docs[0]["outcome"] == "error"
    assert LOG in docs[0]["message"]


@pytest.mark.parametrize("text", ["{not json", "[]", '{"version": 2}'])
def test_an_invalid_log_in_the_working_tree_stops_record_and_stays_as_it_was(h, text):
    h.tickets(1)
    wt = h.worktree("maint/retro-1")
    (wt / LOG).parent.mkdir(parents=True)
    (wt / LOG).write_text(text)
    code, docs, _ = h.run("record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "retro/retro-1.md", "--cwd", str(wt))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert (wt / LOG).read_text() == text
    assert h.state().kind("retro")["finished"] is None


def test_a_missing_origin_branch_names_the_fetch_command(tmp_path):
    h = Harness(tmp_path)
    h.repo.git("update-ref", "-d", "refs/remotes/origin/main")
    code, docs, _ = h.run("due", "--cwd", str(h.repo.root))
    assert (code, docs[0]["outcome"]) == (1, "error")
    assert "git fetch origin main" in docs[0]["message"]


# --- due --fetch --------------------------------------------------------------------


def push_from_second_clone(h: Harness, key: str) -> None:
    """Pushes a ticket to the bare origin from a second clone, so the local `origin/main` stays behind."""
    clone = h.repo.tmp.resolve() / "second-clone"
    if not clone.exists():
        h.repo.git("clone", "-q", str(h.repo.tmp / "origin.git"), str(clone))
    directory = clone / "docs" / "tickets" / key
    directory.mkdir(parents=True)
    (directory / "ticket.md").write_text(f"# ticket.md of {key}\n")
    (directory / "run.json").write_text(json.dumps({"version": 1, "ticket": key}) + "\n")
    h.repo.git("-C", str(clone), "add", "-A")
    h.repo.git("-C", str(clone), "commit", "-q", "-m", f"docs: add {key}")
    h.repo.git("-C", str(clone), "push", "-q", "origin", "HEAD:main")


def test_due_fetch_sees_the_ticket_that_only_the_remote_has(h):
    h.config({"retro": {"firstAfter": 10}})  # without a log entry the threshold is firstAfter
    h.tickets(9)
    push_from_second_clone(h, "PROJ-10")
    code, docs, _ = h.run("due", "--kind", "retro", "--cwd", str(h.repo.root))
    assert (code, docs[0]["due"], docs[0]["tickets"]) == (0, False, 9)
    code, docs, out = h.run("due", "--kind", "retro", "--fetch", "--cwd", str(h.repo.root))
    assert (code, len(out), docs[0]["due"], docs[0]["tickets"]) == (0, 1, True, 10)
    assert h.err == []


def test_due_without_fetch_does_not_touch_the_remote_tracking_ref(h):
    h.tickets(9)
    push_from_second_clone(h, "PROJ-10")
    before = h.repo.head()
    h.run("due", "--cwd", str(h.repo.root))
    assert h.repo.head() == before


def test_a_failing_fetch_warns_and_checks_the_local_copy(h):
    h.tickets(10)
    h.repo.git("remote", "set-url", "origin", str(h.repo.tmp / "nowhere.git"))
    code, docs, out = h.run("due", "--kind", "retro", "--fetch", "--cwd", str(h.repo.root))
    assert (code, len(out), docs[0]["due"], docs[0]["tickets"]) == (0, 1, True, 10)
    assert len(h.err) == 1
    assert h.err[0].startswith("warning: git fetch origin main failed (")
    assert h.err[0].endswith("); using the local copy of origin/main")


@pytest.mark.parametrize("command", ["corpus", "status", "finish", "pr", "record"])
def test_fetch_applies_only_to_due(h, command):
    extra = {
        "corpus": ["--kind", "retro"],
        "finish": ["--kind", "retro", "--outcome", "failed"],
        "pr": ["--kind", "retro", "--url", PR],
        "record": ["--kind", "retro", "--tickets", "PROJ-1", "--report", "retro/retro-1.md"],
    }.get(command, [])
    code, docs, _ = h.run(command, *extra, "--fetch")
    assert code == 2
    assert docs[0]["outcome"] == "usage"
    assert "--fetch does not apply" in docs[0]["message"]


# --- bootstrap --------------------------------------------------------------------------

BOOTSTRAP_REPORT = "docs/workflow/bootstrap/report.md"


def test_record_of_bootstrap_writes_an_entry_that_due_status_and_corpus_read(h):
    h.tickets(3)
    h.launch("bootstrap", h.commits[1], "maint/bootstrap-2026-11-22")
    wt = h.worktree("maint/bootstrap-2026-11-22")
    code, docs, _ = h.run("record", "--kind", "bootstrap", "--report", BOOTSTRAP_REPORT, "--cwd", str(wt))
    assert code == 0, docs
    entry = {"at": "2026-11-22T09:00:00Z", "baseCommit": h.commits[1], "report": BOOTSTRAP_REPORT}
    assert json.loads((wt / LOG).read_text()) == {"version": 1, "bootstrap": [entry]}
    assert docs[0]["entry"] == entry
    assert h.state().kind("bootstrap")["finished"]["outcome"] == "delivered"
    h.publish(wt, "docs: bootstrap")

    code, docs, _ = h.run("due", "--cwd", str(h.repo.root))
    assert code == 0, docs
    retro, _, bootstrap = docs
    assert (retro["due"], retro["tickets"], retro["needed"], retro["since"]) == (True, 3, 3, None)  # no retro entry yet
    assert (bootstrap["due"], bootstrap["lastAt"], bootstrap["report"]) == (False, entry["at"], BOOTSTRAP_REPORT)
    assert bootstrap["reason"] == f"already ran on {entry['at']} ({BOOTSTRAP_REPORT})"
    code, docs, _ = h.run("status", "--cwd", str(h.repo.root))
    assert (code, docs[2]["log"]) == (0, entry)
    code, docs, _ = h.run("corpus", "--kind", "retro", "--cwd", str(h.repo.root))
    assert (code, [t["key"] for t in docs[0]["tickets"]]) == (0, ["PROJ-1", "PROJ-2", "PROJ-3"])


def test_record_of_bootstrap_outside_its_branch_exits_1_and_writes_nothing(h):
    h.tickets(1)
    for root in (h.repo.root, h.worktree("maint/retro-1")):
        code, docs, _ = h.run("record", "--kind", "bootstrap", "--report", BOOTSTRAP_REPORT, "--cwd", str(root))
        assert (code, docs[0]["outcome"]) == (1, "error")
        assert "maint/bootstrap-*" in docs[0]["message"]
        assert not (root / LOG).exists()
    assert h.state().kind("bootstrap")["finished"] is None


def test_finish_and_pr_work_for_bootstrap(h):
    h.tickets(1)
    h.launch("bootstrap", h.commits[0], "maint/bootstrap-2026-11-22")
    assert h.run("finish", "--kind", "bootstrap", "--outcome", "failed", "--cwd", str(h.repo.root))[0] == 0
    assert h.state().kind("bootstrap")["finished"]["outcome"] == "failed"
    assert h.run("pr", "--kind", "bootstrap", "--url", PR, "--cwd", str(h.repo.root))[0] == 0
    h.pr_states[PR] = "OPEN"
    report = h.run("due", "--kind", "bootstrap", "--cwd", str(h.repo.root))[1][0]
    assert (report["due"], report["reason"]) == (False, "pr-open")


def test_corpus_of_bootstrap_is_a_usage_error_that_says_why(h):
    code, docs, _ = h.run("corpus", "--kind", "bootstrap", "--cwd", str(h.repo.root))
    assert (code, docs[0]["outcome"], docs[0]["message"]) == (2, "usage", "corpus: the bootstrap kind has no ticket window")


# --- merged-prs -------------------------------------------------------------------------


def test_merged_prs_prints_one_document_for_the_base_branch_with_the_configured_limit(h):
    h.config({"bootstrap": {"prs": 5}})
    calls = []

    def gh(cmd, args, *, cwd=None):
        calls.append(args)
        if args[0] == "api":
            return ""
        return json.dumps([{"number": 7, "title": "feat: x", "url": PR, "mergedAt": "2026-11-01T10:00:00Z", "body": "", "reviews": [], "comments": []}])

    h.gh = gh
    code, docs, out = h.run("merged-prs", "--cwd", str(h.repo.root))
    assert (code, len(out)) == (0, 1), docs
    assert docs[0] == {
        "command": "merged-prs",
        "available": True,
        "baseRef": "origin/main",
        "limit": 5,
        "prs": [{"number": 7, "title": "feat: x", "url": PR, "mergedAt": "2026-11-01T10:00:00Z", "body": "", "comments": []}],
    }
    assert calls[0][4:8] == ["--base", "main", "--limit", "5"]
    assert h.err == []


def test_merged_prs_without_a_working_gh_exits_0_with_one_warning_and_writes_nothing(h):
    before = h.repo.git("status", "--porcelain")
    code, docs, out = h.run("merged-prs", "--cwd", str(h.repo.root))  # the fake gh fails
    assert (code, len(out)) == (0, 1)
    assert (docs[0]["available"], docs[0]["prs"], docs[0]["limit"]) == (False, [], 30)
    assert len(h.err) == 1
    assert h.err[0].startswith("warning: ")
    assert not (h.repo.root / ".claude").exists()
    assert not (h.repo.root / ".git" / "gated-dev").exists()
    assert h.repo.git("status", "--porcelain") == before


# --- usage ---------------------------------------------------------------------------

REPORT = ["--report", "retro/retro-1.md"]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        ["due", "--kind", "nope"],
        ["due", "extra"],
        ["due", "--bogus"],
        ["due", "--kind"],
        ["corpus"],
        ["corpus", "--kind", "retro", "--from", "xyz"],
        ["corpus", "--kind", "claude-md", "--from", "abcdef1"],
        ["status", "--kind", "retro"],
        ["due", "--outcome", "failed"],
        ["record", "--kind", "retro", *REPORT],
        ["record", "--kind", "retro", "--tickets", "PROJ-1"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", *REPORT, "--n", "0"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", *REPORT, "--n", "x"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "/abs/r.md"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "../r.md"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", *REPORT, "--changed", "CLAUDE.md"],
        ["record", "--kind", "claude-md", "--report", "r.md"],
        ["record", "--kind", "claude-md", "--report", "r.md", "--changed", "CLAUDE.md", "--tickets", "PROJ-1"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", *REPORT, "--base-commit", "zzzzzzz"],
        ["finish", "--kind", "retro"],
        ["finish", "--kind", "retro", "--outcome", "delivered"],
        ["finish", "--kind", "retro", "--outcome", "no-change", "--url", PR],
        ["pr", "--kind", "retro"],
        ["pr", "--kind", "retro", "--url", "not-a-url"],
        ["check-claude-md", "--budget", "x"],
        ["check-claude-md", "--budget", "-1"],
        ["check-claude-md", "--kind", "claude-md"],
        ["check-claude-md", "--report", "/abs.md"],
        ["check-claude-md", "--report-only"],
        ["record", "--kind", "claude-md", "--report", "r.md", "--report-only", "--changed", "CLAUDE.md"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", *REPORT, "--report-only"],
        ["record", "--report", "r.md", "--report-only"],
        ["due", "--report-only"],
        ["corpus", "--kind", "bootstrap", "--from", "abcdef1"],
        ["record", "--kind", "bootstrap"],
        ["record", "--kind", "bootstrap", "--report", "r.md", "--tickets", "PROJ-1"],
        ["record", "--kind", "bootstrap", "--report", "r.md", "--changed", "CLAUDE.md"],
        ["record", "--kind", "bootstrap", "--report", "r.md", "--report-only"],
        ["record", "--kind", "bootstrap", "--report", "r.md", "--n", "1"],
        ["merged-prs", "--kind", "bootstrap"],
        ["merged-prs", "--limit", "5"],
        ["config-proposal", "--fetch"],
        ["due", "--proposal", "p.json"],
    ],
)
def test_usage_errors_exit_2(h, argv):
    code, docs, _ = h.run(*argv)
    assert code == 2
    assert docs[0]["outcome"] == "usage"
    assert h.err[0].startswith("Usage: maint.py")


def test_help_prints_the_usage_and_exits_0(h):
    code, _, out = h.run("--help")
    assert code == 0
    assert out[0].startswith("Usage: maint.py")
    assert "check-claude-md" in out[0]
    assert "--report-only" in out[0]


# --- the entry stub ----------------------------------------------------------------------


def test_the_stub_runs_due_in_a_real_process(h):
    h.tickets(3)
    proc = subprocess.run(
        [*Entrypoints.maint(), "due", "--kind", "retro", "--cwd", str(h.repo.root)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **h.repo.env()},
        cwd=h.repo.tmp,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert (report["kind"], report["due"], report["tickets"]) == ("retro", True, 3)


def test_the_stub_reports_a_usage_error_with_exit_2(h):
    proc = subprocess.run([*Entrypoints.maint(), "nope"], capture_output=True, text=True, check=False, cwd=h.repo.tmp)
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["outcome"] == "usage"
