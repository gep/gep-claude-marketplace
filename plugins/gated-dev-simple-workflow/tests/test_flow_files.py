"""File-based flow (no `tracker`): `flow.py candidates` and `FileCandidates`, with a fake git."""

import pytest

from gated_dev.flow.file_candidates import FileCandidates
from gated_dev.launch.origin_tickets import OriginTickets
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.ticket_file import TicketFile
from gated_dev.ticket_key import TicketKey
from gd_testkit.file_flow_repo import FileFlowRepo


@pytest.fixture
def repo(tmp_path):
    return FileFlowRepo(tmp_path)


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


def test_a_passed_key_is_still_ready_for_the_pick(repo):
    repo.ticket("A")
    assert repo.cli("pass", "--parent", "all", "A", "--reason", "launch failed: no tab")[0] == 0
    _, result = repo.cli("candidates", "--parent", "all")
    assert result["ready"] == ["A"]


def test_candidates_writes_no_state(repo):
    repo.ticket("A")
    repo.cli("candidates", "--parent", "all")
    assert not (repo.tmp / ".git" / "gated-dev" / "flow" / "all.json").exists()


def test_candidates_refuses_a_tracker(tmp_path):
    repo = FileFlowRepo(tmp_path, config={"tracker": {"type": "jira"}})
    code, result = repo.cli("candidates", "--parent", "PROJ-1")
    assert code == 1
    assert "flow.jql" in result["message"]


def test_all_is_accepted_whatever_the_key_pattern(tmp_path):
    repo = FileFlowRepo(tmp_path, config={"keyPattern": "^[A-Z]+-\\d+$"})
    repo.ticket("PROJ-1")
    code, result = repo.cli("candidates", "--parent", "all")
    assert code == 0
    assert result["ready"] == ["PROJ-1"]
    code, result = repo.cli("candidates", "--parent", "epic")
    assert code == 1
    assert "not a valid ticket key" in result["message"]


def test_a_ticket_only_on_origin_is_listed_under_the_same_rules(repo):
    repo.ticket("T-1", rank=2)
    repo.origin_ticket("T-2", title="From GitHub", rank=1)
    repo.origin_ticket("T-3", status="Done")
    repo.origin_ticket("T-4", blockedBy=["T-1"])
    repo.origin_ticket("T-5", blockedBy=["T-3"])
    repo.origin_ticket("T-6")
    repo.origin_ticket("T-7", parent="OTHER")
    repo.origin_ticket("T-8", title=None)
    repo.branches.append("T-6/old-run")
    code, result = repo.cli("candidates", "--parent", "all")
    assert code == 0, result
    assert summary(result) == [
        ("T-2", None),
        ("T-1", None),
        ("T-3", "status: done"),
        ("T-4", "blocked by T-1 (not done)"),
        ("T-5", None),
        ("T-6", "has the branch T-6/old-run from an earlier run (set status: done, or delete the branch)"),
        ("T-7", None),
        ("T-8", 'ticket.md has no "# " title'),
    ]
    first, local = result["tickets"][:2]
    assert (first["title"], first["rank"], first["file"], first["originFile"]) == ("From GitHub", 1, None, "origin/main:docs/tickets/T-2/ticket.md")
    assert (local["file"], local["originFile"]) == (str(repo.tmp / "docs" / "tickets" / "T-1" / "ticket.md"), None)
    assert repo.warnings() == []
    assert next(c[0] for c in repo.calls if c[0] in ("fetch", "show", "-c")) == "fetch"


def test_a_named_parent_takes_its_tickets_on_origin(repo):
    repo.ticket("T-1", parent="EPIC")
    repo.origin_ticket("T-2", parent="EPIC")
    repo.origin_ticket("T-3", parent="OTHER")
    repo.origin_ticket("EPIC")
    _, result = repo.cli("candidates", "--parent", "EPIC")
    assert result["ready"] == ["T-1", "T-2"]


def test_the_copy_of_the_main_checkout_wins(repo):
    repo.ticket("T-1", title="Edited here")
    repo.origin_ticket("T-1", title="As merged", status="done")
    _, result = repo.cli("candidates", "--parent", "all")
    [entry] = result["tickets"]
    assert (entry["title"], entry["ready"], entry["originFile"]) == ("Edited here", True, None)
    assert entry["file"].endswith("docs/tickets/T-1/ticket.md")


