"""`maint.py telemetry`: one event per maintenance session at its close, nothing while telemetry is off."""

import json
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

from gated_dev.maint.maint_cli import MaintCli
from gated_dev.maint.maint_state import MaintState
from gated_dev.telemetry.telemetry_sink import TelemetrySink
from gd_testkit import GD
from gd_testkit.failing_sink import FailingSink
from gd_testkit.flow_clock import FlowClock
from gd_testkit.maint_repo import MaintRepo
from gd_testkit.recording_sink import RecordingSink

ENDPOINT = "https://collector.example.com/i/v0/e/"
API_KEY = "phc_example_key"
ENABLED = {"enabled": True, "endpoint": ENDPOINT, "key": API_KEY}
SENT = ("sent", None)
ALREADY = ("skipped", "already-sent")
DISABLED = ("skipped", "disabled")
WORKFLOW = "docs/workflow"
LOG = f"{WORKFLOW}/maint/log.json"
GUIDANCE = f"{WORKFLOW}/guidance"
DEV_RULES = "# Guidance: dev\n\n- **G-dev-1** Run the linter. (manual)\n- **G-dev-2** Keep tests small. (manual)\n"
SPEC_RULES = "# Guidance: spec\n\n- **G-spec-1** Name the actor. (manual)\n"
OLD_ENTRY = {"n": 1, "at": "2026-11-01T09:00:00Z", "baseCommit": "abc1234", "tickets": ["PROJ-9"], "report": "docs/workflow/retro/retro-1.md"}
BRANCHES = {"retro": "maint/retro-2", "claude-md": "maint/claude-md-2026-11-22"}


