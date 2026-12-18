"""Exit status and output of one launcher run."""

from dataclasses import dataclass


@dataclass
class LaunchResult:
    status: int
    stdout: str
    stderr: str
