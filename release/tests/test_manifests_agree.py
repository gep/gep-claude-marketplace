"""Every plugin and its catalog entry agree on version and description; versions are `X.Y.Z`.

The release workflow runs this test before it commits a release.
"""

from marketplace_release.manifests import Manifests
from rl_testkit import REPO


def test_plugins_and_catalog_agree():
    assert Manifests(REPO).problems() == []
