"""The CI runs of the base branch, through `gh`."""

import json
from collections.abc import Callable


class CiRuns:
    """Reads the workflow runs of `branch` with `gh run list` (run in `root`) through `gh_run`, which has the signature of
    `PrClient.default_run`: `gh_run(cmd, args, cwd=...) -> stdout`, raising `RuntimeError` on a failure."""

    LIMIT = 200
    FAILED = frozenset(("failure", "timed_out", "startup_failure"))

    def __init__(self, gh_run: Callable[..., str], root: str, branch: str) -> None:
        self.gh_run = gh_run
        self.root = root
        self.branch = branch

    def failed(self, commits: set[str]) -> bool | None:
        """Whether a run on one of `commits` (full hashes) failed: True when one did, False when none did and at least one
        completed successfully, None when there is no such run or none has finished with a result.

        A `gh` failure (`RuntimeError`, `OSError`) or output that is not a JSON list of runs (`ValueError`) is raised.
        """
        wanted = {commit.lower() for commit in commits}
        runs = [run for run in self._runs() if str(run.get("headSha") or "").lower() in wanted]
        if any(run.get("conclusion") in self.FAILED for run in runs):
            return True
        if any(run.get("status") == "completed" and run.get("conclusion") == "success" for run in runs):
            return False
        return None

    def _runs(self) -> list[dict]:
        out = self.gh_run("gh", ["run", "list", "--branch", self.branch, "--limit", str(self.LIMIT), "--json", "headSha,status,conclusion"], cwd=self.root)
        runs = json.loads(out)
        if not isinstance(runs, list) or not all(isinstance(run, dict) for run in runs):
            raise ValueError("gh run list did not print a JSON list of runs")
        return runs
