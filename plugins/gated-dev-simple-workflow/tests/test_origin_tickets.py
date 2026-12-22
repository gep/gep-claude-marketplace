"""`OriginTickets`: the ticket files of `origin/<base>` as last fetched, with real git repositories.

The tickets are pushed from a second clone, as a pull request merged on GitHub would add them.
"""

import json

import pytest

from gated_dev.launch.origin_tickets import OriginTickets
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gd_testkit.git_repo import GitRepo


@pytest.fixture(autouse=True)
def git_env(tmp_path, monkeypatch):
    for name, value in GitRepo.git_env(tmp_path / "home").items():
        monkeypatch.setenv(name, value)


@pytest.fixture
def root(tmp_path):
    return GitRepo.init_repo(tmp_path / "repo", origin=tmp_path / "origin.git")


def push(root, files: dict[str, str], *, branch: str = "main") -> None:
    """Commits `files` in a second clone and pushes them to `branch` of origin."""
    clone = root.parent / "clone"
    if not clone.exists():
        GitRepo.git(root.parent, "clone", "-q", str(root.parent / "origin.git"), str(clone))
    for path, text in files.items():
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_text(text)
    GitRepo.git(clone, "add", "-A")
    GitRepo.git(clone, "commit", "-q", "-m", "tickets")
    GitRepo.git(clone, "push", "-q", "origin", f"HEAD:{branch}")


def origin_tickets(root, **config) -> OriginTickets:
    target = root / TicketProject.CONFIG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config))
    project = TicketProject(root)
    return OriginTickets(project, project.read_config())


def snapshot(root) -> tuple:
    """HEAD, the status with untracked files and every file of the main checkout."""
    files = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}
    return GitRepo.git(root, "rev-parse", "HEAD"), GitRepo.git(root, "status", "--porcelain", "-uall"), files


def test_a_ticket_pushed_to_origin_is_seen_only_after_a_fetch(root):
    push(root, {"docs/tickets/T-1/ticket.md": "# First\n"})
    tickets = origin_tickets(root)
    before = snapshot(root)
    assert tickets.ref == "origin/main"
    assert (tickets.keys(), tickets.read("T-1")) == ([], None)
    tickets.fetch()
    assert tickets.keys() == ["T-1"]
    assert tickets.read("T-1") == "# First\n"
    assert tickets.read("T-2") is None
    assert tickets.location("T-1") == "origin/main:docs/tickets/T-1/ticket.md"
    assert snapshot(root) == before


def test_config_base_branch_is_the_branch_that_is_read(root):
    push(root, {"docs/tickets/T-1/ticket.md": "# On dev\n"}, branch="dev")
    tickets = origin_tickets(root, baseBranch="dev")
    tickets.fetch()
    assert (tickets.ref, tickets.keys(), tickets.read("T-1")) == ("origin/dev", ["T-1"], "# On dev\n")
    main = origin_tickets(root)
    main.fetch()
    assert main.keys() == []


@pytest.mark.parametrize("written", ["docs/tickets/", "./docs/tickets"])
def test_tickets_dir_is_normalised_before_it_is_a_git_path(root, written):
    push(root, {"docs/tickets/T-1/ticket.md": "# T\n"})
    tickets = origin_tickets(root, ticketsDir=written)
    tickets.fetch()
    assert tickets.keys() == ["T-1"]
    assert tickets.location("T-1") == "origin/main:docs/tickets/T-1/ticket.md"
    assert tickets.read("T-1") == "# T\n"


def test_only_ticket_files_of_safe_matching_keys_are_listed(root):
    push(
        root,
        {
            "docs/tickets/PROJ-10/ticket.md": "# T\n",
            "docs/tickets/PROJ-2/ticket.md": "# T\n",
            "docs/tickets/-PROJ-3/ticket.md": "# unsafe\n",
            "docs/tickets/PROJ 4/ticket.md": "# unsafe\n",
            "docs/tickets/PROJ..5/ticket.md": "# unsafe\n",
            "docs/tickets/notes/ticket.md": "# not the pattern\n",
            "docs/tickets/PROJ-6/sub/ticket.md": "# nested\n",
            "docs/tickets/PROJ-7/notes.md": "# no ticket file\n",
            "docs/tickets/PROJ-8.ticket.md": "# a file, not a directory\n",
            "docs/tickets/ticket.md": "# no key\n",
            "docs/other/PROJ-9/ticket.md": "# elsewhere\n",
        },
    )
    tickets = origin_tickets(root, keyPattern="PROJ")
    tickets.fetch()
    assert tickets.keys() == ["PROJ-10", "PROJ-2"]


def test_without_an_origin_remote_there_is_nothing_and_fetch_is_silent(tmp_path):
    local = GitRepo.init_repo(tmp_path / "local")
    tickets = origin_tickets(local)
    tickets.fetch()
    assert (tickets.ref, tickets.keys(), tickets.read("T-1")) == ("origin/main", [], None)


def test_an_unknown_base_makes_fetch_raise_and_holds_nothing(root):
    tickets = origin_tickets(root, baseBranch="gone")
    with pytest.raises(LaunchError, match="gone"):
        tickets.fetch()
    assert (tickets.keys(), tickets.read("T-1")) == ([], None)
