"""Test helpers of gated-dev-simple-workflow."""

from pathlib import Path

GD = Path(__file__).resolve().parents[2]
HISTORY = GD / "docs" / "history.md"

__all__ = ["GD", "HISTORY"]
