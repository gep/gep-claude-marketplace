"""ClaudeMdLimit on a real repository: every CLAUDE.md over 200 lines, in the working tree and in a commit."""

import json
import os
from pathlib import Path

import pytest

from gated_dev.launch_error import LaunchError
from gated_dev.maint.claude_md_limit import ClaudeMdLimit
from gated_dev.maint.maint_error import MaintError
from gd_testkit.maint_repo import MaintRepo

PLACES = ["CLAUDE.md", "apps/web/CLAUDE.md", ".claude/CLAUDE.md"]
MODES = ["working-tree", "commit"]
CONFIG_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "config.json"


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    return MaintRepo(tmp_path)


def lines(count: int) -> str:
    return "".join(f"- line {number}.\n" for number in range(1, count + 1))


def write(repo: MaintRepo, path: str, text: str) -> None:
    file = repo.root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


def link(repo: MaintRepo, path: str, target: str) -> None:
    file = repo.root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(target, file)


def commit(repo: MaintRepo) -> None:
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "change")


def limit(repo: MaintRepo) -> ClaudeMdLimit:
    return ClaudeMdLimit(repo.root, repo.run)


def found(repo: MaintRepo, mode: str) -> list[tuple[str, int]]:
    """What `mode` lists; in commit mode everything is committed first."""
    if mode == "commit":
        commit(repo)
        entries = limit(repo).commit("HEAD")
    else:
        entries = limit(repo).working_tree()
    return [(entry["file"], entry["lines"]) for entry in entries]


# --- the limit --------------------------------------------------------------------


def test_the_limit_is_200_lines():
    assert ClaudeMdLimit.LINES == 200
    assert ClaudeMdLimit.NAME == "CLAUDE.md"
    assert ClaudeMdLimit.REASON == "over-limit"


def test_excess_counts_lines_above_the_limit(repo):
    assert limit(repo).excess(lines(200)) is None
    assert limit(repo).excess(lines(201)) == 201
    assert limit(repo).excess(lines(200) + "no newline") == 201
    assert limit(repo).detail(201) == "201 lines, limit 200"


@pytest.mark.parametrize(
    ("path", "applies"),
    [("CLAUDE.md", True), ("apps/web/CLAUDE.md", True), ("CLAUDE.local.md", False), ("claude.md.txt", False), ("MY-CLAUDE.md", False), ("claude.md", False)],
)
def test_applies_to_the_exact_file_name(repo, path, applies):
    assert limit(repo).applies_to(path) is applies


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("path", PLACES)
def test_200_lines_are_not_listed_and_201_are(repo, path, mode):
    write(repo, path, lines(200))
    assert found(repo, mode) == []
    write(repo, path, lines(201))
    assert found(repo, mode) == [(path, 201)]


@pytest.mark.parametrize("mode", MODES)
def test_a_last_line_without_a_newline_counts(repo, mode):
    write(repo, "CLAUDE.md", lines(200) + "- the 201st line.")
    assert found(repo, mode) == [("CLAUDE.md", 201)]


@pytest.mark.parametrize("mode", MODES)
def test_the_files_are_sorted_by_path(repo, mode):
    for path in PLACES:
        write(repo, path, lines(201))
    assert found(repo, mode) == [(path, 201) for path in sorted(PLACES)]


@pytest.mark.parametrize("mode", MODES)
def test_other_file_names_are_never_listed(repo, mode):
    for path in ("CLAUDE.local.md", "claude.md.txt", "MY-CLAUDE.md", "apps/web/CLAUDE.local.md", "docs/CLAUDE.md.bak"):
        write(repo, path, lines(300))
    assert found(repo, mode) == []


@pytest.mark.parametrize("mode", MODES)
def test_a_file_below_the_tickets_directory_is_listed(repo, mode):
    write(repo, "docs/tickets/PROJ-1/CLAUDE.md", lines(201))
    assert found(repo, mode) == [("docs/tickets/PROJ-1/CLAUDE.md", 201)]


@pytest.mark.parametrize("mode", MODES)
def test_a_directory_with_a_non_ascii_name(repo, mode):
    write(repo, "docs/übersicht/CLAUDE.md", lines(201))
    assert found(repo, mode) == [("docs/übersicht/CLAUDE.md", 201)]


# --- what each mode reads -----------------------------------------------------------


def test_the_working_tree_has_untracked_files_but_not_ignored_ones(repo):
    write(repo, "new/CLAUDE.md", lines(201))
    write(repo, "ignored/CLAUDE.md", lines(201))
    write(repo, ".gitignore", "ignored/\n")
    assert [entry["file"] for entry in limit(repo).working_tree()] == ["new/CLAUDE.md"]


def test_the_working_tree_skips_a_deleted_file(repo):
    write(repo, "CLAUDE.md", lines(201))
    commit(repo)
    (repo.root / "CLAUDE.md").unlink()
    assert limit(repo).working_tree() == []


def test_the_working_tree_lists_an_unmerged_file_once(repo):
    write(repo, "CLAUDE.md", "base\n")
    commit(repo)
    repo.git("checkout", "-q", "-b", "other")
    write(repo, "CLAUDE.md", lines(201))
    commit(repo)
    repo.git("checkout", "-q", "main")
    write(repo, "CLAUDE.md", "main\n")
    commit(repo)
    with pytest.raises(RuntimeError):
        repo.git("merge", "other")
    assert [entry["file"] for entry in limit(repo).working_tree()] == ["CLAUDE.md"]


