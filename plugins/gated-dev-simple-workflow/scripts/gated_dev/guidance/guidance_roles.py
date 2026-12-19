"""The guidance roles and the stage agents that use them."""

from pathlib import Path
from typing import ClassVar


class GuidanceRoles:
    """The guidance file of one stage agent: which role it reads and where that file is."""

    ROLES = ("spec", "design", "plan", "dev", "review")
    TIERS = ("godzilla", "workhorse", "pawn")
    DIRECTORY = "guidance"
    AGENTS: ClassVar[dict[str, str]] = {
        "ticket-spec": "spec",
        "ticket-designer": "design",
        "ticket-planner": "plan",
        "ticket-dev-godzilla": "dev",
        "ticket-dev-workhorse": "dev",
        "ticket-dev-pawn": "dev",
        "ticket-reviewer": "review",
    }

    def __init__(self, agent: str) -> None:
        name = agent.rsplit(":", 1)[-1]
        if name not in self.AGENTS:
            raise ValueError(f"unknown stage agent: {agent}")
        self.agent = name

    @property
    def role(self) -> str:
        return self.AGENTS[self.agent]

    def file(self, worktree: str | Path, workflow_dir: str) -> Path:
        """`<worktree>/<workflow_dir>/guidance/<role>.md`."""
        return Path(worktree) / workflow_dir / self.DIRECTORY / f"{self.role}.md"
