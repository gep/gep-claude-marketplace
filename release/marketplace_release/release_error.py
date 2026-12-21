"""The error every release step raises when it cannot go on."""


class ReleaseError(Exception):
    """A release step failed; the message says why."""
