"""How far a release moves a version."""

from enum import IntEnum


class BumpLevel(IntEnum):
    """Ordered so that max() over levels gives the highest one."""

    NONE = 0
    PATCH = 1
    MINOR = 2
    MAJOR = 3
