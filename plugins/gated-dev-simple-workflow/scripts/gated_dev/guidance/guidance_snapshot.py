"""The guidance rules of the project as one commit has them."""

from functools import cached_property
from pathlib import Path

from gated_dev.guidance.guidance_file import GuidanceFile
from gated_dev.guidance.guidance_roles import GuidanceRoles
from gated_dev.guidance.guidance_rule import GuidanceRule
from gated_dev.process_runner import ProcessRunner


class GuidanceSnapshot:
    """The rules of `<commit>:<workflow_dir>/guidance/<role>.md` for every role, in the repository whose top directory is `top`.

    Git objects only, read through `run` (`ls-tree`, `show`); the working tree does not matter. A missing or empty file has
    no rules; an unknown commit raises `LaunchError`, so it never reads as "no rules".
    """

    def __init__(self, run: ProcessRunner.Run, top: str | Path, workflow_dir: str, commit: str) -> None:
        self.run = run
        self.top = top
        self.directory = f"{workflow_dir.strip('/')}/{GuidanceRoles.DIRECTORY}"
        self.commit = commit

    def counts(self) -> dict[str, int]:
        """The number of rules per role."""
        return {role: len(rules) for role, rules in self.rules.items()}

    def changes_since(self, base: GuidanceSnapshot) -> dict[str, int]:
        """How many rules, matched by id over all roles, `base` lacks, has with another text or origin, and has alone."""
        old, new = base._texts(), self._texts()
        return {
            "added": len(new.keys() - old.keys()),
            "changed": sum(1 for rule_id in new.keys() & old.keys() if new[rule_id] != old[rule_id]),
            "removed": len(old.keys() - new.keys()),
        }

    @cached_property
    def rules(self) -> dict[str, list[GuidanceRule]]:
        """The rules per role, read once."""
        present = set(self._git("ls-tree", "-r", "-z", "--name-only", self.commit, "--", f"{self.directory}/").split("\0"))
        found: dict[str, list[GuidanceRule]] = {}
        for role in GuidanceRoles.ROLES:
            path = f"{self.directory}/{role}.md"
            found[role] = GuidanceFile(path, role, self._git("show", f"{self.commit}:{path}")).rules() if path in present else []
        return found

    def _texts(self) -> dict[str, str]:
        return {rule.id: rule.normalised for rules in self.rules.values() for rule in rules}

    def _git(self, *argv: str) -> str:
        return str(self.run("git", ["-C", str(self.top), *argv]).stdout)
