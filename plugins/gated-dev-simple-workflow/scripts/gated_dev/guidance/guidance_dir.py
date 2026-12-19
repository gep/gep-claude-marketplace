"""The guidance directory of a checkout."""

from pathlib import Path

from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_problem import GuidanceProblem
from gated_dev.guidance.guidance_roles import GuidanceRoles


class GuidanceDir:
    """`<workflowDir>/guidance/` at `directory`; `label` is its repo-relative name, used in every problem."""

    def __init__(self, directory: str | Path, label: str) -> None:
        self.directory = Path(directory)
        self.label = label

    def problems(self) -> list[GuidanceProblem]:
        """Unknown entries first, then the problems of each role file, in file name order. A missing directory has none."""
        if not self.directory.is_dir():
            return []
        names = {f"{role}.md" for role in GuidanceRoles.ROLES}
        entries = sorted(self.directory.iterdir(), key=lambda p: p.name)
        found = [
            GuidanceProblem(f"{self.label}/{entry.name}", f"unknown file name: only {', '.join(sorted(names))} are read")
            for entry in entries
            if entry.name not in names or not entry.is_file()
        ]
        for role in sorted(GuidanceRoles.ROLES):
            if (self.directory / f"{role}.md").is_file():
                found.extend(self._problems(role))
        return found

    def usable(self, role: str) -> bool:
        """The file of `role` exists, holds more than whitespace and has no problems."""
        text = self._read(role)
        return text is not None and bool(text.strip()) and not self._problems(role)

    def _read(self, role: str) -> str | None:
        try:
            return (self.directory / f"{role}.md").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def _problems(self, role: str) -> list[GuidanceProblem]:
        label = f"{self.label}/{role}.md"
        text = self._read(role)
        if text is None:
            return [GuidanceProblem(label, "unreadable file")]
        return GuidanceFile(label, role, text).problems()
