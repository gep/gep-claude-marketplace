"""The MaintError exception of the maintenance scripts."""


class MaintError(Exception):
    """A maintenance failure (unknown kind, invalid log or state, lock held); the message is what the CLI prints."""
