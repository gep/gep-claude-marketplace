"""The empty guidance files `guidance.py init` creates."""

from pathlib import Path

from gated_dev.guidance.guidance_roles import GuidanceRoles


class GuidanceScaffold:
    """Creates the missing guidance files of `directory`; `label` is its repo-relative name, used in the result."""

    def __init__(self, directory: str | Path, label: str) -> None:
        self.directory = Path(directory)
        self.label = label

    def text(self, role: str) -> str:
        """A title and one comment line that shows the rule format; it passes the format check."""
        return (
            f"# Guidance: {role}\n\n"
            f'<!-- One rule per list item: "- **G-{role}-<n>** <rule>. (manual)"; '
            "format: references/guidance.md of the gated-dev-simple-workflow plugin. -->\n"
        )

    def create(self) -> list[str]:
        """Writes the file of every role that has none, never touches an existing one; returns the labels it created."""
        self.directory.mkdir(parents=True, exist_ok=True)
        created: list[str] = []
        for role in GuidanceRoles.ROLES:
            try:
                with (self.directory / f"{role}.md").open("x", encoding="utf-8") as handle:
                    handle.write(self.text(role))
            except FileExistsError:
                continue
            created.append(f"{self.label}/{role}.md")
        return created
