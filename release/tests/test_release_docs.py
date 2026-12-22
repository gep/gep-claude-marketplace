"""The repo docs describe the release workflow and no longer tell anyone to bump versions by hand."""

import re

from rl_testkit import REPO

CLAUDE_MD = (REPO / "CLAUDE.md").read_text(encoding="utf-8")
README = (REPO / "README.md").read_text(encoding="utf-8")
BINDING = re.compile(r"^## Versions \(binding\)\n.*?(?=^## )", re.MULTILINE | re.DOTALL)
BUMPS_A_VERSION = re.compile(r"(?i)\bbump\w*\b.*\bversion")


def test_claude_md_has_the_versions_section():
    assert "## Versions (binding)" in CLAUDE_MD
    assert "release:none" in CLAUDE_MD
    assert "release/release.py" in CLAUDE_MD


def test_claude_md_no_longer_tells_to_bump_by_hand():
    assert "bump its `version`" not in CLAUDE_MD
    assert "bump `metadata.version`" not in CLAUDE_MD
    outside = BINDING.sub("", CLAUDE_MD)
    assert not re.search(r"(?i)\bbump\b", outside)


def test_readme_has_the_releases_section():
    for needle in ("## Releases", "release:major", "release:minor", "release:patch", "release:none", "GITHUB_TOKEN", "contents: write", "create-github-app-token"):
        assert needle in README, needle
    assert "Keep the plugin and marketplace versions" not in README


def test_plugin_docs_do_not_tell_to_bump_versions():
    files = [*REPO.glob("plugins/*/README.md"), *REPO.glob("plugins/*/skills/**/*.md"), *REPO.glob("plugins/*/agents/*.md"), *REPO.glob("plugins/*/docs/**/*.md")]
    assert files
    offenders = [f"{f.relative_to(REPO)}:{n}" for f in files for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if BUMPS_A_VERSION.search(line)]
    assert offenders == []
