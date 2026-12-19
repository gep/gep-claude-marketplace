"""Opens a maintenance session: a new worktree on `maint/<kind>-<id>` and a tab running the kind's command."""

import json
import shutil
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gated_dev.git_common_dir import GitCommonDir
from gated_dev.launch.launch_naming import LaunchNaming
from gated_dev.launch.orca_worktrees import OrcaWorktrees
from gated_dev.launch.terminal_commands import TerminalCommands
from gated_dev.launch.ticket_launcher import TicketLauncher
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.due_check import DueCheck
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gated_dev.maint.ticket_corpus import TicketCorpus
from gated_dev.process_runner import ProcessRunner


class MaintLauncher:
    """Plans and opens the session of one maintenance kind in the repository whose main checkout is `root`.

    A real launch, under the lock of the local state: refuse while a launch of the kind is running or its PR is open
    (`DueCheck.blocked`; a kind that is merely not due can still be launched by hand), `git fetch origin <base>`, take the head
    of `origin/<base>` as `baseCommit`, pick the id (`number` kinds: the next number of the log on `origin/<base>`; `date`
    kinds: the UTC date) and the first free branch `maint/<kind>-<id>`, `maint/<kind>-<id>-2`, ..., create the worktree (an
    Orca worktree when Orca knows the repository, else `git worktree add` below `<root>/.claude/worktrees/`), open the tab
    with the kind's command and record the launch.

    A dry run takes no lock, runs only read-only commands (`git rev-parse`, `for-each-ref`, `show`, `symbolic-ref`,
    `worktree list`, `orca repo show`; `gh pr view` when a PR is recorded) and writes nothing.
    """

    WORKTREES = (".claude", "worktrees")
    EXCLUDE = "/.claude/worktrees/"

    def __init__(
        self,
        *,
        root: str,
        config: Mapping[str, Any],
        env: Mapping[str, str],
        run: ProcessRunner.Run,
        gh_run: Callable[..., str],
        now: Callable[[], datetime],
        is_alive: Callable[[int], bool],
        log: Callable[[str], None],
        kinds: MaintKinds | None = None,
    ) -> None:
        self.root = str(root)
        self.config = config
        self.env = env
        self.run = run
        self.gh_run = gh_run
        self.now = now
        self.is_alive = is_alive
        self.log = log
        self.kinds = kinds if kinds is not None else MaintKinds()

    def launch(self, kind: str, *, remote_control: bool, dry_run: bool) -> dict[str, Any]:
        """Plans and (unless `dry_run`) opens the session of `kind`.

        Returns `{kind, mode, host, base, baseCommit, branch, worktree, model, command, title, flowKey, launched, note}`;
        `mode` is `orca-worktree` or `git-worktree`. A dry run on Orca also has `worktreeCommand` (the planned
        `orca worktree create`).
        """
        self.kinds.spec(kind)
        host = TerminalCommands.detect_host(self.env)
        if not host and not dry_run:
            raise LaunchError(f"open sessions from Orca or iTerm2 (TERM_PROGRAM={self.env.get('TERM_PROGRAM', 'unset')}); --dry-run works anywhere")
        project = TicketProject(self.root, self.run)
        base = BaseBranch(self.root, self.run, project.resolve_base(ticket={}, config=self.config))
        state = MaintState(directory=GitCommonDir(self.root, self.run, MaintError).join("gated-dev", "maint"), now=self.now, is_alive=self.is_alive)
        if dry_run:
            state.load()
            return self._open(kind, host=host, project=project, base=base, state=state, remote_control=remote_control, dry_run=True)
        with state.transaction():
            return self._open(kind, host=host, project=project, base=base, state=state, remote_control=remote_control, dry_run=False)

    def _open(
        self, kind: str, *, host: str | None, project: TicketProject, base: BaseBranch, state: MaintState, remote_control: bool, dry_run: bool
    ) -> dict[str, Any]:
        self._refuse_if_blocked(kind, base, state)
        if not dry_run:
            self.run("git", ["-C", self.root, "fetch", "origin", base.name])
        commit = base.head()
        ident = self._free_id(kind, self._id(kind, base), base)
        branch = f"maint/{kind}-{ident}"
        key = f"maint-{kind}"
        summary = f"{kind} {ident}"
        orca = host == "orca" and OrcaWorktrees(self.root, self.run).orca_has_repo()
        stale = state.stale_launch(kind)
        notes = [f"an earlier {kind} launch ({stale['launchedAt']}, {stale['branch']}) never finished; it no longer blocks"] if stale else []
        if host == "orca" and not orca:
            notes.append(f"{self.root} is not an Orca repo; the launcher creates a git worktree")
        result: dict[str, Any] = {
            "kind": kind,
            "mode": "orca-worktree" if orca else "git-worktree",
            "host": host,
            "base": base.name,
            "baseCommit": commit,
            "branch": branch,
            "worktree": None,
            "model": self._model(kind),
            "command": None,
            "title": LaunchNaming.session_name(key=key, summary=summary),
            "flowKey": key,
            "launched": False,
            "note": None,
        }
        session = {"key": key, "prompt": self.kinds.command(kind), "summary": summary, "model": result["model"], "remote_control": remote_control}
        if dry_run:
            result.update(self._dry_run_plan(kind, ident, orca, base, session))
            if not host:
                notes.append("dry run outside Orca and iTerm2: a real launch needs one of them")
            return {**result, "note": "; ".join(notes) or None}
        worktree, selector = self._orca_worktree(kind, ident, base) if orca else (self._git_worktree(kind, ident, branch, base, project), None)
        result["branch"] = worktree["branch"]
        result["worktree"] = worktree["path"]
        try:
            opened = TicketLauncher.launch_tab(host=host, cwd=worktree["path"], selector=selector, env=self.env, run=self.run, log=self.log, **session)
        except LaunchError as error:
            raise LaunchError(f"{error}; the worktree {worktree['path']} on {worktree['branch']} is left in place") from error
        state.record_launch(kind, branch=worktree["branch"], worktree=worktree["path"], base_commit=commit)
        state.save()
        return {**result, **opened, "launched": True, "note": "; ".join(notes) or None}

    def _refuse_if_blocked(self, kind: str, base: BaseBranch, state: MaintState) -> None:
        # `blocked` reads only the state and the PR; the log and the corpus are not consulted here.
        due = DueCheck(
            kinds=self.kinds,
            config=self.config,
            log=MaintLog(None, source="(not read)", kinds=self.kinds),
            state=state,
            corpus=TicketCorpus(base, self.config["ticketsDir"]),
            now=self.now,
            pr_state=self._pr_state,
            err=self.log,
        )
        blocked = due.blocked(kind)
        if blocked == "running":
            launch = state.running(kind) or {}
            raise MaintError(f"a {kind} session is running (launched {launch.get('launchedAt')} on {launch.get('branch')}); nothing opened")
        if blocked == "pr-open":
            raise MaintError(f"the PR of the last {kind} session is open ({state.kind(kind)['prUrl']}); nothing opened")

    def _pr_state(self, url: str) -> str | None:
        """The state `gh` reports for the PR at `url`, or None when it cannot say (same rule as `maint.py`)."""
        try:
            answer = json.loads(self.gh_run("gh", ["pr", "view", url, "--json", "state"], cwd=self.root)).get("state")
        except (RuntimeError, OSError, ValueError, AttributeError):
            return None
        return answer if isinstance(answer, str) else None

    def _id(self, kind: str, base: BaseBranch) -> str:
        if self.kinds.spec(kind)["id"] == "number":
            path = f"{self.config['workflowDir']}/{MaintLog.RELATIVE_PATH}"
            return str(MaintLog(base.show(path), source=f"{base.ref}:{path}", kinds=self.kinds).next_number(kind))
        return self.now().astimezone(UTC).strftime("%Y-%m-%d")

    def _free_id(self, kind: str, ident: str, base: BaseBranch) -> str:
        """`ident`, or `ident-2`, `ident-3`, ... when a branch `maint/<kind>-<ident>` or its worktree directory exists."""
        candidate, suffix = ident, 1
        while base.branch_exists(f"maint/{kind}-{candidate}") or self._worktree_path(kind, candidate).exists():
            suffix += 1
            candidate = f"{ident}-{suffix}"
        return candidate

    def _worktree_path(self, kind: str, ident: str) -> Path:
        return Path(self.root).joinpath(*self.WORKTREES, f"maint-{kind}-{ident}")

    def _model(self, kind: str) -> str:
        name = self.kinds.model_key(kind)
        return (self.config.get("models") or {}).get(name) or MaintKinds.MODEL_DEFAULTS[name]

    def _dry_run_plan(self, kind: str, ident: str, orca: bool, base: BaseBranch, session: Mapping[str, Any]) -> dict[str, Any]:
        if not orca:
            path = str(self._worktree_path(kind, ident))
            return {"worktree": path, "command": TerminalCommands.build_shell_command(cwd=path, **session)}
        argv = OrcaWorktrees(self.root, self.run).orca_worktree_args(key="maint", title=f"{kind}-{ident}", base=base.name, parent=self.env.get("ORCA_WORKTREE_ID"))
        where = f"<new Orca worktree {argv[argv.index('--name') + 1]}>"
        # The session line is built for the main checkout and shown with the planned worktree in its `cd`.
        line = TerminalCommands.build_shell_command(cwd=self.root, **session)
        prefix = f"cd {LaunchNaming.shell_quote(self.root)} && "
        planned = " ".join(a if LaunchNaming._PLAIN_ARG.fullmatch(a) else LaunchNaming.shell_quote(a) for a in argv)
        return {"worktree": where, "command": f"cd {where} && {line.removeprefix(prefix)}", "worktreeCommand": f"orca {planned}"}

    def _orca_worktree(self, kind: str, ident: str, base: BaseBranch) -> tuple[dict[str, Any], str]:
        created = OrcaWorktrees(self.root, self.run).create_orca_worktree(
            key="maint",
            ticket={"title": f"{kind}-{ident}", "file": None},
            config=self.config,
            base=base.name,
            parent=self.env.get("ORCA_WORKTREE_ID"),
            log=self.log,
        )
        return {"path": created["path"], "branch": created["branch"]}, created["selector"]

    def _git_worktree(self, kind: str, ident: str, branch: str, base: BaseBranch, project: TicketProject) -> dict[str, Any]:
        path = self._worktree_path(kind, ident)
        project._exclude(self.EXCLUDE)
        self.run("git", ["-C", self.root, "worktree", "add", "--no-track", "-b", branch, str(path), base.ref])
        settings = Path(self.root) / ".claude" / "settings.local.json"
        if settings.exists():
            target = path / ".claude" / "settings.local.json"
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(settings, target)
            except OSError:
                # Path only: the settings file may hold permissions or secrets.
                self.log(f"maint-{kind}: could not copy settings.local.json to {target}")
        return {"path": str(path), "branch": branch}
