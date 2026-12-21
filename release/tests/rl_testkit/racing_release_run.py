"""A release run that loses the race for main: someone else merges just before it pushes."""

from marketplace_release.pull_request import PullRequest
from marketplace_release.release_run import ReleaseRun
from rl_testkit.release_repo import ReleaseRepo


class RacingReleaseRun(ReleaseRun):
    """Before each of its first `races` pushes, `racer` (a clone) merges a `feat:` change under
    `plugins/beta/` and pushes it to the remote, so the release push that follows is rejected.

    The racing pull request is registered in `racer_pulls` (a FakePulls). `races` counts the races run.
    """

    def __init__(self, racer: ReleaseRepo, racer_pulls, *args, races: int = 1, **kwargs):
        super().__init__(*args, **kwargs)
        self._racer = racer
        self._racer_pulls = racer_pulls
        self._max_races = races
        self.races = 0

    def push(self, tags: list[str]) -> None:
        if self.races < self._max_races:
            self._race()
        super().push(tags)

    def _race(self) -> None:
        self.races += 1
        name = f"race-{self.races}"
        self._racer.git("pull", "-q", "--ff-only", "origin", "main")
        sha = self._racer.merge_branch(
            name, {f"plugins/beta/skills/{name}.md": f"{name}\n"}, f"Merge pull request from acme/{name}"
        )
        self._racer_pulls.add(sha, PullRequest(None, f"feat: beta {name}", ()))
        self._racer.git("push", "-q", "origin", "main")
