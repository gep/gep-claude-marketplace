"""The switch of the plugin feedback in the project's local config."""

import json
from pathlib import Path

from gated_dev.launch.ticket_project import TicketProject


class FeedbackSettings:
    """The `pluginFeedback` section in the config file of `project`."""

    KEY = "pluginFeedback"

    def __init__(self, project: TicketProject) -> None:
        self.project = project

    def turn_off(self) -> str | None:
        """Sets `enabled` to false and changes no other value; returns the notice of `ensure_config`, if any.

        An invalid config raises `LaunchError` and keeps its content.
        """
        notice = self.project.ensure_config()
        self.project.read_config()
        content = json.loads((Path(self.project.root) / TicketProject.CONFIG_PATH).read_text(encoding="utf-8"))
        content[self.KEY] = {**(content.get(self.KEY) or {}), "enabled": False}
        self.project.write_config(content)
        return notice
