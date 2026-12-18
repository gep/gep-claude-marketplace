"""A git checkout with config, tickets and fake bins, for the launcher contract tests."""

import json
import subprocess
from pathlib import Path

from gd_testkit.entrypoints import Entrypoints
from gd_testkit.fake_bin import FakeBin
from gd_testkit.git_repo import GitRepo
from gd_testkit.isolated_env import IsolatedEnv
from gd_testkit.launch_result import LaunchResult


class LaunchProject:
    """The JS fixtures `repo(...)` and `demo(...)`: a git checkout with config, tickets and fake bins."""

    HOST_VARS = ("TERM_PROGRAM", "ITERM_SESSION_ID")
    TERMINAL_OK = '{"result":{"handle":"h1"}}'

    def __init__(self, tmp: Path, *, config=None, tickets=None, origin=True, branch="main"):
        self.tmp = tmp
        self.home = tmp / "home"
        self.root = GitRepo.init_repo(tmp / "repo", origin=tmp / "origin.git" if origin else None, branch=branch)
        if config is not None:
            (self.root / ".claude" / "gated-dev-simple-workflow").mkdir(parents=True, exist_ok=True)
            (self.root / ".claude" / "gated-dev-simple-workflow" / "config.json").write_text(config if isinstance(config, str) else json.dumps(config))
        for key, text in (tickets or {}).items():
            (self.root / "docs" / "tickets" / key).mkdir(parents=True, exist_ok=True)
            (self.root / "docs" / "tickets" / key / "ticket.md").write_text(text)
        self.fb = FakeBin(tmp / "fake")
        self.fb.link("git")
        self.wt_path = tmp / "orca-wt"  # where the fake `orca worktree create` says the worktree is

    # fakes -------------------------------------------------------------------

    def orca(self, *, registered=True, create_out=None, terminal_out=None, routes=()):
        terminal_out = terminal_out if terminal_out is not None else self.TERMINAL_OK
        create_out = create_out if create_out is not None else {"result": {"worktree": {"id": "w9", "path": str(self.wt_path)}}}
        self.wt_path.mkdir(exist_ok=True)
        defaults = [
            {"match": ["repo", "show"], "stdout": "{}"} if registered else {"match": ["repo", "show"], "status": 1, "stderr": "unknown repo"},
            {"match": ["worktree", "create"], "stdout": create_out if isinstance(create_out, str) else json.dumps(create_out)},
            {"match": ["terminal", "create"], "stdout": terminal_out},
            {"match": ["terminal", "rename"]},
        ]
        by_match = {tuple(r["match"]): r for r in defaults}
        for r in routes:
            by_match[tuple(r["match"])] = r
        self.fb.add("orca", routes=list(by_match.values()))

    def osascript(self):
        self.fb.add("osascript")

    # git ---------------------------------------------------------------------

    def run_dir(self, name: str, branch: str, stage: str | None = None, ticket: str | None = None, key="K-1", mode: str | None = None) -> Path:
        """A worktree of the repo on `branch` (a run), with its state.json stage and ticket.md."""
        wt = GitRepo.add_worktree(self.root, self.tmp / "wts" / name, branch)
        (wt / "docs" / "tickets" / key).mkdir(parents=True, exist_ok=True)
        if stage:
            state = {"stage": stage, **({"mode": mode} if mode else {})}
            (wt / "docs" / "tickets" / key / "state.json").write_text(json.dumps(state))
        if ticket is not None:
            (wt / "docs" / "tickets" / key / "ticket.md").write_text(ticket)
        return wt

    def worktrees(self) -> int:
        return GitRepo.git(self.root, "worktree", "list", "--porcelain").count("worktree ")

    @property
    def fetched(self) -> bool:
        return (self.root / ".git" / "FETCH_HEAD").exists()

    # runs --------------------------------------------------------------------

    def launch(self, *args: str, host: dict | None = None, cwd: bool | Path = True) -> LaunchResult:
        env = {k: v for k, v in IsolatedEnv.clean(Entrypoints.env()).items() if k not in self.HOST_VARS and not k.startswith("ORCA_")}
        env.update(GitRepo.git_env(self.home))
        env.update({"PATH": str(self.fb.path), **(host or {})})
        cmd = [*FakeBin.absolute(Entrypoints.launch()), *(["--cwd", str(self.root if cwd is True else cwd)] if cwd else []), *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60, check=False)
        return LaunchResult(proc.returncode, proc.stdout, proc.stderr)

    def orca_calls(self) -> list[list[str]]:
        return [c["argv"] for c in self.fb.calls("orca")]
