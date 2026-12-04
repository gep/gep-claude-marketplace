"""A scripted PR-watcher poll whose `gh pr view` fails."""


class GhFail:
    """A poll whose `gh pr view` fails."""

    def __init__(self, message="gh: boom"):
        self.message = message
