"""Every relative link and anchor of the plugin's Markdown resolves; the history of the README is in docs/history.md."""

import re

import pytest

from gd_testkit import GD, HISTORY
from gd_testkit.markdown_links import MarkdownLinks

README = GD / "README.md"
DOCS = [README, *sorted(GD.glob("docs/**/*.md")), *sorted(GD.glob("skills/**/*.md")), *sorted(GD.glob("agents/*.md"))]
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def test_the_checked_files_include_the_history():
    assert HISTORY in DOCS


@pytest.mark.parametrize("path", DOCS, ids=lambda path: str(path.relative_to(GD)))
def test_every_relative_link_resolves(path):
    assert MarkdownLinks(path).broken() == []


def test_the_readme_links_to_the_history():
    assert "docs/history.md" in MarkdownLinks(README).targets()


def test_the_readme_holds_no_history_section():
    headings = re.findall(rf"^### .+\([^)\n]*\b(?:{MONTHS}) 2026\)$", README.read_text(encoding="utf-8"), re.MULTILINE)
    assert headings == []


def test_the_checker_finds_missing_files_and_anchors(tmp_path):
    (tmp_path / "other.md").write_text("# Other\n\n## CLAUDE.md review\n")
    page = tmp_path / "page.md"
    page.write_text(
        "# Page\n\n## Repeat\n\n## Repeat\n\n"
        "[file](other.md) [anchor](other.md#claudemd-review) [own](#repeat) [second](#repeat-1) [third](#repeat-2)\n"
        "[gone](missing.md) [no anchor](other.md#claude-md-review) [web](https://example.com/missing.md)\n"
        "`[code](nowhere.md)`, `code over\ntwo lines` and [`named` link](gone.md)\n\n"
        "```text\n[fenced](nowhere.md)\n## Fenced\n```\n\n"
        "[heading in a fence](#fenced)\n"
    )

    assert MarkdownLinks(page).broken() == ["#repeat-2", "missing.md", "other.md#claude-md-review", "gone.md", "#fenced"]
