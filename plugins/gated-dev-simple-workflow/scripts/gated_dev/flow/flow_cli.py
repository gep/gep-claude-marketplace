"""Command line of the /ticket-flow helper.

    flow.py status --parent P [--max N] [--candidate KEY]...
    flow.py candidates --parent P
    flow.py launch --parent P KEY [--summary TEXT] [--reason TEXT] [--max N] [--mode MODE] [--[no-]remote-control] [--dry-run]
    flow.py skip   --parent P KEY [--reason TEXT]
    flow.py retry  --parent P KEY
    flow.py pass   --parent P KEY... [--reason TEXT]
    flow.py preflight --parent P [--result 'OUTCOME NAME']... [--for KEY]
    flow.py requirements --parent P [--tickets FILE] [--refresh] [--before-launch] [--dry-run]
    flow.py collect --parent P KEY... [--failed 'KEY WHY']...
    flow.py answer --parent P KEY --item 'ITEM'...
    flow.py wait   --parent P [--watch] [--poll-seconds N] [--stale-hours N] [--lost-watch-minutes N]

P names the set: a Jira parent; with a GitHub tracker GH-<n> (the sub-issues of an issue), milestone:<title> or
label:<name>; without a tracker the `parent:` of the ticket files, or `all`.

Every command prints JSON lines on stdout (progress and diagnostics go to stderr). `wait` prints one
line with an `outcome`, the first that applies of slot-free, lost-watch, merged-orphan, stale,
new-ready (idle-check in a Jira flow) and idle (exit 0), or error (exit 1). With `--watch`, or
`flow.watchNew` in the config, it goes on after `idle` has been returned once, also for a flow that
has launched nothing yet.
Usage errors print `{"outcome": "usage"}` and exit 2; other failures print `{"outcome": "error"}`
and exit 1.
"""

import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import nullcontext
from datetime import datetime
from typing import Any, ClassVar

from gated_dev.flow.file_candidates import FileCandidates
from gated_dev.flow.flow_observer import FlowObserver
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.flow_waiter import FlowWaiter
from gated_dev.flow.github_candidates import GithubCandidates
from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.flow.github_issues import GithubIssues
from gated_dev.flow.preflight_checks import PreflightChecks
from gated_dev.flow.preflight_results import PreflightResults
from gated_dev.flow.source_watch import SourceWatch
from gated_dev.flow_error import FlowError
from gated_dev.launch.origin_tickets import OriginTickets
from gated_dev.launch.ticket_launcher import TicketLauncher
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.origin_repo import OriginRepo
from gated_dev.process_runner import ProcessRunner
from gated_dev.requirements.jira_tickets_file import JiraTicketsFile
from gated_dev.requirements.requirements_pass import RequirementsPass
from gated_dev.requirements.requirements_ticket import RequirementsTicket
from gated_dev.watch.pr_client import PrClient