def test_a_commit_ignores_uncommitted_edits(repo):
    write(repo, "CLAUDE.md", lines(10))
    commit(repo)
    write(repo, "CLAUDE.md", lines(201))
    write(repo, "new/CLAUDE.md", lines(201))
    assert limit(repo).commit("HEAD") == []
    assert [entry["file"] for entry in limit(repo).working_tree()] == ["CLAUDE.md", "new/CLAUDE.md"]


def test_an_earlier_commit_can_be_checked(repo):
    write(repo, "CLAUDE.md", lines(201))
    commit(repo)
    first = repo.git("rev-parse", "HEAD")
    write(repo, "CLAUDE.md", lines(10))
    commit(repo)
    assert limit(repo).commit(first) == [{"file": "CLAUDE.md", "lines": 201}]
    assert limit(repo).commit("HEAD") == []


def test_the_check_writes_nothing(repo):
    write(repo, "CLAUDE.md", lines(201))
    before = repo.git("status", "--porcelain")
    limit(repo).working_tree()
    limit(repo).commit("HEAD")
    assert repo.git("status", "--porcelain") == before


# --- symlinks -----------------------------------------------------------------------


@pytest.mark.parametrize("mode", MODES)
def test_a_symlink_is_measured_by_the_file_it_points_to(repo, mode):
    write(repo, "AGENTS.md", lines(201))
    link(repo, "CLAUDE.md", "AGENTS.md")
    link(repo, "apps/web/CLAUDE.md", "../../AGENTS.md")
    assert found(repo, mode) == [("CLAUDE.md", 201), ("apps/web/CLAUDE.md", 201)]


@pytest.mark.parametrize("mode", MODES)
def test_a_symlink_through_a_symlinked_directory(repo, mode):
    write(repo, "real/deep/AGENTS.md", lines(201))
    link(repo, "shared", "real")
    link(repo, "apps/web/CLAUDE.md", "../../shared/deep/AGENTS.md")
    link(repo, "CLAUDE.md", "./shared/../real/deep/AGENTS.md")
    assert found(repo, mode) == [("CLAUDE.md", 201), ("apps/web/CLAUDE.md", 201)]


@pytest.mark.parametrize("mode", MODES)
def test_dangling_looping_and_outside_links_are_skipped(repo, mode):
    outside = repo.tmp.resolve() / "outside.md"
    outside.write_text(lines(201))
    write(repo, "AGENTS.md", lines(201))
    link(repo, "dangling/CLAUDE.md", "nowhere.md")
    link(repo, "through-a-missing-dir/CLAUDE.md", "nowhere/../../AGENTS.md")
    link(repo, "through-a-file/CLAUDE.md", "../AGENTS.md/")
    link(repo, "self/CLAUDE.md", "CLAUDE.md")
    link(repo, "pair/CLAUDE.md", "other.md")
    link(repo, "pair/other.md", "CLAUDE.md")
    link(repo, "to-a-directory/CLAUDE.md", "..")
    link(repo, "relative-outside/CLAUDE.md", "../../outside.md")
    link(repo, "absolute-outside/CLAUDE.md", str(outside))
    assert found(repo, mode) == []


# --- failures -----------------------------------------------------------------------


def test_an_unknown_ref_raises(repo):
    with pytest.raises(MaintError, match="unknown ref 'no-such-ref'"):
        limit(repo).commit("no-such-ref")


@pytest.mark.parametrize("mode", MODES)
def test_a_file_that_is_not_utf_8_raises_and_is_named(repo, mode):
    (repo.root / "apps").mkdir()
    (repo.root / "apps" / "CLAUDE.md").write_bytes(b"\xff\xfe not utf-8\n")
    with pytest.raises(MaintError, match=r"apps/CLAUDE\.md"):
        found(repo, mode)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
@pytest.mark.parametrize("locked", ["apps/CLAUDE.md", "apps"])
def test_an_unreadable_file_raises_and_is_named(repo, locked):
    write(repo, "apps/CLAUDE.md", lines(10))
    commit(repo)
    path = repo.root / locked
    mode = path.stat().st_mode
    path.chmod(0)
    try:
        with pytest.raises(MaintError, match=r"apps/CLAUDE\.md"):
            limit(repo).working_tree()
    finally:
        path.chmod(mode)


def test_a_directory_that_is_not_a_repository_raises(tmp_path, repo):
    (tmp_path / "plain").mkdir()
    with pytest.raises(LaunchError):
        ClaudeMdLimit(tmp_path / "plain", repo.run).working_tree()


# --- no setting ---------------------------------------------------------------------


def config_keys(value: object) -> list[str]:
    if isinstance(value, dict):
        return [*value, *(key for item in value.values() for key in config_keys(item))]
    if isinstance(value, list):
        return [key for item in value for key in config_keys(item)]
    return []


def test_no_config_key_sets_the_limit():
    config = json.loads(CONFIG_TEMPLATE.read_text(encoding="utf-8"))
    keys = config_keys(config)
    assert keys
    assert [key for key in keys if "limit" in key.lower() or "lines" in key.lower()] == []
    assert list(config["claudeMd"]) == ["enabled", "everyDays", "delivery", "files"]
