"""Runs the flow CLI in process against a FlowWaitRepo."""

import json

from gated_dev.flow.flow_cli import FlowCli
from gated_dev.launch.ticket_launcher import TicketLauncher


class FlowCliRunner:
    """Runs `FlowCli.main` against a FlowWaitRepo, with the launcher replaced by a recorder (or by `launcher`)."""

    def __init__(self, repo, *, launcher=None, monkeypatch=None):
        self.repo = repo
        self.out: list[str] = []
        self.err: list[str] = []
        self.launches: list[dict] = []
        if launcher is not False:
            monkeypatch.setattr(TicketLauncher, "launch_ticket", staticmethod(launcher or self.launch))

    def launch(self, *, root, key, config, remote_control=False, dry_run=False, summary=None, parent=None, ticket_mode=None, env=None, run=None, log=None):
        self.launches.append({"key": key, "dry_run": dry_run, "remote_control": remote_control, "ticket_mode": ticket_mode})
        worktree = None if dry_run else {"path": str(self.repo.tmp / f"wt-{key}")}
        return {"key": key, "mode": "orca-worktree", "cwd": "/x", "title": f"{key}: s", "launched": not dry_run, "worktree": worktree}

    def run(self, *argv):
        code = FlowCli.main(
            list(argv),
            env={},
            run=self.repo.git,
            gh_run=self.repo.gh,
            sleep=self.repo.clock.sleep,
            now=self.repo.clock.now,
            is_alive=lambda pid: False,
            out=self.out.append,
            err=self.err.append,
        )
        return code, [json.loads(line) for line in self.out if line.startswith("{")]
