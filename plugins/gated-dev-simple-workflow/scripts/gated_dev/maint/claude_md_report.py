"""The report the CLAUDE.md review writes: its layout, the missing sections and the PR body."""


class ClaudeMdReport:
    """A review report: `## <name>` sections in the order of `SECTIONS`, each with a body (`_None._` when empty)."""

    SECTIONS = ("Window", "Findings", "Changes", "Proposed, not applied", "Notes for the retrospective")
    EMPTY = "_None._"

    def __init__(self, text: str) -> None:
        self.text = text

    def missing(self) -> list[str]:
        """The names of the sections the report has no `## <name>` heading for."""
        return [name for name in self.SECTIONS if self.section(name) is None]

    def section(self, name: str) -> str | None:
        """The body under `## <name>` up to the next `## ` heading, stripped; None when the heading is absent."""
        heading = f"## {name}"
        body: list[str] | None = None
        for line in self.text.splitlines():
            if body is None:
                if line.rstrip() == heading:
                    body = []
            elif line.startswith("## "):
                break
            else:
                body.append(line)
        return None if body is None else "\n".join(body).strip()

    def pr_body(self) -> str:
        """The PR description: the Findings and Changes sections."""
        parts = [f"## {name}\n\n{self.section(name) or self.EMPTY}\n" for name in ("Findings", "Changes")]
        return "\n".join(parts)