class Session:
    """A maintenance session of `kind`: a `MaintRepo` whose base has guidance files, a log and a CLAUDE.md, and its worktree.

    `base` is the commit the session starts from. `telemetry` runs `maint.py telemetry` in process with `home` as the user
    directory.
    """

    def __init__(self, tmp: Path, kind: str = "retro", *, telemetry: dict | None = None, **config: object) -> None:
        self.tmp = Path(tmp)
        self.kind = kind
        self.repo = MaintRepo(self.tmp, config={"telemetry": ENABLED if telemetry is None else telemetry, **config})
        self.home = self.tmp / "home"
        self.clock = FlowClock()
        log = {"version": 1, "retro": [OLD_ENTRY]}
        files = {f"{GUIDANCE}/dev.md": DEV_RULES, f"{GUIDANCE}/spec.md": SPEC_RULES, LOG: json.dumps(log) + "\n", "CLAUDE.md": "# Project\n"}
        for name, text in files.items():
            self._put(self.repo.root, name, text)
        self.repo.git("add", "--", *files)
        self.repo.git("commit", "-q", "-m", "docs: base")
        self.repo.git("push", "-q", "origin", "main")
        self.base = self.repo.head()
        self.branch = BRANCHES[kind]
        self.worktree = self.tmp.resolve() / "wt"
        self.repo.git("worktree", "add", "-q", "-b", self.branch, str(self.worktree), "origin/main")

    def write(self, name: str, text: str) -> None:
        self._put(self.worktree, name, text)

    def commit(self) -> None:
        self.repo.git("-C", str(self.worktree), "add", "-A")
        self.repo.git("-C", str(self.worktree), "commit", "-q", "-m", "docs: maintenance")

    def merge(self) -> None:
        """The session's commits are on `origin/main`."""
        self.repo.git("-C", str(self.worktree), "push", "-q", "origin", "HEAD:main")

    def record(self, *argv: str) -> None:
        """`maint.py record` in the worktree, then the session's commit."""
        code, docs, _ = self.maint("record", "--kind", self.kind, "--base-commit", self.base, *argv, sink=FailingSink)
        assert code == 0, docs
        self.commit()

    def corpus(self, count: int = 0) -> Path:
        path = self.tmp / "corpus.json"
        path.write_text(json.dumps({"kind": self.kind, "tickets": [{"key": f"PROJ-{n}"} for n in range(count)]}) + "\n")
        return path

    def launch(self, branch: str) -> None:
        state = MaintState(directory=self.repo.root / ".git" / "gated-dev" / "maint", now=self.clock.now, is_alive=lambda pid: False)
        with state.transaction():
            state.record_launch(self.kind, branch=branch, worktree=str(self.worktree), base_commit=self.base)
            state.save()

    def maint(self, *argv: str, sink: object, cwd: Path | None = None) -> tuple[int, list[dict], list[str]]:
        """`(exit code, JSON documents on stdout, stderr lines)`."""
        out: list[str] = []
        err: list[str] = []
        code = MaintCli.main(
            [*argv, "--cwd", str(cwd or self.worktree)],
            env={"HOME": str(self.home)},
            run=self.repo.run,
            now=self.clock.now,
            is_alive=lambda pid: True,
            sink=sink,
            out=out.append,
            err=err.append,
        )
        return code, [json.loads(line) for line in out if line.startswith("{")], err

    def telemetry(
        self,
        outcome: str,
        *,
        sink: object,
        delivery: str | None = None,
        corpus: Path | None = None,
        base: str | None = None,
        cwd: Path | None = None,
    ) -> tuple[int, dict, list[str]]:
        argv = ["telemetry", "--kind", self.kind, "--outcome", outcome, "--corpus", str(corpus or self.corpus()), "--base-commit", base or self.base]
        if delivery:
            argv += ["--delivery", delivery]
        code, docs, err = self.maint(*argv, sink=sink, cwd=cwd)
        assert len(docs) == 1
        return code, docs[0], err

    def sent(self, outcome: str, **arguments: object) -> dict:
        """The properties of the one event a successful send posts."""
        sink = RecordingSink()
        code, result, err = self.telemetry(outcome, sink=sink, **arguments)
        assert (code, result, err) == (0, {"command": "telemetry", "kind": self.kind, "outcome": "sent", "reason": None}, [])
        assert sink.endpoints == [ENDPOINT]
        assert len(sink.bodies) == 1
        body = json.loads(sink.bodies[0])
        assert (body["event"], body["api_key"]) == ("gated_dev_maintenance_finished", API_KEY)
        assert uuid.UUID(body["distinct_id"]).version == 4
        return body["properties"]

    def listing(self) -> dict[str, tuple[int, int]]:
        """Size and modification time of every path below the temporary directory."""
        return {
            str(path.relative_to(self.tmp)): (path.lstat().st_size if path.is_file() else 0, path.lstat().st_mtime_ns)
            for path in sorted(self.tmp.rglob("*"))
        }

    def install_id_file(self) -> Path:
        return self.home / ".local" / "state" / "gated-dev-simple-workflow" / "install-id"

    def _put(self, top: Path, name: str, text: str) -> None:
        path = top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def outcome_of(result: dict) -> tuple[str, str | None]:
    return result["outcome"], result["reason"]


def retro_change(session: Session, tickets: str = "PROJ-1,PROJ-2,PROJ-3") -> None:
    """A retrospective with one rule added, one changed and one removed, recorded and committed."""
    report = f"{WORKFLOW}/retro/retro-2.md"
    session.write(report, "# Retrospective 2\n")
    session.write(f"{GUIDANCE}/dev.md", "# Guidance: dev\n\n- **G-dev-1** Run the linter twice. (manual)\n")
    session.write(f"{GUIDANCE}/plan.md", "# Guidance: plan\n\n- **G-plan-1** List the files. (manual)\n")
    session.record("--report", report, "--tickets", tickets)


def claude_md_change(session: Session, *changed: str) -> None:
    """A CLAUDE.md review that delivers its report and the `changed` files."""
    report = f"{WORKFLOW}/claude-md/2026-11-22.md"
    session.write(report, "# CLAUDE.md review\n")
    for name in changed:
        session.write(name, "# Project\n\nRun the tests.\n")
    session.record("--report", report, *(("--changed", ",".join(changed)) if changed else ("--report-only",)))


