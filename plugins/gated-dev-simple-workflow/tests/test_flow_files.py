"""File-based flow (no `tracker`): `flow.py candidates` and `FileCandidates`, with a fake git."""

import json
from datetime import UTC, datetime

import pytest

from gated_dev.completed_run import CompletedRun
from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow.flow_state import FlowState
from gated_dev.ticket_file import TicketFile
from gated_dev.ticket_key import TicketKey

CLOCK = datetime(2026, 11, 22, 9, 0, 0, tzinfo=UTC)


class Repo:
    """A main checkout with ticket files, fake worktrees, branches and `Ticket-Merge` trailers on origin."""

    def __init__(self, tmp_path, config=None):
        self.tmp = tmp_path
        self.runs: dict[str, str] = {}  # key -> branch of a live worktree
        self.branches: list[str] = []  # refs from for-each-ref
        self.merged: set[str] = set()  # keys with a Ticket-Merge trailer on origin
        cfg = tmp_path / ".claude" / "gated-dev-simple-workflow"
        cfg.mkdir(parents=True)
        (cfg / "config.json").write_text(json.dumps(config or {}))

    def ticket(self, key, title="Do it", **front):
        d = self.tmp / "docs" / "tickets" / key
        d.mkdir(parents=True, exist_ok=True)
        lines = [f"{k}: {json.dumps(v) if isinstance(v, list) else v}" for k, v in front.items()]
        head = "---\n" + "\n".join(lines) + "\n---\n" if lines else ""
        (d / "ticket.md").write_text(f"{head}\n# {title}\n\nBody.\n" if title else f"{head}\nno title\n")

    def git(self, file, argv):
        if argv[-1] == "--git-common-dir":  # absolute, as `rev-parse --path-format=absolute` answers
            return CompletedRun(f"{self.tmp / '.git'}\n", "")
        if "for-each-ref" in argv:
            prefixes = [a for a in argv if a.startswith("refs/")]
            hits = [b for b in self.branches if any(f"refs/heads/{b}".startswith(p) or f"refs/remotes/{b}".startswith(p) for p in prefixes)]
            return CompletedRun("".join(f"{b}\n" for b in hits), "")
        if "log" in argv:
            grep = next(a for a in argv if a.startswith("--grep="))[len("--grep=") :]
            key = grep.removeprefix("Ticket-Merge: ")
            return CompletedRun(f"Merge\n\n{grep}\n\0" if key in self.merged else "", "")
        blocks = [f"worktree {self.tmp}\nbranch refs/heads/main"]
        blocks += [f"worktree {self.tmp / f'wt-{k}'}\nbranch refs/heads/{b}" for k, b in self.runs.items()]
        return CompletedRun("\n\n".join(blocks) + "\n", "")

    def gh(self, cmd, args, *, cwd=None):
        return self.git(cmd, args).stdout

    def state(self, parent="all"):
        return FlowState(directory=self.tmp / ".git" / "gated-dev" / "flow", parent=parent, now=lambda: CLOCK, is_alive=lambda pid: False)

    def cli(self, *argv):
        out: list[str] = []
        code = FlowCli.main(
            list(argv), env={}, run=self.git, gh_run=self.gh, sleep=lambda s: None, now=lambda: CLOCK,
            is_alive=lambda pid: False, out=out.append, err=lambda line: None,
        )  # fmt: skip
        return code, json.loads(out[-1])


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def summary(result):
    return [(t["key"], t["reason"]) for t in result["tickets"]]


def test_front_matter_forms():
    text = "---\nparent: EPIC\nrank: 2\nblockedBy: [A-1, 'A-2']\nother:\n  - x\n  - \"y\"\nstatus: Done\n---\n# T\n"
    ticket = TicketFile(text)
    assert ticket.meta == {"parent": "EPIC", "rank": "2", "blockedBy": ["A-1", "A-2"], "other": ["x", "y"], "status": "Done"}
    assert (ticket.body, ticket.title) == ("# T\n", "T")
    assert (ticket.number("rank"), ticket.number("parent"), ticket.number("missing")) == (2, None, None)
    assert (ticket.text_value("parent"), ticket.text_value("other")) == ("EPIC", None)
    assert ticket.keys("blockedBy") == ["A-1", "A-2"]
    assert TicketFile("---\nb: A-1, A-2 A-3\n---\n").keys("b") == ["A-1", "A-2", "A-3"]
    plain = TicketFile("# no front matter\n")
    assert (plain.meta, plain.body, plain.title) == ({}, "# no front matter\n", "no front matter")
    assert TicketFile("---\na: 1\nnot a pair\n  - orphan\n---\n").meta == {"a": "1"}
    assert sorted(["T-10", "t-2", "T-1"], key=lambda k: TicketKey(k).sort_key()) == ["T-1", "t-2", "T-10"]


