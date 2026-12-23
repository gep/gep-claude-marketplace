"""The ticket files of the base branch as last fetched, read from git objects only."""

from collections.abc import Mapping

from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError


class OriginTickets:
    """`<ticketsDir>/<KEY>/ticket.md` on `origin/<base>`. Never writes the working tree, the index or HEAD.

    `<base>` is config `baseBranch`, else the remote default branch, else `main`; a ticket's own `base:` decides only
    where its run starts. The answers are those of the last fetch: callers that need them current call `fetch` first.
    A missing `origin/<base>` holds no ticket.
    """

    def __init__(self, project: TicketProject, config: Mapping) -> None:
        self.project = project
        self.key_pattern = config["keyPattern"]
        self.tickets_dir = "/".join(TicketProject._path_parts(config["ticketsDir"]))
        self.base = BaseBranch(project.root, project.run, project.resolve_base(ticket={}, config=config))

    @property
    def ref(self) -> str:
        """`origin/<base>`."""
        return self.base.ref

    def fetch(self) -> None:
        """Brings `origin/<base>` up to date; nothing without an `origin` remote. A failed fetch raises `LaunchError`."""
        git = ["-C", str(self.project.root)]
        try:
            self.project.run("git", [*git, "remote", "get-url", "origin"])
        except LaunchError:
            return
        self.project.run("git", [*git, "fetch", "origin", self.base.name])

    def keys(self) -> list[str]:
        """The keys with a ticket file on `origin/<base>`, sorted; only those that are safe and match `keyPattern`."""
        try:
            files = self.base.tree_files(self.tickets_dir, at=self.base.head())
        except (LaunchError, MaintError):
            return []
        found = []
        for file in files:
            key, _, name = file.removeprefix(f"{self.tickets_dir}/").partition("/")
            if name == "ticket.md" and LaunchNaming.is_safe_key(key) and self.key_pattern.search(key):
                found.append(key)
        return sorted(found)

    def read(self, key: str) -> str | None:
        """The text of the ticket file of `key` on `origin/<base>`, or None."""
        try:
            return self.base.show(self._path(key))
        except (LaunchError, MaintError):
            return None

    def location(self, key: str) -> str:
        """`origin/<base>:<ticketsDir>/<KEY>/ticket.md`, as `git show` takes it."""
        return f"{self.ref}:{self._path(key)}"

    def _path(self, key: str) -> str:
        return f"{self.tickets_dir}/{key}/ticket.md"