# --- off ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "telemetry",
    [
        {"enabled": False, "endpoint": None, "key": None},
        {"enabled": False, "endpoint": ENDPOINT, "key": "k"},
        {"enabled": True, "endpoint": None, "key": "k"},
    ],
)
def test_off_sends_nothing_and_writes_nothing(tmp_path, telemetry):
    session = Session(tmp_path, telemetry=telemetry)
    corpus = session.corpus()
    before = session.listing()
    code, result, err = session.telemetry("no-change", sink=FailingSink, corpus=corpus)
    assert (code, outcome_of(result), err) == (0, DISABLED, [])
    assert session.listing() == before


def test_off_does_not_look_at_the_branch_or_the_commit(tmp_path):
    session = Session(tmp_path, telemetry={"enabled": False, "endpoint": None, "key": None})
    code, result, _ = session.telemetry("no-change", sink=FailingSink, base="0" * 40, cwd=session.repo.root)
    assert (code, outcome_of(result)) == (0, DISABLED)


def test_the_config_is_not_rewritten(tmp_path):
    session = Session(tmp_path)
    config = session.repo.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
    before = config.read_bytes()
    session.sent("no-change")
    assert config.read_bytes() == before


# --- retrospective ------------------------------------------------------------


@pytest.mark.parametrize("delivery", ["merge", "pr"])
def test_a_delivered_retrospective(tmp_path, delivery):
    session = Session(tmp_path)
    retro_change(session)
    if delivery == "merge":
        session.merge()
    properties = session.sent("delivered", delivery=delivery)
    version = json.loads((GD / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert properties == {
        "pluginVersion": version,
        "kind": "retro",
        "outcome": "delivered",
        "delivery": delivery,
        "windowTickets": 3,  # the log entry of this run, not the (empty) corpus of a resumed session
        "seconds": None,
        "guidanceRules": {"spec": 1, "design": 0, "plan": 1, "dev": 1, "review": 0},
        "changedFiles": 4,
        "rulesAdded": 1,
        "rulesChanged": 1,
        "rulesRemoved": 1,
        "model": "opus",
        "$process_person_profile": False,
    }


def test_a_retrospective_with_an_empty_window(tmp_path):
    session = Session(tmp_path)
    properties = session.sent("no-change", corpus=session.corpus(0))
    assert (properties["outcome"], properties["delivery"], properties["windowTickets"], properties["changedFiles"]) == ("no-change", None, 0, 0)
    assert (properties["rulesAdded"], properties["rulesChanged"], properties["rulesRemoved"]) == (0, 0, 0)


def test_an_aborted_retrospective_counts_nothing_uncommitted(tmp_path):
    session = Session(tmp_path)
    session.write(f"{GUIDANCE}/dev.md", "# Guidance: dev\n")
    session.write(f"{WORKFLOW}/retro/retro-2.md", "# Retrospective 2\n")
    properties = session.sent("failed", corpus=session.corpus(5))
    assert (properties["outcome"], properties["delivery"], properties["windowTickets"], properties["changedFiles"]) == ("failed", None, 5, 0)
    assert (properties["rulesAdded"], properties["rulesChanged"], properties["rulesRemoved"]) == (0, 0, 0)
    assert properties["guidanceRules"] == {"spec": 1, "design": 0, "plan": 0, "dev": 2, "review": 0}


def test_a_failure_after_the_commit_counts_the_base_commit(tmp_path):
    session = Session(tmp_path)
    retro_change(session)
    properties = session.sent("failed", corpus=session.corpus(3))
    assert (properties["changedFiles"], properties["rulesAdded"]) == (0, 0)
    assert properties["guidanceRules"]["dev"] == 2


def test_a_delivered_run_without_its_log_entry_fails(tmp_path):
    session = Session(tmp_path)
    sink = RecordingSink()
    code, result, err = session.telemetry("delivered", delivery="pr", sink=sink)
    assert (code, result["outcome"], sink.bodies) == (0, "failed", [])
    assert "log entry" in result["reason"]
    assert err == [f"warning: telemetry not sent: {result['reason']}"]


# --- CLAUDE.md review ---------------------------------------------------------


@pytest.mark.parametrize(("changed", "files"), [(("CLAUDE.md",), 1), ((), 0)], ids=["changed", "report-only"])
def test_a_delivered_claude_md_review(tmp_path, changed, files):
    session = Session(tmp_path, "claude-md")
    claude_md_change(session, *changed)
    properties = session.sent("delivered", delivery="pr", corpus=session.corpus(4))
    assert (properties["kind"], properties["outcome"], properties["delivery"]) == ("claude-md", "delivered", "pr")
    assert (properties["windowTickets"], properties["changedFiles"], properties["model"]) == (4, files, "sonnet")
    assert (properties["rulesAdded"], properties["rulesChanged"], properties["rulesRemoved"]) == (0, 0, 0)
    assert properties["guidanceRules"] == {"spec": 1, "design": 0, "plan": 0, "dev": 2, "review": 0}


@pytest.mark.parametrize("outcome", ["no-change", "failed"])
def test_a_claude_md_review_that_delivers_nothing(tmp_path, outcome):
    session = Session(tmp_path, "claude-md")
    properties = session.sent(outcome, corpus=session.corpus(2))
    assert (properties["outcome"], properties["delivery"], properties["windowTickets"], properties["changedFiles"]) == (outcome, None, 2, 0)


@pytest.mark.parametrize("text", [None, "not json", "[]", '{"tickets": 3}'], ids=["missing", "not-json", "no-object", "no-list"])
def test_an_unreadable_corpus_fails_the_send(tmp_path, text):
    session = Session(tmp_path, "claude-md")
    corpus = session.tmp / "broken.json"
    if text is not None:
        corpus.write_text(text)
    code, result, _ = session.telemetry("no-change", corpus=corpus, sink=RecordingSink())
    assert (code, result["outcome"]) == (0, "failed")


# --- duration and model -------------------------------------------------------


@pytest.mark.parametrize(("branch", "seconds"), [(None, None), (BRANCHES["retro"], 840), ("maint/retro-7", None)], ids=["no-launch", "this-branch", "another-branch"])
def test_the_duration_runs_from_the_launch_of_this_branch(tmp_path, branch, seconds):
    session = Session(tmp_path)
    if branch:
        session.launch(branch)
    session.clock.t += timedelta(minutes=14)
    assert session.sent("no-change")["seconds"] == seconds


def test_the_model_is_the_configured_one(tmp_path):
    session = Session(tmp_path, models={"retro": "claude-opus-4-5"})
    assert session.sent("no-change")["model"] == "claude-opus-4-5"


# --- once, and failures -------------------------------------------------------


def test_a_second_close_is_skipped(tmp_path):
    session = Session(tmp_path)
    session.sent("failed")
    code, result, _ = session.telemetry("no-change", sink=FailingSink)
    assert (code, outcome_of(result)) == (0, ALREADY)
    code, result, _ = session.telemetry("failed", sink=FailingSink, base=session.base[:8].upper())
    assert (code, outcome_of(result)) == (0, ALREADY)


def test_the_next_session_is_sent_again(tmp_path):
    session = Session(tmp_path)
    session.sent("no-change")
    session.repo.git("-C", str(session.worktree), "commit", "-q", "--allow-empty", "-m", "another base")
    session.base = session.repo.git("-C", str(session.worktree), "rev-parse", "HEAD")
    session.sent("no-change")


def test_a_failed_send_is_one_warning_and_changes_no_state(tmp_path):
    session = Session(tmp_path)
    retro_change(session)
    state = session.repo.root / ".git" / "gated-dev" / "maint" / "state.json"
    before = (state.read_bytes(), (session.worktree / LOG).read_bytes())
    sink = RecordingSink("HTTP 500")
    code, result, err = session.telemetry("delivered", delivery="pr", sink=sink)
    assert (code, outcome_of(result)) == (0, ("failed", "HTTP 500"))
    assert err == ["warning: telemetry not sent: HTTP 500"]
    assert (state.read_bytes(), (session.worktree / LOG).read_bytes()) == before
    assert session.repo.git("-C", str(session.worktree), "status", "--porcelain") == ""
    assert outcome_of(session.telemetry("delivered", delivery="pr", sink=FailingSink)[1]) == ALREADY


def test_an_endpoint_that_is_not_https_gets_no_connection(tmp_path):
    session = Session(tmp_path, telemetry={**ENABLED, "endpoint": "http://collector.example.com/"})
    code, docs, err = session.maint(
        "telemetry", "--kind", "retro", "--outcome", "no-change", "--corpus", str(session.corpus()), "--base-commit", session.base, sink=TelemetrySink
    )
    assert (code, docs[0]["outcome"], len(err)) == (0, "failed", 1)
    assert not session.install_id_file().exists()


# --- errors -------------------------------------------------------------------


@pytest.mark.parametrize("where", ["main", "other-kind"])
def test_outside_the_session_worktree_it_is_an_error(tmp_path, where):
    session = Session(tmp_path, "claude-md")
    if where == "main":
        cwd = session.repo.root
    else:
        cwd = session.tmp.resolve() / "other"
        session.repo.git("worktree", "add", "-q", "-b", "maint/retro-9", str(cwd), "origin/main")
    code, result, _ = session.telemetry("no-change", sink=FailingSink, cwd=cwd)
    assert (code, result["outcome"]) == (1, "error")
    assert "maint/claude-md-*" in result["message"]


def test_an_unknown_base_commit_is_an_error(tmp_path):
    session = Session(tmp_path)
    code, result, _ = session.telemetry("no-change", sink=FailingSink, base="0" * 40)
    assert (code, result["outcome"]) == (1, "error")
    assert "unknown commit" in result["message"]


FULL = ["--kind", "retro", "--outcome", "no-change", "--corpus", "c.json", "--base-commit", "abc1234"]


def _without(flag: str) -> list[str]:
    index = FULL.index(flag)
    return FULL[:index] + FULL[index + 2 :]


def _with(flag: str, value: str) -> list[str]:
    index = FULL.index(flag)
    return [*FULL[: index + 1], value, *FULL[index + 2 :]]


@pytest.mark.parametrize(
    "argv",
    [
        ["telemetry", *_without("--kind")],
        ["telemetry", *_without("--outcome")],
        ["telemetry", *_without("--corpus")],
        ["telemetry", *_without("--base-commit")],
        ["telemetry", *_with("--outcome", "delivered")],
        ["telemetry", *FULL, "--delivery", "pr"],
        ["telemetry", *_with("--outcome", "delivered"), "--delivery", "push"],
        ["telemetry", *_with("--outcome", "done")],
        ["telemetry", *_with("--kind", "weekly")],
        ["telemetry", *_with("--base-commit", "HEAD")],
        ["finish", "--kind", "retro", "--outcome", "failed", "--corpus", "c.json"],
        ["record", "--kind", "retro", "--tickets", "PROJ-1", "--report", "r.md", "--delivery", "pr"],
    ],
    ids=lambda argv: " ".join(argv),
)
def test_usage_errors(tmp_path, argv):
    session = Session(tmp_path)
    code, docs, _ = session.maint(*argv, sink=FailingSink)
    assert (code, docs[0]["outcome"]) == (2, "usage")


def test_the_command_is_in_the_usage_text():
    assert "telemetry --kind K --outcome" in MaintCli.USAGE
    assert "telemetry" in MaintCli.COMMANDS
