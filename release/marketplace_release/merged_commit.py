"""One commit on the first-parent history of main."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MergedCommit:
    """A commit that landed on main: a merge commit, a squash commit or a direct push."""

    sha: str
    subject: str
    files: tuple[str, ...]
