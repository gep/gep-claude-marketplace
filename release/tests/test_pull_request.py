"""The bump level of a pull request: labels first, then the title prefix."""

import pytest

from marketplace_release.bump_level import BumpLevel
from marketplace_release.pull_request import PullRequest


def level(title: str, *labels: str) -> BumpLevel:
    return PullRequest(1, title, labels).level()


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("feat: x", BumpLevel.MINOR),
        ("feat(flow): x", BumpLevel.MINOR),
        ("fix: x", BumpLevel.PATCH),
        ("docs: x", BumpLevel.PATCH),
        ("chore: x", BumpLevel.PATCH),
        ("refactor: x", BumpLevel.PATCH),
        ("feat!: x", BumpLevel.MAJOR),
        ("fix(scope)!: x", BumpLevel.MAJOR),
        ("PROJ-1: something", BumpLevel.PATCH),
        ("Merge pull request #3 from a/b", BumpLevel.PATCH),
        ("", BumpLevel.PATCH),
    ],
)
def test_the_title_prefix_decides_without_a_label(title, expected):
    assert level(title) == expected


@pytest.mark.parametrize(
    ("title", "label", "expected"),
    [
        ("feat!: x", "release:patch", BumpLevel.PATCH),
        ("docs: x", "release:major", BumpLevel.MAJOR),
        ("docs: x", "release:minor", BumpLevel.MINOR),
        ("feat: x", "release:none", BumpLevel.NONE),
    ],
)
def test_a_release_label_beats_the_title(title, label, expected):
    assert level(title, label) == expected


def test_several_release_labels_give_the_highest():
    assert level("fix: x", "release:none", "release:minor", "release:patch") == BumpLevel.MINOR
    assert level("fix: x", "release:patch", "release:major") == BumpLevel.MAJOR


def test_a_release_none_label_with_a_stronger_one_does_not_win():
    assert level("fix: x", "release:none", "release:patch") == BumpLevel.PATCH


def test_unrelated_labels_are_ignored():
    assert level("feat: x", "bug", "release", "release:huge") == BumpLevel.MINOR


def test_the_number_may_be_missing():
    assert PullRequest(None, "feat: x", ()).level() == BumpLevel.MINOR
