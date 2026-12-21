"""ReleaseVersion parses X.Y.Z, bumps it by a level and orders versions numerically."""

import pytest

from marketplace_release.bump_level import BumpLevel
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_version import ReleaseVersion


def test_parse_and_format():
    version = ReleaseVersion("1.10.3")
    assert version.parts() == (1, 10, 3)
    assert str(version) == "1.10.3"


@pytest.mark.parametrize(
    "text",
    ["", "1", "1.2", "1.2.3.4", "v1.2.3", "1.2.3-rc1", "1.2.x", "1.2.3 ", "-1.2.3", "01.2.3x"],
)
def test_invalid_inputs_raise(text):
    with pytest.raises(ReleaseError):
        ReleaseVersion(text)


@pytest.mark.parametrize(
    ("start", "level", "expected"),
    [
        ("1.0.0", BumpLevel.PATCH, "1.0.1"),
        ("1.9.0", BumpLevel.MINOR, "1.10.0"),
        ("3.1.0", BumpLevel.MAJOR, "4.0.0"),
        ("1.2.3", BumpLevel.MINOR, "1.3.0"),
        ("1.2.3", BumpLevel.MAJOR, "2.0.0"),
        ("1.2.3", BumpLevel.NONE, "1.2.3"),
    ],
)
def test_bumped(start, level, expected):
    assert ReleaseVersion(start).bumped(level) == ReleaseVersion(expected)
    assert str(ReleaseVersion(start).bumped(level)) == expected


def test_bumped_leaves_the_original_alone():
    version = ReleaseVersion("1.2.3")
    version.bumped(BumpLevel.MAJOR)
    assert str(version) == "1.2.3"


def test_ordering_is_numeric_not_textual():
    assert ReleaseVersion("1.9.0") < ReleaseVersion("1.10.0")
    assert ReleaseVersion("2.0.0") > ReleaseVersion("1.99.99")
    assert ReleaseVersion("1.2.3") <= ReleaseVersion("1.2.3")
    shuffled = [ReleaseVersion("1.10.0"), ReleaseVersion("1.9.0"), ReleaseVersion("1.2.0")]
    assert [str(v) for v in sorted(shuffled)] == ["1.2.0", "1.9.0", "1.10.0"]


def test_equality_and_hash():
    assert ReleaseVersion("1.2.3") == ReleaseVersion("1.2.3")
    assert ReleaseVersion("1.2.3") != ReleaseVersion("1.2.4")
    assert len({ReleaseVersion("1.2.3"), ReleaseVersion("1.2.3")}) == 1


def test_levels_are_ordered_so_max_picks_the_highest():
    assert max([BumpLevel.PATCH, BumpLevel.MAJOR, BumpLevel.MINOR]) == BumpLevel.MAJOR
    assert BumpLevel.NONE < BumpLevel.PATCH < BumpLevel.MINOR < BumpLevel.MAJOR
