"""Planning a release: which plugins changed since their last release, and by how much."""

from marketplace_release.bump_level import BumpLevel
from marketplace_release.git_runner import GitRunner
from marketplace_release.last_release import LastRelease
from marketplace_release.main_history import MainHistory
from marketplace_release.manifests import Manifests
from marketplace_release.plugin_changes import PluginChanges
from marketplace_release.pull_request import PullRequest
from marketplace_release.release_plan import ReleasePlan


class ReleasePlanner:
    """Reads the first-parent history of HEAD plugin by plugin and returns the plan.

    `pulls` is any object with `for_commit(sha) -> list[PullRequest]`; `None` means commit subjects only.
    """

    def __init__(self, git: GitRunner, manifests: Manifests, pulls: object | None):
        self._git = git
        self._manifests = manifests
        self._pulls = pulls
        self._cache: dict[str, list[PullRequest]] = {}

    def plan(self) -> ReleasePlan:
        plugins = self._manifests.plugins()
        current = {name: self._manifests.version(name) for name in plugins}
        levels = {name: self._level(name) for name in plugins}
        return ReleasePlan(current, levels, self._manifests.metadata_version())

    def _level(self, plugin: str) -> BumpLevel:
        base = LastRelease(self._git, plugin).commit()
        levels = [BumpLevel.NONE]
        for commit in MainHistory(self._git, base).commits():
            if not PluginChanges(commit.files, [plugin]).touched():
                continue
            pulls = self._pulls_of(commit.sha)
            if not pulls:
                pulls = [PullRequest(None, commit.subject, ())]
            levels.append(max(pull.level() for pull in pulls))
        return max(levels)

    def _pulls_of(self, sha: str) -> list[PullRequest]:
        if self._pulls is None:
            return []
        if sha not in self._cache:
            self._cache[sha] = list(self._pulls.for_commit(sha))
        return self._cache[sha]
