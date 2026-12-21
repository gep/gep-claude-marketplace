"""The merged pull requests GitHub associates with a commit."""

import json
import subprocess

from marketplace_release.pull_request import PullRequest
from marketplace_release.release_error import ReleaseError


class GitHubPulls:
    """Asks `gh api` for the pull requests of a commit. A failure raises; nothing is guessed."""

    ACCEPT = "Accept: application/vnd.github+json"

    def __init__(self, repo: str, gh: str = "gh"):
        self._repo = repo
        self._gh = gh

    def for_commit(self, sha: str) -> list[PullRequest]:
        argv = [self._gh, "api", "-H", self.ACCEPT, f"repos/{self._repo}/commits/{sha}/pulls"]
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, check=False)
        except OSError as error:
            raise ReleaseError(f"cannot run {self._gh}: {error}") from error
        if proc.returncode != 0:
            raise ReleaseError(f"gh api failed for {sha}: {proc.stderr.strip()}")
        try:
            entries = json.loads(proc.stdout)
            return [self._pull_request(entry) for entry in entries if entry.get("merged_at")]
        except (ValueError, TypeError, AttributeError, KeyError) as error:
            raise ReleaseError(f"unreadable pull request list for {sha}: {error}") from error

    def _pull_request(self, entry: dict) -> PullRequest:
        labels = tuple(label["name"] for label in entry.get("labels") or [])
        return PullRequest(entry["number"], entry["title"], labels)
