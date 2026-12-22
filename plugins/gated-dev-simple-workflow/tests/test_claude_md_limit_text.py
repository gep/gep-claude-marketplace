"""The 200-line limit of a CLAUDE.md in the retrospective agent."""

from gd_testkit import GD

AGENT = GD / "agents" / "ticket-retrospective.md"


def test_the_notes_for_the_claude_md_review_name_the_limit():
    lines = AGENT.read_text(encoding="utf-8").splitlines()
    bullets = [line for line in lines if line.startswith("- `## Notes for the CLAUDE.md review`")]
    assert len(bullets) == 1
    assert "200-line limit" in bullets[0]
