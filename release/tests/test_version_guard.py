"""The PR version guard on real temporary repositories."""

import pytest

from marketplace_release.version_guard import VersionGuard
from rl_testkit.release_repo import ReleaseRepo

ALPHA_JSON = "plugins/alpha/.claude-plugin/plugin.json"
CATALOG = ".claude-plugin/marketplace.json"


@pytest.fixture
def repo(tmp_path):
    repo = ReleaseRepo(tmp_path / "work")
    repo.git("checkout", "-q", "-b", "feature")
    return repo


def guard(repo, actor="octocat"):
    return VersionGuard(repo.runner(), "main", "HEAD", actor)


def change_plugin_json(repo, key, value):
    data = repo.read_json(ALPHA_JSON)
    data[key] = value
    repo.commit({ALPHA_JSON: repo.dump(data)}, f"change {key}")


def change_catalog(repo, change):
    catalog = repo.read_json(CATALOG)
    change(catalog)
    repo.commit({CATALOG: repo.dump(catalog)}, "change catalog")


def test_a_branch_without_version_changes_passes(repo):
    repo.commit({"README.md": "# changed\n"}, "docs: readme")
    assert guard(repo).violations() == []


def test_a_changed_plugin_json_version_fails(repo):
    change_plugin_json(repo, "version", "1.0.1")
    found = guard(repo).violations()
    assert len(found) == 1
    assert ALPHA_JSON in found[0] and "version" in found[0]
    message = guard(repo).message()
    for label in ("release:major", "release:minor", "release:patch", "release:none"):
        assert label in message


def test_a_changed_catalog_entry_version_fails(repo):
    change_catalog(repo, lambda catalog: catalog["plugins"][1].update(version="2.0.0"))
    found = guard(repo).violations()
    assert len(found) == 1
    assert CATALOG in found[0] and "plugins[beta].version" in found[0]


def test_a_changed_metadata_version_fails(repo):
    change_catalog(repo, lambda catalog: catalog["metadata"].update(version="1.5.0"))
    found = guard(repo).violations()
    assert len(found) == 1
    assert "metadata.version" in found[0]


def test_a_description_change_passes(repo):
    change_plugin_json(repo, "description", "Another description.")
    change_catalog(repo, lambda catalog: catalog["plugins"][0].update(description="Another description."))
    assert guard(repo).violations() == []


def test_reformatting_a_manifest_passes(repo):
    data = repo.read_json(ALPHA_JSON)
    repo.commit({ALPHA_JSON: repo.dump(data).replace("  ", "    ")}, "reformat")
    assert guard(repo).violations() == []


def test_the_release_bot_always_passes(repo):
    change_plugin_json(repo, "version", "1.0.1")
    change_catalog(repo, lambda catalog: catalog["metadata"].update(version="1.0.1"))
    assert guard(repo, actor=VersionGuard.BOT).violations() == []


def test_a_new_plugin_may_bring_its_first_version(repo):
    repo.commit(
        {
            "plugins/gamma/.claude-plugin/plugin.json": repo.dump(
                {"name": "gamma", "version": "0.1.0", "description": "New."}
            )
        },
        "feat: gamma",
    )
    change_catalog(
        repo,
        lambda catalog: catalog["plugins"].append(
            {"name": "gamma", "source": "./plugins/gamma", "version": "0.1.0", "description": "New."}
        ),
    )
    assert guard(repo).violations() == []


def test_a_manifest_that_does_not_parse_at_head_fails(repo):
    repo.commit({ALPHA_JSON: "{ not json\n"}, "break")
    found = guard(repo).violations()
    assert len(found) == 1 and ALPHA_JSON in found[0]


def test_main_moving_on_does_not_fail_a_pr_that_left_versions_alone(repo):
    repo.commit({"README.md": "# pr\n"}, "docs: pr")
    repo.git("checkout", "-q", "main")
    repo.set_version("alpha", "1.0.1", "chore(release): alpha v1.0.1")
    repo.git("checkout", "-q", "feature")
    assert guard(repo).violations() == []


def test_a_pr_that_merged_main_in_with_a_release_passes(repo):
    repo.commit({"README.md": "# pr\n"}, "docs: pr")
    repo.git("checkout", "-q", "main")
    repo.set_version("alpha", "1.0.1", "chore(release): alpha v1.0.1")
    repo.git("checkout", "-q", "feature")
    repo.git("merge", "-q", "--no-edit", "main")
    assert guard(repo).violations() == []
