"""The hygiene check over every tracked file of this plugin.

This file is scanned as well, so an offender is assembled at run time.
"""

import os
from pathlib import Path

import pytest

from gated_dev.hygiene.allow_list_file import AllowListFile
from gd_testkit.git_repo import GitRepo
from gd_testkit.offenders import Offenders
from gd_testkit.tracked_files import TrackedFiles
from gd_testkit.tree_check import TreeCheck

PLUGIN = Path(__file__).resolve().parents[1]
ROOT = PLUGIN.parents[1]
NAME = PLUGIN.name
CHECK = TreeCheck(ROOT, AllowListFile())
OFFENDERS = Offenders(CHECK.allow)
ELSEWHERE = "docs/elsewhere.md"


def test_the_plugin_holds_nothing_the_list_does_not_allow():
    files = CHECK.files.in_plugin(NAME)
    assert len(files) > 100
    lines = CHECK.lines(files)
    if lines:
        pytest.fail("\n".join(lines), pytrace=False)


def test_each_rule_reports_one_line_with_the_file_line_text_and_rule():
    offenders = OFFENDERS.by_rule()
    text = "".join(f"clean\nsee {offender} here\n" for offender in offenders.values())
    assert CHECK.lines_of(ELSEWHERE, text) == [
        f"{ELSEWHERE}:{number}: {offender} [{rule}]"
        for number, (rule, offender) in zip(range(2, 14, 2), offenders.items(), strict=True)
    ]


def test_one_run_reports_the_findings_of_every_file(tmp_path):
    offenders = OFFENDERS.by_rule()
    (tmp_path / "one.md").write_text(offenders["ticket-key"] + "\n", encoding="utf-8")
    (tmp_path / "two.md").write_text("\n" + offenders["email"] + "\n", encoding="utf-8")
    assert TreeCheck(tmp_path, AllowListFile()).lines(["one.md", "two.md"]) == [
        f"one.md:1: {offenders['ticket-key']} [ticket-key]",
        f"two.md:2: {offenders['email']} [email]",
    ]


@pytest.mark.parametrize("file", ["README.md", ".claude-plugin/plugin.json"])
@pytest.mark.parametrize("kind", ["prefix", "host", "owner", "repository", "server"])
def test_a_new_name_in_a_shipped_file_is_one_finding(file, kind):
    name = f"plugins/{NAME}/{file}"
    assert name in CHECK.files.in_plugin(NAME)
    offender = OFFENDERS.unlisted()[kind]
    lines = CHECK.lines_of(name, f"{CHECK.files.text(name)}\n{offender}\n")
    assert len(lines) == 1, lines
    assert offender in lines[0]


def test_an_exemption_holds_in_its_file_only():
    assert CHECK.allow.exemptions
    for entry in CHECK.allow.exemptions:
        finding = f": {entry['text']} [{entry['rule']}]"
        assert not any(line.endswith(finding) for line in CHECK.lines_of(entry["file"], entry["text"])), entry
        assert any(line.endswith(finding) for line in CHECK.lines_of(ELSEWHERE, entry["text"])), entry


def test_the_entries_of_the_list_file_are_reported_anywhere_else():
    list_file = AllowListFile().path.relative_to(ROOT).as_posix()
    name = CHECK.allow.providers[0]
    assert CHECK.lines_of(list_file, name) == []
    assert CHECK.lines_of(ELSEWHERE, name) == [f"{ELSEWHERE}:1: {name} [provider]"]


def test_only_tracked_files_are_listed_whatever_git_variables_say(tmp_path, monkeypatch):
    repo = GitRepo.init_repo(tmp_path / "repo")
    (repo / "untracked.md").write_text("new\n", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    assert TrackedFiles(repo).all() == ["README.md"]


def test_a_git_failure_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    with pytest.raises(RuntimeError, match="ls-files"):
        TrackedFiles(tmp_path).all()


def test_text_skips_binary_files_and_reads_what_it_can(tmp_path):
    (tmp_path / "binary.bin").write_bytes(b"a\0b")
    (tmp_path / "latin.txt").write_bytes(b"caf\xe9 here")
    os.symlink("missing/target", tmp_path / "link")
    (tmp_path / "directory").mkdir()
    files = TrackedFiles(tmp_path)
    assert files.text("binary.bin") is None
    assert files.text("latin.txt") == "caf\ufffd here"
    assert files.text("link") == "missing/target"
    assert files.text("directory") is None
    assert files.text("missing") is None
