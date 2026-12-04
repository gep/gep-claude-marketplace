"""Raised by the fake clock when the scripted polls are used up."""


class FlowWaitStop(Exception):
    """Raised by the fake sleep when the scripted polls are used up: the waiter found nothing."""