def test_all_takes_every_ticket_in_rank_then_natural_key_order(repo):
    repo.ticket("T-10")
    repo.ticket("T-2")
    repo.ticket("T-9", rank=1)
    repo.ticket("T-1", rank="5")
    code, result = repo.cli("candidates", "--parent", "all")
    assert code == 0
    assert result["command"] == "candidates"
    assert [t["key"] for t in result["tickets"]] == ["T-9", "T-1", "T-2", "T-10"]
    assert result["ready"] == ["T-9", "T-1", "T-2", "T-10"]
    assert result["tickets"][0]["title"] == "Do it"


def test_a_named_parent_takes_the_tickets_that_name_it_but_not_itself(repo):
    repo.ticket("EPIC")
    repo.ticket("T-1", parent="EPIC")
    repo.ticket("T-2", parent="OTHER")
    repo.ticket("T-3")
    _, result = repo.cli("candidates", "--parent", "EPIC")
    assert result["parent"] == "EPIC"
    assert [t["key"] for t in result["tickets"]] == ["T-1"]


def test_not_ready_reasons(repo):
    repo.ticket("A", status="done")
    repo.ticket("B", title=None)
    repo.ticket("C")
    repo.ticket("D")
    repo.ticket("E")
    repo.ticket("F", blockedBy=["A"])
    repo.ticket("G", blockedBy="C, Z")
    repo.ticket("H", blockedBy=["Z"])
    repo.ticket("I", blockedBy=["M"])
    repo.merged.add("M")
    repo.runs["D"] = "D/work"
    repo.branches.append("E/old-run")
    state = repo.state()
    state.skip("C", "later")
    state.save()
    _, result = repo.cli("candidates", "--parent", "all")
    assert summary(result) == [
        ("A", "status: done"),
        ("B", 'ticket.md has no "# " title'),
        ("C", "in the flow (skipped)"),
        ("D", "has a run this flow did not launch"),
        ("E", "has the branch E/old-run from an earlier run (set status: done, or delete the branch)"),
        ("F", None),
        ("G", "blocked by C (skipped)"),
        ("H", "blocked by Z (no ticket file)"),
        ("I", None),
    ]
    assert result["ready"] == ["F", "I"]


def test_a_blocker_merged_in_this_flow_is_done(repo):
    repo.ticket("A")
    repo.ticket("B", blockedBy=["A"])
    state = repo.state()
    state.add_launched("A", summary="s", reason="r")
    state.tickets["A"]["status"] = "merged"
    state.save()
    _, result = repo.cli("candidates", "--parent", "all")
    assert summary(result) == [("A", "in the flow (merged)"), ("B", None)]


def test_candidates_writes_no_state(repo):
    repo.ticket("A")
    repo.cli("candidates", "--parent", "all")
    assert not (repo.tmp / ".git" / "gated-dev" / "flow" / "all.json").exists()


def test_candidates_refuses_a_tracker(tmp_path):
    repo = Repo(tmp_path, config={"tracker": {"type": "jira"}})
    code, result = repo.cli("candidates", "--parent", "PROJ-1")
    assert code == 1
    assert "flow.jql" in result["message"]


def test_all_is_accepted_whatever_the_key_pattern(tmp_path):
    repo = Repo(tmp_path, config={"keyPattern": "^[A-Z]+-\\d+$"})
    repo.ticket("PROJ-1")
    code, result = repo.cli("candidates", "--parent", "all")
    assert code == 0
    assert result["ready"] == ["PROJ-1"]
    code, result = repo.cli("candidates", "--parent", "epic")
    assert code == 1
    assert "not a valid ticket key" in result["message"]