def test_a_failed_fetch_is_a_warning_and_the_last_fetched_refs_are_used(repo):
    repo.origin_ticket("T-1")
    repo.cli("candidates", "--parent", "all")
    repo.origin_ticket("T-2")
    repo.fetch_fails = True
    code, result = repo.cli("candidates", "--parent", "all")
    assert (code, result["ready"]) == (0, ["T-1"])
    assert repo.warnings() == [
        "warning: git fetch origin main failed (git failed: fatal: unable to access the remote Try again); using the last fetched origin/main"
    ]


def test_config_base_branch_is_fetched(tmp_path):
    repo = FileFlowRepo(tmp_path, config={"baseBranch": "dev"})
    repo.origin_ticket("T-1")
    _, result = repo.cli("candidates", "--parent", "all")
    assert ["fetch", "origin", "dev"] in repo.calls
    assert result["tickets"][0]["originFile"] == "origin/dev:docs/tickets/T-1/ticket.md"


def test_without_an_origin_remote_only_the_main_checkout_is_listed(tmp_path):
    repo = FileFlowRepo(tmp_path, origin=False)
    repo.ticket("T-1")
    repo.origin_ticket("T-2")
    code, result = repo.cli("candidates", "--parent", "all")
    assert (code, result["ready"], repo.warnings()) == (0, ["T-1"], [])
    assert not [c for c in repo.calls if c[0] == "fetch"]


def test_a_file_that_is_not_utf_8_is_unreadable_and_the_rest_is_listed(repo):
    repo.ticket("T-1")
    repo.ticket("T-2")
    (repo.tmp / "docs" / "tickets" / "T-2" / "ticket.md").write_bytes(b"# caf\xe9\n")
    code, result = repo.cli("candidates", "--parent", "all")
    assert (code, result["ready"]) == (0, ["T-1"])
    assert result["tickets"][1]["reason"].startswith("unreadable: ")


def test_ready_keys_are_the_ready_tickets_in_pick_order(repo):
    repo.ticket("T-1", rank=2)
    repo.origin_ticket("T-2", rank=1)
    repo.ticket("T-3", status="done")
    repo.git("git", ["fetch", "origin", "main"])
    project = TicketProject(repo.tmp, repo.git)
    config = project.read_config()
    candidates = FileCandidates(project, auto_merged=lambda key: False, origin=OriginTickets(project, config))
    assert candidates.ready_keys(parent="all", config=config, state=repo.state()) == ["T-2", "T-1"]


def test_launch_dry_run_takes_the_title_of_a_ticket_only_on_origin(repo):
    repo.origin_ticket("T-1", title="Merged on GitHub")
    repo.cli("candidates", "--parent", "all")
    code, result = repo.cli("launch", "--parent", "all", "T-1", "--dry-run")
    assert code == 0, result
    assert (result["plan"]["mode"], result["plan"]["title"]) == ("main-checkout", "T-1 \u00b7 Merged on GitHub")
    assert not (repo.tmp / "docs" / "tickets" / "T-1").exists()
    assert [c[0] for c in repo.calls].count("fetch") == 1  # the launcher reads what `candidates` fetched


# --- accepted dependencies, run last, the tickets of the requirements pass ----


def depend(repo, key, *others):
    """A saved flow state in which the developer accepted "`key` needs `others`"."""
    state = repo.state()
    state.load()
    state.dependencies[key] = {other: {"at": "2026-12-22T09:00:00Z", "reason": "same table"} for other in others}
    state.save()
    return state


def reading(repo, parent="all", state=None):
    project = TicketProject(repo.tmp, repo.git)
    config = project.read_config()
    candidates = FileCandidates(project, auto_merged=lambda key: key in repo.merged, origin=OriginTickets(project, config))
    return candidates.sources(parent=parent, config=config, state=state or repo.state())


def test_an_entry_says_whether_only_a_blocker_holds_it_back(repo):
    repo.ticket("A")
    repo.ticket("B", blockedBy=["A"])
    repo.ticket("C", status="done", blockedBy=["A"])
    repo.ticket("D", title=None, blockedBy=["A"])
    repo.ticket("E")
    repo.ticket("F")
    repo.merged.add("F")
    state = repo.state()
    state.skip("E", "later")
    state.save()
    _, result = repo.cli("candidates", "--parent", "all")
    flags = {t["key"]: (t["ready"], t["blocked"], t["done"], t["runLast"], t["acceptedBlockers"]) for t in result["tickets"]}
    assert flags == {
        "A": (True, False, False, False, []),
        "B": (False, True, False, False, []),
        "C": (False, False, True, False, []),
        "D": (False, False, False, False, []),
        "E": (False, False, False, False, []),
        "F": (True, False, True, False, []),
    }
    assert all("text" not in t and "Body." not in str(t) for t in result["tickets"])