class FlowCli:
    """Parses the arguments and runs one flow command."""

    COMMANDS = ("status", "candidates", "launch", "skip", "retry", "pass", "wait", "preflight", "requirements", "collect", "answer")
    DEFAULTS: ClassVar[dict[str, float]] = {"max": 1, "pollSeconds": 60, "staleHours": 3, "lostWatchMinutes": 10, "sourcePollSeconds": 300}
    """Used when the config file has no `flow` section (or no such key)."""
    LIMITS: ClassVar[dict[str, tuple[float, float]]] = {"max": (1, 10), "pollSeconds": (15, 3600)}
    VALUE_OPTIONS: ClassVar[dict[str, str]] = {
        "--parent": "parent",
        "--max": "max",
        "--summary": "summary",
        "--reason": "reason",
        "--mode": "mode",
        "--candidate": "candidates",
        "--result": "results",
        "--for": "for",
        "--tickets": "tickets",
        "--failed": "failed",
        "--item": "items",
        "--poll-seconds": "pollSeconds",
        "--stale-hours": "staleHours",
        "--lost-watch-minutes": "lostWatchMinutes",
        "--cwd": "cwd",
    }
    LIST_OPTIONS = ("candidates", "results", "failed", "items")
    """The value options that may be given more than once."""
    SWITCHES: ClassVar[dict[str, str]] = {"--dry-run": "dryRun", "-n": "dryRun", "--watch": "watch", "--refresh": "refresh", "--before-launch": "beforeLaunch"}
    ALLOWED: ClassVar[dict[str, frozenset[str]]] = {
        "status": frozenset(("parent", "max", "candidates", "cwd")),
        "candidates": frozenset(("parent", "cwd")),
        "launch": frozenset(("parent", "max", "summary", "reason", "mode", "remoteControl", "dryRun", "cwd")),
        "skip": frozenset(("parent", "reason", "cwd")),
        "retry": frozenset(("parent", "cwd")),
        "pass": frozenset(("parent", "reason", "cwd")),
        "wait": frozenset(("parent", "max", "pollSeconds", "staleHours", "lostWatchMinutes", "watch", "cwd")),
        "preflight": frozenset(("parent", "results", "for", "cwd")),
        "requirements": frozenset(("parent", "tickets", "refresh", "beforeLaunch", "dryRun", "cwd")),
        "collect": frozenset(("parent", "failed", "cwd")),
        "answer": frozenset(("parent", "items", "cwd")),
    }
    EXIT: ClassVar[dict[str, int]] = {"slot-free": 0, "lost-watch": 0, "merged-orphan": 0, "stale": 0, "new-ready": 0, "idle-check": 0, "idle": 0, "error": 1}

    USAGE = """Usage: flow.py <command> --parent PARENT [options]

    status  [--max N] [--candidate KEY]...   observe the launched runs, save, print the flow
    candidates                               the flow's ticket files (without a tracker) or GitHub issues in pick order,
                                             each ready or why not
    launch  KEY [--summary TEXT] [--reason TEXT] [--max N] [--mode heavy|medium|light]
                  [--[no-]remote-control] [--dry-run]
                                             open the session of KEY (with that pipeline mode) and record it as launched;
                                             a GitHub issue only when its author is an owner, member or collaborator,
                                             and one labelled plugin-feedback only with the label accepted
    skip    KEY [--reason TEXT]              never pick KEY
    retry   KEY                              forget a skipped, aborted or passed-over KEY
    pass    KEY... [--reason TEXT]           record ready KEYs as passed over: they wake no wait, the next pick
                                             still considers them
    preflight [--result 'OUTCOME NAME']... [--for KEY]
                                             list the checks of a preflight pass (flow.preflight) without running one;
                                             with one --result per check (OUTCOME: the exit code, timeout or denied)
                                             record the pass; `stops` names the failed checks that stop KEY (all of
                                             them without --for, or unless flow.preflight.mode is full)
    requirements [--tickets FILE] [--refresh] [--before-launch] [--dry-run]
                                             list the tickets a requirements pass has to read (mode full), in batches,
                                             and what is open for the ones that were read; --refresh reads all again,
                                             --before-launch leaves out what failed or was asked before; a Jira flow
                                             needs --tickets (a JSON list of the tickets)
    collect KEY... [--failed 'KEY WHY']...   accept or refuse the results of one batch (WHY: needs-decision, no-result
                                             or denied)
    answer  KEY --item 'ITEM'...             record answers: needs seen, humanWork run|skip|last,
                                             dependsOn KEY accept|ignore, question ID option N, question ID text WORDS
    wait    [--watch] [--poll-seconds N] [--stale-hours N] [--lost-watch-minutes N]
                                             poll until slot-free, lost-watch, merged-orphan, stale, new-ready (new
                                             ready tickets; idle-check in a Jira flow), idle (nothing runs or is in
                                             review) or error; --watch (or flow.watchNew) keeps waiting when idle

      --parent PARENT   the Jira parent of the flow; with a GitHub tracker GH-<n> (the sub-issues of an issue),
                        milestone:<title> or label:<name>; without a tracker the `parent:` of the ticket files,
                        or `all` for every ticket of ticketsDir
      --max N           runs holding a slot at once (1-10); stored in the flow state
      --cwd DIR         a directory inside the repository (default: current)"""

    @classmethod
    def parse_args(cls, argv: Sequence[str]) -> dict:
        """Raises LaunchError with a usage message."""
        opts: dict = {"command": None, "keys": [], "help": False, "remoteControl": None}
        opts.update({name: [] for name in cls.LIST_OPTIONS})
        opts.update(dict.fromkeys(cls.SWITCHES.values(), False))
        seen: set[str] = set()
        i = 0
        while i < len(argv):
            a = argv[i]
            if a in ("--help", "-h"):
                opts["help"] = True
            elif a in cls.SWITCHES:
                opts[cls.SWITCHES[a]] = True
                seen.add(cls.SWITCHES[a])
            elif a in ("--remote-control", "--no-remote-control"):
                opts["remoteControl"] = a == "--remote-control"
                seen.add("remoteControl")
            elif a in cls.VALUE_OPTIONS:
                name = cls.VALUE_OPTIONS[a]
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError(f"{a} needs a value")
                seen.add(name)
                if name in cls.LIST_OPTIONS:
                    opts[name].append(argv[i])
                else:
                    opts[name] = argv[i]
            elif a.startswith("-"):
                raise LaunchError(f"unknown option {a}")
            elif opts["command"] is None:
                opts["command"] = a
            else:
                opts["keys"].append(a)
            i += 1
        if opts["help"]:
            return opts
        command = opts["command"]
        if command not in cls.COMMANDS:
            raise LaunchError(f"unknown command {command!r}" if command else f"give a command ({', '.join(cls.COMMANDS)})")
        for name in sorted(seen - cls.ALLOWED[command]):
            raise LaunchError(f"{command}: option for {name} does not apply")
        if not opts.get("parent"):
            raise LaunchError("--parent is required")
        wants_key = command in ("launch", "skip", "retry", "answer")
        if wants_key and len(opts["keys"]) != 1:
            raise LaunchError(f"{command} needs exactly one ticket key")
        if command == "pass" and not opts["keys"]:
            raise LaunchError("pass needs at least one ticket key")
        if command == "collect" and not opts["keys"] and not opts["failed"]:
            raise LaunchError("collect needs at least one ticket key or --failed")
        if command == "answer" and not opts["items"]:
            raise LaunchError("answer needs at least one --item")
        if "for" in opts and not opts["results"]:
            raise LaunchError("--for needs the results of the checks (--result)")
        if not wants_key and command not in ("pass", "collect") and opts["keys"]:
            raise LaunchError(f"{command} takes no ticket key")
        if "mode" in opts and opts["mode"] not in TicketProject.MODE_NAMES:
            raise LaunchError(f"mode must be one of {', '.join(TicketProject.MODE_NAMES)}, got {opts['mode']!r}")
        for name in ("max", "pollSeconds", "staleHours", "lostWatchMinutes"):
            if name in opts:
                opts[name] = cls._number(name, opts[name])
        return opts

    @classmethod
    def _number(cls, name: str, raw: str) -> float:
        try:
            value = float(raw)
        except ValueError:
            raise LaunchError(f"{name} must be a number, got {raw!r}") from None
        low, high = cls.LIMITS.get(name, (0, float("inf")))
        if not low <= value <= high or (name == "max" and value != int(value)):
            raise LaunchError(f"{name} must be {'a whole number ' if name == 'max' else ''}between {low:g} and {high:g}, got {raw}")
        return int(value) if name == "max" else value

    @staticmethod
    def _write(stream: Any) -> Callable[[str], None]:
        def write(line: str) -> None:
            stream.write(f"{line}\n")
            stream.flush()

        return write

    def __init__(
        self,
        *,
        env: Mapping[str, str],
        run: ProcessRunner.Run,
        gh_run: Callable[..., str],
        sleep: Callable[[float], None],
        now: Callable[[], datetime],
        is_alive: Callable[[int], bool],
        out: Callable[[str], None],
        err: Callable[[str], None],
    ) -> None:
        self.env = env
        self.run = run
        self.gh_run = gh_run
        self.sleep = sleep
        self.now = now
        self.is_alive = is_alive
        self.out = out
        self.err = err

    def _emit(self, payload: dict) -> None:
        self.out(json.dumps(payload))

    def _settings(self, config: Mapping, opts: Mapping) -> dict:
        """Flow settings: the config file's `flow` section over DEFAULTS, then the flags."""
        section = config.get("flow") if isinstance(config.get("flow"), Mapping) else {}
        merged = {name: section.get(name, default) for name, default in self.DEFAULTS.items()}
        merged.update({name: opts[name] for name in self.DEFAULTS if name in opts})
        return merged

    @staticmethod
    def _remote_control(opts: Mapping, config: Mapping) -> bool:
        """`--[no-]remote-control`, else `flow.remoteControl` (which defaults to the top-level `remoteControl`)."""
        if opts["remoteControl"] is not None:
            return opts["remoteControl"]
        flow = config.get("flow") or {}
        return flow.get("remoteControl", config.get("remoteControl", True))

    def _open_session(self, *, root: str, key: str, config: Mapping, parent: str | None, summary: str, mode: str | None = None, remote_control: bool, dry_run: bool) -> dict:
        """The launcher call: the summary names the ticket's worktree, the parent resolves `baseFromParent`.

        `parent` is None for a flow without a parent issue: the launcher leaves a configured `baseFromParent` to the session.
        """
        return TicketLauncher.launch_ticket(
            root=root,
            key=key,
            config=config,
            remote_control=remote_control,
            dry_run=dry_run,
            summary=summary or None,
            ticket_mode=mode,
            parent=parent,
            env=self.env,
            run=self.run,
            log=self.err,
        )

    def _github_set(self, parent: str, config: Mapping) -> GithubFlowSet | None:
        """The set `parent` names with a GitHub tracker, else None; a ticket key in `parent` is checked against `keyPattern`."""
        tracker = config["tracker"]
        if tracker and tracker["type"] == "github":
            flow_set = GithubFlowSet(parent)
            if flow_set.kind == "parent":
                TicketProject.check_key(parent, config)
            return flow_set
        if tracker or parent != FileCandidates.ALL:
            TicketProject.check_key(parent, config)
        return None

    def _github(self, project: TicketProject) -> GithubCandidates:
        root = str(project.root)
        origin = OriginRepo(root, self.run)
        return GithubCandidates(project, GithubIssues(origin.slug(), host=origin.host(), run=self.gh_run, cwd=root))

    def execute(self, opts: Mapping) -> int:
        command = opts["command"]
        cwd = opts.get("cwd") or os.getcwd()
        root = TicketProject.find_root(cwd=cwd, run=self.run)
        project = TicketProject(root, self.run)
        notice = None if opts.get("dryRun") else project.ensure_config()
        config = project.read_config()
        for line in (notice, project.config_notice):
            if line:
                self.err(line)
        flow_set = self._github_set(opts["parent"], config)
        settings = self._settings(config, opts)
        state = FlowState(
            directory=FlowState.flow_dir(root=root, run=self.run),
            parent=flow_set.name if flow_set else opts["parent"],
            file_stem=flow_set.file_stem if flow_set else None,
            now=self.now,
            is_alive=self.is_alive,
            max_runs=int(settings["max"]),
        )
        observer = FlowObserver(project, run=self.gh_run)
        if command == "wait":
            return self._wait(state, project, flow_set, observer, config, settings, opts)
        for key in (*opts["keys"], *([opts["for"]] if "for" in opts else [])):
            TicketProject.check_key(key, config)
            if flow_set and not GithubFlowSet.ISSUE_KEY.fullmatch(key):
                raise FlowError(f"{key} does not name a GitHub issue; use GH-<n>")
        if command == "status":
            return self._status(state, observer, config, opts)
        if command == "candidates":
            return self._github_candidates(state, project, flow_set, config) if flow_set else self._candidates(state, project, observer, config)
        if command == "launch":
            if flow_set:
                self._github(project).check_launch(int(opts["keys"][0].removeprefix("GH-")))
            parent = state.parent if flow_set is None or flow_set.kind == "parent" else None
            return self._launch(state, project, config, opts, root, parent)
        if command == "pass":
            return self._pass(state, opts)
        if command == "preflight":
            return self._preflight(state, project, config, opts)
        if command == "requirements":
            return self._requirements(state, project, flow_set, observer, config, opts)
        if command == "collect":
            return self._collect(state, project, config, opts)
        if command == "answer":
            return self._answer(state, project, config, opts)
        return self._change(state, command, opts)

    def _ready_keys(self, state: FlowState, project: TicketProject, flow_set: GithubFlowSet | None, observer: FlowObserver, config: Mapping) -> list[str]:
        """The ready tickets of a file or GitHub flow, read anew; unlike in `candidates`, a failed fetch raises."""
        if flow_set:
            return self._github(project).ready_keys(flow_set=flow_set, config=config, state=state)
        origin = OriginTickets(project, config)
        origin.fetch()
        return FileCandidates(project, auto_merged=observer.auto_merged, origin=origin).ready_keys(parent=state.parent, config=config, state=state)

    def _source(self, project: TicketProject, flow_set: GithubFlowSet | None, observer: FlowObserver, config: Mapping, settings: Mapping) -> SourceWatch:
        """The source check of a wait; only the driver session can query Jira."""
        readable = flow_set is not None or not config["tracker"]
        return SourceWatch(
            (lambda state: self._ready_keys(state, project, flow_set, observer, config)) if readable else None,
            seconds=max(settings["sourcePollSeconds"], settings["pollSeconds"]),
            started=self.now(),
            log=self.err,
        )

    def _wait(
        self, state: FlowState, project: TicketProject, flow_set: GithubFlowSet | None, observer: FlowObserver, config: Mapping, settings: Mapping, opts: Mapping
    ) -> int:
        watch_new = opts["watch"] or bool((config.get("flow") or {}).get("watchNew"))
        if not watch_new and not state.exists():
            raise FlowError(f"no flow state for {state.parent}; run status or launch first")
        if "max" in opts:
            with state.transaction():
                state.max = opts["max"]
                state.save()
        source = self._source(project, flow_set, observer, config, settings)
        result = FlowWaiter(observer, sleep=self.sleep, log=self.err, source=source).wait(
            state=state,
            config=config,
            poll_seconds=settings["pollSeconds"],
            stale_hours=settings["staleHours"],
            lost_watch_minutes=settings["lostWatchMinutes"],
            watch_new=watch_new,
        )
        self._emit(result)
        return self.EXIT[result["outcome"]]

    def _status(self, state: FlowState, observer: FlowObserver, config: Mapping, opts: Mapping) -> int:
        """Observes and saves; when another process holds the lock, reports without saving."""
        try:
            state.acquire()
            locked = True
        except FlowError as error:
            self.err(f"not saving: {error}")
            locked = False
        try:
            existed = state.load()
            if "max" in opts:
                state.max = opts["max"]
            report = observer.observe(state, config=config, candidates=opts["candidates"])
            save = locked and (existed or "max" in opts)
            if save:
                state.save()
        finally:
            if locked:
                state.release()
        tickets = {key: {**ticket, "mode": ticket.get("mode") or "-", **({"changedAt": report["observations"][key]["changedAt"], "heartbeatAt": report["observations"][key]["heartbeatAt"]} if key in report["observations"] else {})} for key, ticket in state.tickets.items()}
        self._emit(
            {
                "command": "status",
                "parent": state.parent,
                "new": not existed,
                "saved": save,
                "max": state.max,
                "slotsUsed": report["slotsUsed"],
                "freeSlots": report["freeSlots"],
                "tickets": tickets,
                "seen": state.seen,
                "foreign": report["foreign"],
                "lastPick": state.picks[-1] if state.picks else None,
                "preflight": {"checks": state.preflight},
                "runLast": state.run_last,
                "dependencies": state.dependencies,
                "errors": report["errors"],
            }
        )
        return 0

    def _candidates(self, state: FlowState, project: TicketProject, observer: FlowObserver, config: Mapping) -> int:
        """File-based flow only: fetches the base, reads the ticket files and the flow state, writes no flow state."""
        if config["tracker"]:
            raise FlowError("candidates lists ticket files or GitHub issues; with a jira tracker the driver runs flow.jql instead")
        state.load()
        origin = OriginTickets(project, config)
        problem = self._fetch(origin)
        if problem:
            self.err(f"warning: {problem}")
        tickets = FileCandidates(project, auto_merged=observer.auto_merged, origin=origin).list(parent=state.parent, config=config, state=state)
        self._emit(
            {
                "command": "candidates",
                "parent": state.parent,
                "ticketsDir": config["ticketsDir"],
                "tickets": tickets,
                "ready": [t["key"] for t in tickets if t["ready"]],
            }
        )
        return 0

    def _fetch(self, origin: OriginTickets) -> str | None:
        """Fetches the base branch; a failure is only a message, and the last fetched state is used."""
        try:
            origin.fetch()
        except LaunchError as error:
            return f"git fetch origin {origin.base.name} failed ({' '.join(str(error).split())}); using the last fetched {origin.ref}"
        return None

    def _github_candidates(self, state: FlowState, project: TicketProject, flow_set: GithubFlowSet, config: Mapping) -> int:
        """Reads the issues of the set and the flow state, writes nothing."""
        state.load()
        github = self._github(project)
        source = github.issues.source(flow_set)
        tickets = github.list(flow_set=flow_set, config=config, state=state)
        self._emit(
            {
                "command": "candidates",
                "parent": state.parent,
                "host": github.issues.host,
                "repo": github.issues.repo,
                "source": source,
                "tickets": tickets,
                "ready": [t["key"] for t in tickets if t["ready"]],
            }
        )
        return 0

    def _launch(self, state: FlowState, project: TicketProject, config: Mapping, opts: Mapping, root: str, parent: str | None) -> int:
        key = opts["keys"][0]
        summary, reason, mode = opts.get("summary", ""), opts.get("reason", ""), opts.get("mode")

        def attempt() -> dict:
            if "max" in opts:
                state.max = opts["max"]
            if key in state.tickets:
                raise FlowError(f"{key} is already in the flow of {state.parent} ({state.tickets[key]['status']}); --retry only frees skipped or aborted tickets")
            if project.find_run(key=key, config=config) is not None:
                raise FlowError(f"{key} already has a run; open it with /ticket {key} --resume")
            return self._open_session(root=root, key=key, config=config, parent=parent, summary=summary, mode=mode, remote_control=self._remote_control(opts, config), dry_run=opts["dryRun"])

        if opts["dryRun"]:
            state.load()  # reads only: a dry run takes no lock and writes nothing
            planned = attempt()
            self._emit({"command": "launch", "parent": state.parent, "key": key, "dryRun": True, "launched": False, "plan": planned})
            return 0
        with state.transaction():
            result = attempt()
            worktree = result.get("worktree")
            state.add_launched(key, summary=summary, reason=reason, worktree=worktree.get("path") if isinstance(worktree, Mapping) else None, mode=mode)
            state.record_pick(key=key, reason=reason or "launched")
            state.save()
        self._emit({"command": "launch", "parent": state.parent, "key": key, "dryRun": False, "launched": result["launched"], "mode": result["mode"], "cwd": result.get("cwd"), "title": result.get("title")})
        return 0

    def _change(self, state: FlowState, command: str, opts: Mapping) -> int:
        key = opts["keys"][0]
        with state.transaction():
            if command == "skip":
                state.skip(key, opts.get("reason", ""))
                changed = True
            else:
                changed = state.retry(key)
                if not changed:
                    raise FlowError(f"{key} is not skipped, aborted or passed over in the flow of {state.parent}")
            state.save()
        self._emit({"command": command, "parent": state.parent, "key": key, "ok": changed})
        return 0

    def _pass(self, state: FlowState, opts: Mapping) -> int:
        """Records the keys as passed over; a key that is in the flow refuses the whole call."""
        keys = opts["keys"]
        with state.transaction():
            for key in keys:
                if key in state.tickets:
                    raise FlowError(f"{key} is already in the flow of {state.parent} ({state.tickets[key]['status']})")
            for key in keys:
                state.mark_seen(key, by="passed", reason=opts.get("reason", ""))
            state.save()
        self._emit({"command": "pass", "parent": state.parent, "keys": keys, "ok": True})
        return 0

    def _preflight(self, state: FlowState, project: TicketProject, config: Mapping, opts: Mapping) -> int:
        """Without results lists the checks and writes no flow state; with them records the pass. Runs no check.

        `stops` are the failed checks that stop the ticket of `--for`: only with `mode: "full"` can that be fewer than all.
        """
        checks = PreflightChecks(project, config).list()
        settings = config["flow"]["preflight"]
        head = {"command": "preflight", "parent": state.parent}
        if not opts["results"]:
            self._emit({**head, "mode": settings["mode"], "timeoutSeconds": settings["timeoutSeconds"], "checks": checks})
            return 0
        results = PreflightResults(checks, opts["results"], settings["timeoutSeconds"])
        with state.transaction():
            state.record_preflight(results.pairs())
            state.save()
        failed = results.failed()
        judged = RequirementsPass(project, config, state).result(opts["for"]) if "for" in opts and settings["mode"] == "full" else None
        self._emit({**head, "ok": not failed, "checks": state.preflight, "failed": failed, "stops": results.stops(judged)})
        return 0

    def _requirements(
        self, state: FlowState, project: TicketProject, flow_set: GithubFlowSet | None, observer: FlowObserver, config: Mapping, opts: Mapping
    ) -> int:
        """Lists the tickets to read; unless it is a dry run, saves the listing and writes the input files. Starts no agent."""
        settings, dry_run = config["flow"]["preflight"], opts["dryRun"]
        head = {
            "command": "requirements",
            "parent": state.parent,
            "mode": settings["mode"],
            "dryRun": dry_run,
            "parallel": settings["parallel"],
            "model": config["models"]["preflight"],
        }
        if settings["mode"] != "full":
            self._emit({**head, **RequirementsPass.NOTHING})
            return 0
        jira = flow_set is None and bool(config["tracker"])
        if jira != ("tickets" in opts):
            raise FlowError("requirements needs --tickets in a Jira flow: only the driver session can query Jira" if jira else "--tickets is for a Jira flow only")
        origin = None if flow_set or jira else OriginTickets(project, config)
        # A dry run changes nothing in the git dir, so it uses origin/<base> as last fetched.
        problem = self._fetch(origin) if origin and not dry_run else None
        if dry_run:
            state.load()
        with nullcontext() if dry_run else state.transaction():
            tickets = self._requirements_tickets(state, project, flow_set, observer, origin, config, opts)
            listing = RequirementsPass(project, config, state).list(
                tickets, refresh=opts["refresh"], before_launch=opts["beforeLaunch"], dry_run=dry_run
            )
        listing["warnings"] = [*([problem] if problem else []), *listing["warnings"]]
        self._emit({**head, **listing})
        return 0

    def _requirements_tickets(
        self,
        state: FlowState,
        project: TicketProject,
        flow_set: GithubFlowSet | None,
        observer: FlowObserver,
        origin: OriginTickets | None,
        config: Mapping,
        opts: Mapping,
    ) -> list[RequirementsTicket]:
        """Every ticket of the flow, in pick order. In a Jira flow the driver filtered; a ticket in the flow state never passes."""
        if flow_set:
            return self._github(project).sources(flow_set=flow_set, config=config, state=state)
        if origin:
            return FileCandidates(project, auto_merged=observer.auto_merged, origin=origin).sources(parent=state.parent, config=config, state=state)
        tickets = [
            ticket._replace(
                eligible=ticket.eligible and ticket.key not in state.tickets,
                done=ticket.done or state.tickets.get(ticket.key, {}).get("status") == "merged",
            )
            for ticket in JiraTicketsFile(opts["tickets"], config).tickets()
        ]
        return sorted(tickets, key=lambda ticket: ticket.key in state.run_last)

    def _collect(self, state: FlowState, project: TicketProject, config: Mapping, opts: Mapping) -> int:
        """Accepts or refuses the results of one batch of agents; a refusal is no failure of the command."""
        requirements = RequirementsPass(project, config, state)
        state.acquire()
        try:
            try:
                state.load()
            except (FlowError, RecursionError) as error:  # it was readable when the agents started
                raise requirements.discard(error) from error
            collected = requirements.collect(opts["keys"], opts["failed"])
        finally:
            state.release()
        self._emit({"command": "collect", "parent": state.parent, **collected})
        return 0

    def _answer(self, state: FlowState, project: TicketProject, config: Mapping, opts: Mapping) -> int:
        with state.transaction():
            answered = RequirementsPass(project, config, state).answer(opts["keys"][0], opts["items"])
        self._emit({"command": "answer", "parent": state.parent, **answered})
        return 0

    @classmethod
    def main(
        cls,
        argv: Sequence[str] | None = None,
        *,
        env: Mapping[str, str] | None = None,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        gh_run: Callable[..., str] = PrClient.default_run,
        sleep: Callable[[float], None] = FlowWaiter._default_sleep,
        now: Callable[[], datetime] = FlowState._default_now,
        is_alive: Callable[[int], bool] = FlowState._default_is_alive,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
    ) -> int:
        """Runs the CLI; returns the exit code."""
        argv = sys.argv[1:] if argv is None else argv
        out = out or cls._write(sys.stdout)
        err = err or cls._write(sys.stderr)
        try:
            opts = cls.parse_args(argv)
        except LaunchError as error:
            out(json.dumps({"outcome": "usage", "message": str(error)}))
            err(cls.USAGE)
            return 2
        if opts["help"]:
            out(cls.USAGE)
            return 0
        cli = cls(
            env=os.environ if env is None else env, run=run, gh_run=gh_run, sleep=sleep, now=now, is_alive=is_alive, out=out, err=err
        )
        try:
            return cli.execute(opts)
        except (FlowError, LaunchError, OSError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 1


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `FlowCli.main`."""
    return FlowCli.main(argv, **kwargs)
