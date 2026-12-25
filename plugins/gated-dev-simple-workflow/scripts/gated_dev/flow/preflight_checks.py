"""The checks of a preflight pass, as commands for the preflight agent of the driver session; nothing here runs one."""

from collections.abc import Mapping

from gated_dev.flow_error import FlowError
from gated_dev.launch.preflight_config import PreflightConfig
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.origin_repo import OriginRepo


class PreflightChecks:
    """The checks of the repository of `project` under `config` (`read_config`): the built-in ones, then `flow.preflight.checks`."""

    # `.permissions.push` of the repository is true for write, maintain and admin.
    PUSH_QUERY = 'if .permissions.push then "push access" else error("no push access") end'

    def __init__(self, project: TicketProject, config: Mapping) -> None:
        self.project = project
        self.config = config

    def list(self) -> list[dict]:
        """`{name, command, fix}` per check; empty with `mode: "off"`. Raises `FlowError` when `origin` names no repository."""
        settings = self.config["flow"]["preflight"]
        if settings["mode"] == "off":
            return []
        return [*self._built_in(), *(dict(check) for check in settings["checks"])]

    def _built_in(self) -> list[dict]:
        # Host, slug and base branch come from patterns without shell characters, so no command needs quoting.
        origin = OriginRepo(str(self.project.root), self.project.run)
        try:
            host, slug = origin.host(), origin.slug()
        except LaunchError as error:
            raise FlowError(f'{error}; the built-in preflight checks need it ("flow": {{"preflight": {{"mode": "off"}}}} turns them off)') from error
        base = self.project.resolve_base(ticket={}, config=self.config)
        login, fetch, push = PreflightConfig.BUILT_IN
        return [
            {"name": login, "command": f"gh auth status --hostname {host}", "fix": f"gh auth login --hostname {host}"},
            {"name": fetch, "command": f"GIT_TERMINAL_PROMPT=0 git fetch origin {base}", "fix": None},
            {"name": push, "command": f"gh api --hostname {host} repos/{slug} --jq '{self.PUSH_QUERY}'", "fix": None},
        ]
