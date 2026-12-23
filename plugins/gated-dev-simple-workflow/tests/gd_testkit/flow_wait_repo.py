"""Fake worktrees, git and gh for the flow waiter tests."""

import json
import os
from datetime import timedelta
from typing import ClassVar

from gated_dev.completed_run import CompletedRun
from gated_dev.flow.flow_observer import FlowObserver
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.flow_waiter import FlowWaiter
from gated_dev.launch.ticket_project import TicketProject
from gd_testkit.flow_clock import FlowClock


class FlowWaitRepo:
    """Fake git worktrees with `state.json` files, and a fake `gh`."""

    CONFIG: ClassVar[dict[str, str]] = {"ticketsDir": "docs/tickets"}

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.clock = FlowClock()
        self.branches: dict[str, str] = {}
        self.prs: dict[str, str] = {}
        self.detached: set[str] = set()
        self.auto_merged: set[str] = set()
        self.gh_fail = False

    def set_run(self, key, stage="dev", *, pr=None, heartbeat=None, age_hours=0.0, detached=False, conflict=None):
        """A run of `key` on `<key>/work`; `detached` puts its worktree on a detached HEAD (an auto-merge).

        `conflict` is `prConflicts.current` of its `state.json` (a PR conflict resolution, ticket skill section 9f).
        """
        wt = self.tmp / f"wt-{key}"
        (wt / "docs" / "tickets" / key).mkdir(parents=True, exist_ok=True)
        path = wt / "docs" / "tickets" / key / "state.json"
        body = {"stage": stage, "branch": f"{key}/work", **({"prUrl": pr} if pr else {}), **({"watch": {"heartbeatAt": heartbeat}} if heartbeat else {})}
        if conflict is not None:
            body["prConflicts"] = {"handledBaseHead": None, "rounds": [], "current": conflict}
        (self.detached.add if detached else self.detached.discard)(key)
        self.branches[key] = f"{key}/work"
        if stage is None:
            return wt  # just launched: no state.json yet
        path.write_text(json.dumps(body))
        mtime = (self.clock.t - timedelta(hours=age_hours)).timestamp()
        os.utime(path, (mtime, mtime))
        self.branches[key] = f"{key}/work"
        return wt

    def remove_run(self, key):
        del self.branches[key]

    def git(self, file, argv):
        if argv[-1] == "--git-common-dir":  # absolute, as `rev-parse --path-format=absolute` answers
            return CompletedRun(f"{self.tmp / '.git'}\n", "")
        blocks = [f"worktree {self.tmp}\nbranch refs/heads/main"]
        blocks += [f"worktree {self.tmp / f'wt-{k}'}\n" + ("detached" if k in self.detached else f"branch refs/heads/{b}") for k, b in self.branches.items()]
        return CompletedRun("\n\n".join(blocks) + "\n", "")

    def gh(self, cmd, args, *, cwd=None):
        if cmd == "git":  # FlowObserver.auto_merged: `git log --remotes=origin --grep=Ticket-Merge: <key>`
            return "".join(f"Merge {k}/work into main\n\nTicket-Merge: {k}\n\0" for k in sorted(self.auto_merged))
        if self.gh_fail:
            raise RuntimeError("gh failed")
        return json.dumps({"state": self.prs.get(args[2], "OPEN")})

    def heartbeat(self, minutes_ago):
        return FlowState.iso(self.clock.t - timedelta(minutes=minutes_ago))

    def state(self):
        return FlowState(directory=self.tmp / ".git" / "gated-dev" / "flow", parent="PROJ-100", now=self.clock.now, is_alive=lambda pid: False)

    def waiter(self):
        observer = FlowObserver(TicketProject(self.tmp, self.git), run=self.gh)
        return FlowWaiter(observer, sleep=self.clock.sleep, log=lambda line: None)

    def launched(self, state, key, **fields):
        ticket = state.add_launched(key, summary="s", reason="r", worktree=str(self.tmp / f"wt-{key}"))
        path = self.tmp / f"wt-{key}" / "docs" / "tickets" / key / "state.json"
        if path.exists():  # the run as an earlier observation saw it
            run = json.loads(path.read_text())
            ticket.update(stage=run["stage"], prUrl=run.get("prUrl"))
        ticket.update(fields)
        return ticket

    def wait(self, state, **kwargs):
        state.save()
        return self.waiter().wait(state=state, config=self.CONFIG, **kwargs)

    def saved(self):
        reloaded = self.state()
        reloaded.load()
        return reloaded
