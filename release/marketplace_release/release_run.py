"""One release run: plan, bump the manifests, check, commit, tag and push, retried when main moved."""

import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import TextIO

from marketplace_release.git_runner import GitRunner
from marketplace_release.manifests import Manifests
from marketplace_release.release_error import ReleaseError
from marketplace_release.release_planner import ReleasePlanner


class ReleaseRun:
    """Releases the plugins changed on `branch` since their last release.

    With `push`, every attempt starts from the remote branch (fetch, checkout, hard reset), so a
    rejected push is followed by a fresh plan on the new head. The commit and its tags go out in
    one atomic push, so the remote gets all of them or none. Without `push` it works on the current
    HEAD once and leaves the commit and tags local.
    """

    MANIFEST_PATHS = (Manifests.CATALOG, ":(glob)plugins/*/.claude-plugin/plugin.json")

    def __init__(
        self,
        git: GitRunner,
        root: Path,
        pulls: object | None,
        *,
        remote: str = "origin",
        branch: str = "main",
        checks: list[str] | tuple[str, ...] = (),
        attempts: int = 3,
        out: TextIO | None = None,
    ):
        if attempts < 1:
            raise ReleaseError(f"attempts must be 1 or more, got {attempts}")
        self._git = git
        self._root = Path(root)
        self._pulls = pulls
        self._remote = remote
        self._branch = branch
        self._checks = list(checks)
        self._attempts = attempts
        self._out = out
        self._tags_made: list[str] = []

    def run(self, push: bool) -> int:
        if not push:
            self._require_clean_manifests()
            return self._release_locally()
        for attempt in range(1, self._attempts + 1):
            self._start_from_remote()
            plan = self._plan()
            if plan is None:
                return 0
            code = self._commit_and_tag(plan)
            if code != 0:
                return code
            try:
                self.push(plan.tags())
            except ReleaseError as error:
                self._say(f"push rejected (attempt {attempt}/{self._attempts}): {error}")
                continue
            self._say(f"released {self._summary(plan)}")
            return 0
        self._delete_tags_made()
        self._say(f"release failed: no push succeeded in {self._attempts} attempts")
        return 1

    def push(self, tags: list[str]) -> None:
        """Push the release commit and its tags in one atomic push; raises ReleaseError when rejected."""
        refs = [f"refs/tags/{tag}" for tag in tags]
        self._git.run("push", "--atomic", self._remote, f"HEAD:refs/heads/{self._branch}", *refs)

    def _release_locally(self) -> int:
        plan = self._plan()
        if plan is None:
            return 0
        code = self._commit_and_tag(plan)
        if code == 0:
            self._say(json.dumps(plan.as_json(), indent=2))
        return code

    def _start_from_remote(self) -> None:
        self._delete_tags_made()
        remote_ref = f"{self._remote}/{self._branch}"
        self._git.run(
            "fetch", "--tags", "--force", self._remote,
            f"+refs/heads/{self._branch}:refs/remotes/{remote_ref}",
        )
        self._git.run("checkout", "-q", "-B", self._branch, remote_ref)
        self._git.run("reset", "-q", "--hard", remote_ref)

    def _plan(self):
        plan = ReleasePlanner(self._git, Manifests(self._root), self._pulls).plan()
        if plan.is_empty():
            self._say("nothing to release")
            return None
        return plan

    def _commit_and_tag(self, plan) -> int:
        changed = Manifests(self._root).apply(plan.versions(), plan.metadata_version())
        problems = Manifests(self._root).problems()
        if problems:
            for problem in problems:
                self._say(f"manifest problem: {problem}")
            self._restore(changed)
            return 1
        for check in self._checks:
            status = subprocess.run(shlex.split(check), cwd=self._root, check=False).returncode
            if status != 0:
                self._say(f"check failed (exit {status}): {check}")
                self._restore(changed)
                return 1
        self._git.run("add", "--", *changed)
        self._git.run("commit", "-q", "-F", "-", stdin=plan.commit_message())
        for tag in plan.tags():
            self._git.run("tag", tag)
            self._tags_made.append(tag)
        return 0

    def _restore(self, changed: list[str]) -> None:
        if changed:
            self._git.run("checkout", "-q", "HEAD", "--", *changed)

    def _require_clean_manifests(self) -> None:
        dirty = self._git.run("status", "--porcelain", "--", *self.MANIFEST_PATHS)
        if dirty.strip():
            raise ReleaseError(f"uncommitted changes in the manifests:\n{dirty.rstrip()}")

    def _delete_tags_made(self) -> None:
        if self._tags_made:
            self._git.run("tag", "-d", *self._tags_made)
            self._tags_made = []

    def _summary(self, plan) -> str:
        plugins = ", ".join(f"{name} v{version}" for name, version in plan.versions().items())
        return f"{plugins}; marketplace {plan.metadata_version()}"

    def _say(self, line: str) -> None:
        print(line, file=self._out or sys.stdout, flush=True)
