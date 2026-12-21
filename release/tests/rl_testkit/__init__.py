"""Test helpers of the release tooling."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RELEASE = REPO / "release"

__all__ = ["RELEASE", "REPO"]