@pytest.mark.parametrize("how", ["merged in the flow", "status: done", "auto-merged"])
def test_an_accepted_dependency_holds_a_ticket_back_until_the_other_is_done(repo, how):
    repo.ticket("A")
    repo.ticket("B")
    depend(repo, "B", "A")
    _, result = repo.cli("candidates", "--parent", "all")
    assert summary(result) == [("A", None), ("B", "blocked by A (not done; accepted dependency)")]
    b = result["tickets"][1]
    assert (b["blocked"], b["blockedBy"], b["acceptedBlockers"]) == (True, [], ["A"])
    if how == "merged in the flow":
        state = repo.state()
        state.load()
        state.add_launched("A", summary="s", reason="r")
        state.tickets["A"]["status"] = "merged"
        state.save()
    elif how == "status: done":
        repo.ticket("A", status="done")
    else:
        repo.merged.add("A")
    _, result = repo.cli("candidates", "--parent", "all")
    b = result["tickets"][1]
    assert (b["ready"], b["reason"], b["acceptedBlockers"]) == (True, None, [])


def test_a_declared_blocker_is_the_reason_before_an_accepted_one(repo):
    repo.ticket("A")
    repo.ticket("B", blockedBy=["Z"])
    depend(repo, "B", "A")
    _, result = repo.cli("candidates", "--parent", "all")
    b = result["tickets"][1]
    assert (b["reason"], b["blockedBy"], b["acceptedBlockers"]) == ("blocked by Z (no ticket file)", ["Z"], ["A"])


def test_run_last_tickets_come_after_all_others(repo):
    repo.ticket("A", rank=1)
    repo.ticket("B", rank=2)
    repo.ticket("C")
    repo.ticket("D")
    state = repo.state()
    state.run_last = {"A": "2026-12-22T09:00:00Z", "C": "2026-12-22T09:00:00Z"}
    state.save()
    _, result = repo.cli("candidates", "--parent", "all")
    assert result["ready"] == ["B", "D", "A", "C"]
    assert [t["runLast"] for t in result["tickets"]] == [False, False, True, True]
    assert [t.key for t in reading(repo, state=state)] == ["B", "D", "A", "C"]


def test_the_requirements_tickets_of_a_file_flow(repo):
    repo.ticket("A")
    repo.ticket("B", blockedBy=["A"])
    repo.ticket("C", blockedBy=["Z"])
    repo.ticket("D")
    repo.ticket("done", status="done")
    repo.ticket("closed", status="Closed")
    repo.ticket("launched")
    repo.ticket("merged")
    repo.ticket("aborted")
    repo.ticket("skipped")
    repo.ticket("foreign")
    repo.ticket("branch")
    repo.origin_ticket("origin", title="From GitHub")
    repo.runs["foreign"] = "foreign/work"
    repo.branches.append("branch/old-run")
    state = depend(repo, "D", "A")
    for key in ("launched", "merged", "aborted"):
        state.add_launched(key, summary="s", reason="r")
    state.tickets["merged"]["status"] = "merged"
    state.tickets["aborted"]["status"] = "aborted"
    state.skip("skipped", "later")
    state.save()
    repo.git("git", ["fetch", "origin", "main"])
    tickets = {t.key: t for t in reading(repo, state=state)}
    assert {key for key, t in tickets.items() if t.eligible} == {"A", "B", "C", "D", "origin"}
    assert {key for key, t in tickets.items() if t.done} == {"done", "closed", "merged"}
    assert {key: t.blocked_by for key, t in tickets.items() if t.blocked_by} == {"B": ["A"], "C": ["Z"]}
    assert (tickets["origin"].title, tickets["origin"].text) == ("From GitHub", repo.text("From GitHub", {}))
    assert tickets["A"].text == (repo.tmp / "docs" / "tickets" / "A" / "ticket.md").read_text()
    assert len(tickets) == 13


def test_a_named_parent_reads_only_its_own_tickets(repo):
    repo.ticket("EPIC")
    repo.ticket("T-1", parent="EPIC")
    repo.ticket("T-2")
    assert [t.key for t in reading(repo, parent="EPIC")] == ["T-1"]


def test_an_unreadable_ticket_is_not_eligible(repo):
    repo.ticket("T-1")
    (repo.tmp / "docs" / "tickets" / "T-1" / "ticket.md").write_bytes(b"# caf\xe9\n")
    [ticket] = reading(repo)
    assert (ticket.title, ticket.text, ticket.eligible, ticket.done) == ("", "", False, False)
