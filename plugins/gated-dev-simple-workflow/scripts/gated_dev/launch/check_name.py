"""The name of a preflight check."""


class CheckName:
    """`name`, the name of a built-in or declared preflight check."""

    def __init__(self, name: str) -> None:
        self.name = name

    @property
    def folded(self) -> str:
        """`name` as names are compared: without regard to case and surrounding spaces."""
        return self.name.strip().casefold()
