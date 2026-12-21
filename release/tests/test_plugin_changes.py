"""Changed files to touched plugins."""

import pytest

from marketplace_release.plugin_changes import PluginChanges

PLUGINS = ["alpha", "beta"]


def touched(*files: str, plugins=PLUGINS) -> set[str]:
    return PluginChanges(files, plugins).touched()


def test_a_file_under_a_plugin_touches_only_it():
    assert touched("plugins/alpha/skills/x/SKILL.md") == {"alpha"}


def test_the_real_plugin_names():
    files = ["plugins/destructive-guard/hooks/gate.sh"]
    plugins = ["destructive-guard", "gated-dev-simple-workflow"]
    assert touched(*files, plugins=plugins) == {"destructive-guard"}


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "CLAUDE.md",
        ".github/workflows/test.yml",
        "docs/tickets/PROJ-1/plan.md",
        "release/release.py",
        ".claude-plugin/marketplace.json",
    ],
)
def test_files_outside_the_plugins_touch_none(path):
    assert touched(path) == set()


def test_both_plugins():
    assert touched("plugins/alpha/a.md", "plugins/beta/.claude-plugin/plugin.json") == {"alpha", "beta"}


def test_a_name_that_only_starts_like_a_plugin_does_not_touch_it():
    assert touched("plugins/alpha-extra/x") == set()


def test_no_files_touch_nothing():
    assert touched() == set()
