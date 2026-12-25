"""The hygiene check over every tracked file of this plugin.

This file is scanned as well, so an offender is assembled at run time.
"""

from pathlib import Path

import pytest

from dg_testkit.hygiene.allow_list_file import AllowListFile
from dg_testkit.offenders import Offenders
from dg_testkit.tree_check import TreeCheck

PLUGIN = Path(__file__).resolve().parents[1]
ROOT = PLUGIN.parents[1]
NAME = PLUGIN.name
CHECK = TreeCheck(ROOT, AllowListFile())
OFFENDERS = Offenders(CHECK.allow)
ELSEWHERE = "docs/elsewhere.md"


def test_the_plugin_holds_nothing_the_list_does_not_allow():
    files = CHECK.files.in_plugin(NAME)
    assert len(files) > 50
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
