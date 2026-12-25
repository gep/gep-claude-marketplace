"""The hygiene check over every tracked file outside the plugin directories.

The repository root has no tests of its own, so they live here, with this plugin's list. This file is scanned as well.
"""

from pathlib import Path

import pytest

from gated_dev.hygiene.allow_list_file import AllowListFile
from gd_testkit.offenders import Offenders
from gd_testkit.tree_check import TreeCheck

ROOT = Path(__file__).resolve().parents[3]
CHECK = TreeCheck(ROOT, AllowListFile())


def test_the_repository_level_holds_nothing_the_list_does_not_allow():
    files = CHECK.files.repo_level()
    assert {"CLAUDE.md", "README.md", ".github/workflows/test.yml", "release/release.py"} <= set(files)
    lines = CHECK.lines(files)
    if lines:
        pytest.fail("\n".join(lines), pytrace=False)


@pytest.mark.parametrize("kind", ["prefix", "host", "owner", "repository", "server"])
def test_a_new_name_in_a_repository_level_file_is_one_finding(kind):
    offender = Offenders(CHECK.allow).unlisted()[kind]
    lines = CHECK.lines_of("CLAUDE.md", f"{CHECK.files.text('CLAUDE.md')}\n{offender}\n")
    assert len(lines) == 1, lines
    assert offender in lines[0]


def test_every_tracked_file_belongs_to_exactly_one_tree_test():
    files = CHECK.files
    scanned = files.repo_level() + [file for name in files.plugins() for file in files.in_plugin(name)]
    assert sorted(scanned) == sorted(files.all())
