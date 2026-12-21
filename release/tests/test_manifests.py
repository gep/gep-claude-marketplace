"""Reading, checking and rewriting the manifests."""

import difflib
import os

import pytest

from marketplace_release.bump_level import BumpLevel
from marketplace_release.manifests import Manifests
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_version import ReleaseVersion
from rl_testkit.manifest_copy import ManifestCopy

CATALOG = ".claude-plugin/marketplace.json"
GUARD = "plugins/destructive-guard/.claude-plugin/plugin.json"
FLOW = "plugins/gated-dev-simple-workflow/.claude-plugin/plugin.json"


@pytest.fixture
def copy(tmp_path):
    return ManifestCopy(tmp_path)


def snapshot(copy):
    return {path: copy.text(path) for path in (CATALOG, GUARD, FLOW)}


def test_the_plugins_are_listed_sorted(copy):
    assert Manifests(copy.root).plugins() == ["destructive-guard", "gated-dev-simple-workflow"]


def test_versions_are_read(copy):
    manifests = Manifests(copy.root)
    assert manifests.version("destructive-guard") == ReleaseVersion(copy.data(GUARD)["version"])
    assert manifests.metadata_version() == ReleaseVersion(copy.data(CATALOG)["metadata"]["version"])


def test_the_real_files_have_no_problems(copy):
    assert Manifests(copy.root).problems() == []


def test_writing_nothing_changes_nothing(copy):
    before = snapshot(copy)
    mtimes = {path: os.stat(copy.root / path).st_mtime_ns for path in before}
    assert Manifests(copy.root).apply({}, None) == []
    assert snapshot(copy) == before
    assert {path: os.stat(copy.root / path).st_mtime_ns for path in before} == mtimes


def test_applying_the_current_versions_changes_nothing(copy):
    manifests = Manifests(copy.root)
    before = snapshot(copy)
    current = {name: manifests.version(name) for name in manifests.plugins()}
    assert manifests.apply(current, manifests.metadata_version()) == []
    assert snapshot(copy) == before


def test_the_real_files_round_trip_byte_for_byte(copy):
    """Rewriting a changed value only must leave every other byte alone."""
    manifests = Manifests(copy.root)
    before = snapshot(copy)
    manifests.apply({"destructive-guard": manifests.version("destructive-guard").bumped(BumpLevel.PATCH)}, None)
    assert copy.text(FLOW) == before[FLOW]


def test_apply_changes_only_the_named_versions(copy):
    manifests = Manifests(copy.root)
    before = snapshot(copy)
    old_data = {path: copy.data(path) for path in before}
    new_plugin = manifests.version("destructive-guard").bumped(BumpLevel.MINOR)
    new_metadata = manifests.metadata_version().bumped(BumpLevel.MINOR)

    changed = manifests.apply({"destructive-guard": new_plugin}, new_metadata)

    assert changed == sorted([CATALOG, GUARD])
    assert copy.text(FLOW) == before[FLOW]

    guard = copy.data(GUARD)
    assert guard["version"] == str(new_plugin)
    assert {key: value for key, value in guard.items() if key != "version"} == {
        key: value for key, value in old_data[GUARD].items() if key != "version"
    }

    catalog = copy.data(CATALOG)
    assert catalog["metadata"]["version"] == str(new_metadata)
    entries = {entry["name"]: entry for entry in catalog["plugins"]}
    assert entries["destructive-guard"]["version"] == str(new_plugin)
    assert entries["gated-dev-simple-workflow"] == {
        entry["name"]: entry for entry in old_data[CATALOG]["plugins"]
    }["gated-dev-simple-workflow"]

    for path in (CATALOG, GUARD):
        diff = [
            line
            for line in difflib.unified_diff(before[path].splitlines(), copy.text(path).splitlines(), lineterm="", n=0)
            if line[:1] in "+-" and line[:3] not in ("+++", "---")
        ]
        assert diff
        assert all('"version"' in line for line in diff), diff


def test_the_metadata_alone_may_move(copy):
    manifests = Manifests(copy.root)
    assert manifests.apply({}, manifests.metadata_version().bumped(BumpLevel.PATCH)) == [CATALOG]


def test_a_plugin_without_a_catalog_entry_cannot_be_applied(copy):
    copy.edit(CATALOG, lambda data: data["plugins"].pop(0))
    with pytest.raises(ReleaseError):
        Manifests(copy.root).apply({"destructive-guard": ReleaseVersion("9.0.0")}, None)


def test_json_that_does_not_parse_is_a_problem(copy):
    copy.write(GUARD, "{ not json")
    problems = Manifests(copy.root).problems()
    assert len(problems) == 1
    assert "plugin.json" in problems[0]


def test_a_broken_catalog_is_a_problem(copy):
    copy.write(CATALOG, "[")
    assert any("marketplace.json" in problem for problem in Manifests(copy.root).problems())


def test_a_plugin_without_a_catalog_entry_is_a_problem(copy):
    copy.edit(CATALOG, lambda data: data["plugins"].pop(0))
    problems = Manifests(copy.root).problems()
    assert any("destructive-guard" in problem and "no entry" in problem for problem in problems)


def test_a_version_that_differs_is_a_problem(copy):
    copy.edit(GUARD, lambda data: data.update(version="9.9.9"))
    problems = Manifests(copy.root).problems()
    assert any("destructive-guard" in problem and "version differs" in problem for problem in problems)


def test_a_description_that_differs_is_a_problem(copy):
    copy.edit(FLOW, lambda data: data.update(description="other"))
    problems = Manifests(copy.root).problems()
    assert any("gated-dev-simple-workflow" in problem and "description differs" in problem for problem in problems)


@pytest.mark.parametrize("bad", ["1.2", "v1.2.3", "1.2.3-rc1", 3, None])
def test_a_version_that_is_not_x_y_z_is_a_problem(copy, bad):
    copy.edit(GUARD, lambda data: data.update(version=bad))
    problems = Manifests(copy.root).problems()
    assert any("is not X.Y.Z" in problem for problem in problems)


def test_a_bad_metadata_version_is_a_problem(copy):
    copy.edit(CATALOG, lambda data: data["metadata"].update(version="x"))
    assert any("metadata.version" in problem for problem in Manifests(copy.root).problems())
