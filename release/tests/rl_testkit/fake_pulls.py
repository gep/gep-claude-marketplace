"""A stand-in for GitHubPulls that answers from a mapping."""

from marketplace_release.pull_request import PullRequest


class FakePulls:
    """Answers `for_commit(sha)` from a sha -> pull requests mapping and records the shas asked."""

    def __init__(self, mapping: dict[str, list[PullRequest]] | None = None):
        self._mapping = dict(mapping or {})
        self.asked: list[str] = []

    def add(self, sha: str, *pulls: PullRequest) -> None:
        self._mapping[sha] = list(pulls)

    def for_commit(self, sha: str) -> list[PullRequest]:
        self.asked.append(sha)
        return list(self._mapping.get(sha, []))
