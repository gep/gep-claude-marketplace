"""The release plan: which versions and tags a run produces."""

from marketplace_release.bump_level import BumpLevel
from marketplace_release.release_plan import ReleasePlan
from marketplace_release.release_version import ReleaseVersion


def plan(levels: dict[str, BumpLevel], **current: str) -> ReleasePlan:
    return ReleasePlan(
        {name: ReleaseVersion(text) for name, text in current.items()},
        levels,
        ReleaseVersion("1.10.0"),
    )


def test_one_plugin_at_patch_releases_it_and_the_metadata():
    release = plan({"alpha": BumpLevel.PATCH, "beta": BumpLevel.NONE}, alpha="1.0.0", beta="2.0.0")
    assert release.versions() == {"alpha": ReleaseVersion("1.0.1")}
    assert release.metadata_version() == ReleaseVersion("1.10.1")
    assert not release.is_empty()


def test_the_metadata_takes_the_highest_level():
    release = plan({"alpha": BumpLevel.PATCH, "beta": BumpLevel.MINOR}, alpha="1.0.0", beta="2.0.0")
    assert release.versions() == {"alpha": ReleaseVersion("1.0.1"), "beta": ReleaseVersion("2.1.0")}
    assert release.metadata_version() == ReleaseVersion("1.11.0")


def test_nothing_to_release_is_empty_without_metadata():
    release = plan({"alpha": BumpLevel.NONE, "beta": BumpLevel.NONE}, alpha="1.0.0", beta="2.0.0")
    assert release.is_empty()
    assert release.versions() == {}
    assert release.metadata_version() is None
    assert release.tags() == []


def test_a_plugin_without_a_level_is_not_released():
    release = plan({"alpha": BumpLevel.PATCH}, alpha="1.0.0", beta="2.0.0")
    assert list(release.versions()) == ["alpha"]


def test_major_bumps_the_first_number():
    release = plan({"alpha": BumpLevel.MAJOR}, alpha="3.1.0")
    assert release.versions() == {"alpha": ReleaseVersion("4.0.0")}
    assert release.metadata_version() == ReleaseVersion("2.0.0")


def test_message_and_tags_are_sorted_by_plugin_name():
    release = plan({"beta": BumpLevel.MINOR, "alpha": BumpLevel.PATCH}, alpha="1.0.0", beta="2.0.0")
    assert release.commit_message() == "chore(release): alpha v1.0.1, beta v2.1.0\n\nmarketplace 1.11.0\n"
    assert release.tags() == ["alpha/v1.0.1", "beta/v2.1.0"]


def test_as_json_describes_the_release():
    release = plan({"alpha": BumpLevel.PATCH}, alpha="1.0.0")
    assert release.as_json() == {
        "plugins": {"alpha": {"from": "1.0.0", "to": "1.0.1", "level": "patch"}},
        "metadata": {"from": "1.10.0", "to": "1.10.1"},
        "tags": ["alpha/v1.0.1"],
        "commit_message": "chore(release): alpha v1.0.1\n\nmarketplace 1.10.1\n",
    }


def test_as_json_of_an_empty_plan():
    release = plan({"alpha": BumpLevel.NONE}, alpha="1.0.0")
    assert release.as_json() == {"plugins": {}, "metadata": None, "tags": [], "commit_message": None}
