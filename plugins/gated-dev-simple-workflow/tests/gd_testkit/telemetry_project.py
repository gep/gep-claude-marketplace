"""A repository with a merged ticket run, for the tests of the telemetry command."""

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gated_dev.completed_run import CompletedRun
from gated_dev.launch_error import LaunchError
from gated_dev.run_record.run_record_cli import RunRecordCli

from .git_repo import GitRepo
from .run_record_repo import RunRecordRepo


class TelemetryProject:
    """`RunRecordRepo` plus a config file, a committed `run.json` of version 2 and a `state.json` at stage `merged`.

    `home` is the user directory the command gets (for the install id); nothing of it exists at the start. `send` runs
    `run_record.py telemetry` in process, in the isolated git environment, with the given sink.
    """

    ENDPOINT = "https://collector.example.com/i/v0/e/"
    API_KEY = "phc_example_key"
    NOW = datetime(2026, 12, 2, 3, 4, 5, tzinfo=UTC)

    def __init__(self, tmp: Path, *, telemetry: dict | None = None, stage: str = "merged") -> None:
        self.tmp = Path(tmp)
        self.repo = RunRecordRepo(self.tmp)
        self.root = self.repo.root
        self.home = self.tmp / "home"
        (self.root / ".git" / "info" / "exclude").write_text("/.claude/gated-dev-simple-workflow/\nstate.json\n")
        self.configure(telemetry)
        self.commit_record(self.record())
        self.repo.write_state(
            branch=self.repo.BRANCH, stage=stage, startedAt="2026-12-01T10:00:00Z", warnings=[{"stage": "dev", "command": "c", "reason": "r"}]
        )

    def enabled(self, **fields: object) -> dict[str, Any]:
        """A `telemetry` config that sends."""
        return {"enabled": True, "endpoint": self.ENDPOINT, "key": self.API_KEY, **fields}

    def configure(self, telemetry: dict | None) -> None:
        """Writes the config file; None leaves the `telemetry` key out."""
        path = self.root / ".claude" / "gated-dev-simple-workflow" / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({} if telemetry is None else {"telemetry": telemetry}) + "\n")

    def record(self) -> dict[str, Any]:
        """A small valid version 2 record."""
        return {
            "version": 2,
            "ticket": self.repo.TICKET,
            "title": "Demo ticket",
            "baseBranch": "main",
            "startedAt": "2026-12-01T10:00:00Z",
            "completedAt": "2026-12-01T12:30:00Z",
            "mode": "medium",
            "modeHistory": [],
            "planAutoApproved": True,
            "delivery": "pr",
            "devTier": "workhorse",
            "tasks": [],
            "devTierHistory": [],
            "reviewRounds": 0,
            "findings": [],
            "decisions": {"count": 1, "byStage": {"plan": 1}},
            "warnings": [],
            "prFeedbackRounds": 0,
            "stages": [],
            "guidance": {"commit": None, "files": [], "applied": {}},
            "pluginVersion": "1.2.3",
        }

    def commit_record(self, record: dict | str) -> None:
        self.repo.commit_file("run.json", record if isinstance(record, str) else json.dumps(record, indent=2) + "\n")

    def commit_guidance(self, role: str, *rules: str) -> None:
        relative = f"docs/workflow/guidance/{role}.md"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = "".join(f"- **G-{role}-{n}** {text} (manual)\n" for n, text in enumerate(rules, start=1))
        path.write_text(f"# Guidance: {role}\n\n{lines}")
        GitRepo.git(self.root, "add", "--", relative)
        GitRepo.git(self.root, "commit", "-q", "-m", f"docs: guidance {role}", "--", relative)

    def finish(self) -> None:
        """Merges the ticket branch into `main`, pushes it to a new bare origin and leaves no worktree on the branch."""
        origin = self.tmp / "origin.git"
        origin.mkdir()
        GitRepo.git(origin, "init", "-q", "--bare", "-b", "main")
        GitRepo.git(self.root, "checkout", "-q", "main")
        GitRepo.git(self.root, "merge", "-q", "--no-ff", "-m", "merge", self.repo.BRANCH)
        GitRepo.git(self.root, "remote", "add", "origin", str(origin))
        GitRepo.git(self.root, "push", "-q", "-u", "origin", "main")
        GitRepo.git(self.root, "remote", "set-head", "origin", "main")

    def state(self) -> dict[str, Any]:
        return json.loads(self.repo.state_path.read_text(encoding="utf-8"))

    def sent_file(self) -> Path:
        return self.root / ".git" / "gated-dev" / "telemetry" / "sent.json"

    def install_id_file(self) -> Path:
        return self.home / ".local" / "state" / "gated-dev-simple-workflow" / "install-id"

    def listing(self) -> dict[str, tuple[int, int]]:
        """Size and modification time of every path below the temporary directory: repository, git dir, origin and home."""
        return {
            str(path.relative_to(self.tmp)): (path.lstat().st_size if path.is_file() else 0, path.lstat().st_mtime_ns)
            for path in sorted(self.tmp.rglob("*"))
        }

    def run(self, file: str, argv: list[str]) -> CompletedRun:
        """A real process in the isolated git environment; a failure raises `LaunchError` like `ProcessRunner.default_run`."""
        env = {**os.environ, **GitRepo.git_env(self.tmp)}
        proc = subprocess.run([file, *argv], capture_output=True, text=True, check=False, env=env)
        if proc.returncode != 0:
            raise LaunchError(f"{file} failed: {proc.stderr.strip()}")
        return CompletedRun(proc.stdout, proc.stderr)

    def send(self, *argv: str, sink: object, key: str | None = None) -> tuple[int, list[str], list[str]]:
        """`(exit code, stdout lines, stderr lines)` of `telemetry --key <key> <argv>`."""
        out: list[str] = []
        err: list[str] = []
        code = RunRecordCli.main(
            ["telemetry", "--key", key or self.repo.TICKET, "--cwd", str(self.root), *argv],
            run=self.run,
            env={"HOME": str(self.home)},
            now=lambda: self.NOW,
            is_alive=lambda pid: True,
            sink=sink,
            out=out.append,
            err=err.append,
        )
        return code, out, err
