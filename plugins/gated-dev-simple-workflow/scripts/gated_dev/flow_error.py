"""The FlowError exception of the gated-dev scripts."""


class FlowError(Exception):
    """A /ticket-flow failure (unreadable state, lock held); the message is what the CLI prints."""
