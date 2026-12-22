"""Command line of the maintenance sessions (retrospective, CLAUDE.md review, bootstrap).

    maint.py due [--kind K] [--fetch]
    maint.py corpus --kind K [--from SHA] [--to SHA]
    maint.py record --kind K --report PATH [--tickets KEY,KEY] [--n N] [--changed PATH,PATH | --report-only] [--base-commit SHA]
    maint.py finish --kind K --outcome no-change|failed [--base-commit SHA]
    maint.py pr --kind K --url URL
    maint.py status
    maint.py audit [--window N]
    maint.py check-claude-md [--report PATH] [--budget N] [--base-commit SHA]
    maint.py merged-prs
    maint.py config-proposal [--proposal FILE [--apply KEY,KEY]]
    maint.py telemetry --kind K --outcome delivered|no-change|failed [--delivery pr|merge] --corpus FILE --base-commit SHA

Every command but `audit` prints JSON on stdout (diagnostics go to stderr): `due` and `status` one line per kind, the
others one document. `audit` prints a Markdown table; it reads the run records of `origin/<base>` and writes nothing.
Usage errors print `{"outcome": "usage"}` and exit 2; other failures print `{"outcome": "error"}` and exit 1.
`check-claude-md` exits 1 with `{"outcome": "rejected"}` when the review's change breaks a rule; it writes nothing.
`merged-prs` writes nothing and exits 0 also when `gh` cannot answer; `config-proposal` writes the config only with `--apply`.
`telemetry` sends the anonymous event of the closing session once and exits 0, also when the send fails (one `warning:` line
on stderr); while telemetry is off it does nothing.
"""

import json
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.audit.audit_records import AuditRecords
from gated_dev.audit.scaffolding_audit import ScaffoldingAudit
from gated_dev.audit.step_audit import StepAudit
from gated_dev.flow_error import FlowError
from gated_dev.git_common_dir import GitCommonDir
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.claude_md_check import ClaudeMdCheck
from gated_dev.maint.claude_md_targets import ClaudeMdTargets
from gated_dev.maint.config_proposal import ConfigProposal
from gated_dev.maint.due_check import DueCheck
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_kinds import MaintKinds
from gated_dev.maint.maint_log import MaintLog
from gated_dev.maint.maint_state import MaintState
from gated_dev.maint.merged_prs import MergedPrs
from gated_dev.maint.ticket_corpus import TicketCorpus
from gated_dev.process_runner import ProcessRunner
from gated_dev.run_record.run_record import RunRecord
from gated_dev.telemetry.maint_telemetry import MaintTelemetry
from gated_dev.telemetry.telemetry import Telemetry
from gated_dev.telemetry.telemetry_error import TelemetryError
from gated_dev.telemetry.telemetry_sink import TelemetrySink
from gated_dev.watch.pr_client import PrClient


class MaintCli:
    """Parses the arguments and runs one maintenance command."""

    COMMANDS = (
        "due", "corpus", "record", "finish", "pr", "status", "audit", "check-claude-md", "merged-prs", "config-proposal", "telemetry",
    )
    PLUGIN_JSON = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"
    VALUE_OPTIONS: ClassVar[dict[str, str]] = {
        "--kind": "kind",
        "--from": "from",
        "--to": "to",
        "--report": "report",
        "--tickets": "tickets",
        "--n": "n",
        "--changed": "changed",
        "--base-commit": "baseCommit",
        "--outcome": "outcome",
        "--url": "url",
        "--budget": "budget",
        "--window": "window",
        "--proposal": "proposal",
        "--apply": "apply",
        "--delivery": "delivery",
        "--corpus": "corpus",
        "--cwd": "cwd",
    }
    BOOLEAN_OPTIONS: ClassVar[dict[str, str]] = {"--fetch": "fetch", "--report-only": "reportOnly"}
    FLAGS: ClassVar[dict[str, str]] = {name: flag for flag, name in {**VALUE_OPTIONS, **BOOLEAN_OPTIONS}.items()}
    ALLOWED: ClassVar[dict[str, frozenset[str]]] = {
        "due": frozenset(("kind", "fetch", "cwd")),
        "corpus": frozenset(("kind", "from", "to", "cwd")),
        "record": frozenset(("kind", "report", "tickets", "n", "changed", "reportOnly", "baseCommit", "cwd")),
        "finish": frozenset(("kind", "outcome", "baseCommit", "cwd")),
        "pr": frozenset(("kind", "url", "cwd")),
        "status": frozenset(("cwd",)),
        "audit": frozenset(("window", "cwd")),
        "check-claude-md": frozenset(("report", "budget", "baseCommit", "cwd")),
        "merged-prs": frozenset(("cwd",)),
        "config-proposal": frozenset(("proposal", "apply", "cwd")),
        "telemetry": frozenset(("kind", "outcome", "delivery", "corpus", "baseCommit", "cwd")),
    }
    REQUIRED: ClassVar[dict[str, tuple[str, ...]]] = {
        "corpus": ("kind",),
        "record": ("kind", "report"),
        "finish": ("kind", "outcome"),
        "pr": ("kind", "url"),
        "telemetry": ("kind", "outcome", "corpus", "baseCommit"),
    }
    ENTRY_OPTIONS: ClassVar[dict[str, tuple[str, ...]]] = {"retro": ("tickets", "n"), "claudeMd": ("changed",)}
    """The options of `record` that fill the extra fields of a log key's entries."""
    ENTRY_REQUIRED: ClassVar[dict[str, tuple[str, ...]]] = {"retro": ("tickets",), "claudeMd": ("changed",)}
    ENTRY_FLAGS: ClassVar[dict[str, tuple[str, ...]]] = {"claudeMd": ("reportOnly",)}
    """The flags of `record` a log key takes; `reportOnly` stands in for `changed` and records `changed: []`."""
    FINISH_OUTCOMES = ("no-change", "failed")
    COMMIT = re.compile(r"[0-9a-fA-F]{7,40}")

    USAGE = """Usage: maint.py <command> [options]

    due     [--kind K] [--fetch]             is a maintenance session due? one JSON line per kind
    corpus  --kind K [--from SHA] [--to SHA] the completed tickets of the window (--from: a count kind only;
                                             bootstrap has no window)
    record  --kind K --report PATH [--tickets KEY,KEY] [--n N] [--changed PATH,PATH | --report-only] [--base-commit SHA]
                                             append the run to <workflowDir>/maint/log.json (in a maint/K-* worktree)
                                             and mark the run delivered; retro needs --tickets, claude-md --changed
                                             or --report-only (no CLAUDE.md changed: the entry gets changed: []),
                                             bootstrap only --report
    finish  --kind K --outcome no-change|failed [--base-commit SHA]
                                             end the run in the local state only (the log is not touched)
    pr      --kind K --url URL               remember the PR of the current run
    status                                   last run, running launch and open PR of every kind
    audit   [--window N]                     what each stage, mode and tier changed, from the run records on
                                             origin/<base>: a Markdown table, not JSON; writes nothing
    check-claude-md [--report PATH] [--budget N] [--base-commit SHA]
                                             check the CLAUDE.md review's change in this worktree against the merge
                                             base with origin/<base> (or --base-commit); exit 1 when rejected
    merged-prs                               the last bootstrap.prs pull requests merged into <base>, with their review
                                             comments; without a working gh: available false, one warning, exit 0
    config-proposal [--proposal FILE [--apply KEY,KEY]]
                                             setupCommand, formatCommand, riskPaths, modeRules and design.paths next to
                                             the values FILE proposes; --apply writes the named keys into the config
    telemetry --kind K --outcome delivered|no-change|failed [--delivery pr|merge] --corpus FILE --base-commit SHA
                                             send the anonymous event of the closing session, once, to the collector of
                                             the `telemetry` config (in a maint/K-* worktree); delivered needs --delivery

      --kind K          retro, claude-md or bootstrap
      --fetch           (due) run git fetch origin <base> first; a failure only warns on stderr
      --budget N        lines a target may grow by, net (default 40)
      --window N        (audit) runs of a step that are looked at and that `no-effect` needs (default 10)
      --cwd DIR         a directory inside the repository (default: current)"""

    def __init__(
        self,
        *,
        env: Mapping[str, str],
        run: ProcessRunner.Run,
        gh_run: Callable[..., str],
        now: Callable[[], datetime],
        is_alive: Callable[[int], bool],
        out: Callable[[str], None],
        err: Callable[[str], None],
        kinds: MaintKinds | None = None,
        sink: Callable[[str], TelemetrySink] = TelemetrySink,
    ) -> None:
        self.sink = sink
        self.env = env
        self.run = run
        self.gh_run = gh_run
        self.now = now
        self.is_alive = is_alive
        self.out = out
        self.err = err
        self.kinds = kinds if kinds is not None else MaintKinds()
        self.root = ""

    def parse_args(self, argv: Sequence[str]) -> dict[str, Any]:
        """Raises LaunchError with a usage message."""
        opts: dict[str, Any] = {"command": None, "help": False}
        seen: set[str] = set()
        i = 0
        while i < len(argv):
            arg = argv[i]
            if arg in ("--help", "-h"):
                opts["help"] = True
            elif arg in self.BOOLEAN_OPTIONS:
                seen.add(self.BOOLEAN_OPTIONS[arg])
                opts[self.BOOLEAN_OPTIONS[arg]] = True
            elif arg in self.VALUE_OPTIONS:
                i += 1
                if i >= len(argv) or not argv[i] or argv[i].startswith("--"):
                    raise LaunchError(f"{arg} needs a value")
                seen.add(self.VALUE_OPTIONS[arg])
                opts[self.VALUE_OPTIONS[arg]] = argv[i]
            elif arg in self.BOOLEAN_OPTIONS:
                seen.add(self.BOOLEAN_OPTIONS[arg])
                opts[self.BOOLEAN_OPTIONS[arg]] = True
            elif arg.startswith("-"):
                raise LaunchError(f"unknown option {arg}")
            elif opts["command"] is None:
                opts["command"] = arg
            else:
                raise LaunchError(f"unexpected argument {arg!r}")
            i += 1
        if opts["help"]:
            return opts
        command = opts["command"]
        if command not in self.COMMANDS:
            raise LaunchError(f"unknown command {command!r}" if command else f"give a command ({', '.join(self.COMMANDS)})")
        allowed = set(self.ALLOWED[command])
        kind = opts.get("kind")
        if kind is not None:
            self._check_kind(kind)
            if command == "record":
                key = self.kinds.log_key(kind)
                allowed &= {"kind", "report", "baseCommit", "cwd", *self.ENTRY_OPTIONS.get(key, ()), *self.ENTRY_FLAGS.get(key, ())}
            if command == "corpus" and self.kinds.spec(kind).get("once"):
                raise LaunchError(f"corpus: the {kind} kind has no ticket window")
            if command == "corpus" and self.kinds.spec(kind)["id"] != "number":
                allowed -= {"from"}
        for name in sorted(seen - allowed):
            raise LaunchError(f"{command}{f' --kind {kind}' if kind and command in ('record', 'corpus') else ''}: {self.FLAGS[name]} does not apply")
        for name in self.REQUIRED.get(command, ()):
            if name not in opts:
                raise LaunchError(f"{command} needs {self.FLAGS[name]}")
        if command == "record" and opts.get("reportOnly"):
            if "changed" in opts:
                raise LaunchError("record: --report-only and --changed exclude each other")
        elif command == "record":
            for name in self.ENTRY_REQUIRED.get(self.kinds.log_key(kind), ()):
                if name not in opts:
                    raise LaunchError(f"record --kind {kind} needs {self.FLAGS[name]}")
        self._check_values(command, opts)
        return opts

    def _check_kind(self, kind: str) -> None:
        try:
            self.kinds.spec(kind)
        except MaintError as error:
            raise LaunchError(str(error)) from None

    def _check_values(self, command: str, opts: dict[str, Any]) -> None:
        if "report" in opts and (os.path.isabs(opts["report"]) or ".." in re.split(r"[\\/]", opts["report"])):
            raise LaunchError("--report must be a relative path inside the repo")
        if "n" in opts:
            if not re.fullmatch(r"[0-9]+", opts["n"]) or int(opts["n"]) < 1:
                raise LaunchError(f"--n must be a positive integer, got {opts['n']!r}")
            opts["n"] = int(opts["n"])
        if "window" in opts:
            if not re.fullmatch(r"[0-9]+", opts["window"]) or int(opts["window"]) < 1:
                raise LaunchError(f"--window must be a positive integer, got {opts['window']!r}")
            opts["window"] = int(opts["window"])
        if "budget" in opts:
            if not re.fullmatch(r"[0-9]+", opts["budget"]):
                raise LaunchError(f"--budget must be a non-negative integer, got {opts['budget']!r}")
            opts["budget"] = int(opts["budget"])
        if "apply" in opts and "proposal" not in opts:
            raise LaunchError("config-proposal: --apply needs --proposal")
        for name in ("tickets", "changed", "apply"):
            if name in opts:
                opts[name] = [item.strip() for item in opts[name].split(",") if item.strip()]
                if not opts[name]:
                    raise LaunchError(f"{self.FLAGS[name]} needs at least one value")
        for name in ("baseCommit", "from", "to"):
            if name in opts and not self.COMMIT.fullmatch(opts[name]):
                raise LaunchError(f"{self.FLAGS[name]} must be a commit hash (7 to 40 hex characters), got {opts[name]!r}")
        if command == "finish" and opts["outcome"] not in self.FINISH_OUTCOMES:
            raise LaunchError(f"--outcome must be no-change or failed (record marks a run delivered), got {opts['outcome']!r}")
        if command == "telemetry":
            self._check_close(opts)
        if "url" in opts and PrClient.parse_pr_url(opts["url"]) is None:
            raise LaunchError(f"--url must be a pull request URL, got {opts['url']!r}")

    def _check_close(self, opts: Mapping[str, Any]) -> None:
        """How the session of `telemetry` closed: an outcome, and a delivery exactly when something was delivered."""
        outcome, delivery = opts["outcome"], opts.get("delivery")
        if outcome not in MaintState.OUTCOMES:
            raise LaunchError(f"--outcome must be delivered, no-change or failed, got {outcome!r}")
        if outcome != "delivered":
            if delivery is not None:
                raise LaunchError("--delivery applies only to --outcome delivered")
        elif delivery is None:
            raise LaunchError("telemetry --outcome delivered needs --delivery")
        elif delivery not in RunRecord.DELIVERIES:
            raise LaunchError(f"--delivery must be pr or merge, got {delivery!r}")

    def execute(self, opts: Mapping[str, Any]) -> int:
        command = opts["command"]
        cwd = opts.get("cwd") or os.getcwd()
        self.root = TicketProject.find_root(cwd=cwd, run=self.run)
        project = TicketProject(self.root, self.run)
        notice = project.ensure_config() if command in ("record", "finish", "pr") else None
        config = project.read_config()
        for line in (notice, project.config_notice):
            if line:
                self.err(line)
        if command == "telemetry":
            return self._telemetry(config, opts, cwd)
        base = BaseBranch(self.root, self.run, project.resolve_base(ticket={}, config=config))
        if command == "audit":
            return self._audit(base, config, opts)
        if command == "check-claude-md":
            return self._check_claude_md(base, config, opts, cwd)
        if command == "merged-prs":
            return self._merged_prs(base, config)
        if command == "config-proposal":
            return self._config_proposal(project, opts)
        state = self._state()
        if command == "pr":
            return self._pr(state, opts)
        if command == "record":
            return self._record(state, base, config, opts, cwd)
        if command == "finish":
            return self._finish(state, base, opts)
        if command == "due" and opts.get("fetch"):
            self._fetch(base)
        state.load()
        log = self._base_log(base, config)
        corpus = TicketCorpus(base, config["ticketsDir"])
        due = DueCheck(kinds=self.kinds, config=config, log=log, state=state, corpus=corpus, now=self.now, pr_state=self._pr_state, err=self.err)
        if command == "due":
            return self._due(due, opts)
        if command == "corpus":
            return self._corpus(due, base, corpus, opts)
        return self._status(due, log, state)

    def _state(self) -> MaintState:
        return MaintState(directory=GitCommonDir(self.root, self.run, MaintError).join("gated-dev", "maint"), now=self.now, is_alive=self.is_alive)

    def _telemetry(self, config: Mapping[str, Any], opts: Mapping[str, Any], cwd: str) -> int:
        """Sends the event of the closing session; a failed send is one warning and exit 0."""
        telemetry = Telemetry(
            config["telemetry"],
            directory=GitCommonDir(self.root, self.run, TelemetryError).join("gated-dev", "telemetry"),
            env=self.env,
            now=self.now,
            is_alive=self.is_alive,
            sink=self.sink,
        )
        result = MaintTelemetry(
            telemetry=telemetry,
            run=self.run,
            cwd=cwd,
            branch=self._branch(cwd),
            config=config,
            kind=opts["kind"],
            outcome=opts["outcome"],
            delivery=opts.get("delivery"),
            corpus=opts["corpus"],
            base_commit=opts["baseCommit"],
            state=self._state(),
            plugin_json=self.PLUGIN_JSON,
            now=self.now,
            kinds=self.kinds,
        ).send()
        if result["outcome"] == "failed":
            self.err(f"warning: telemetry not sent: {result['reason']}")
        self._emit({"command": "telemetry", "kind": opts["kind"], **result})
        return 0

    def _fetch(self, base: BaseBranch) -> None:
        """Brings `origin/<base>` up to date; a failure is one warning and the check goes on with the local copy."""
        try:
            self.run("git", ["-C", self.root, "fetch", "origin", base.name])
        except LaunchError as error:
            self.err(f"warning: git fetch origin {base.name} failed ({' '.join(str(error).split())}); using the local copy of {base.ref}")

    def _emit(self, payload: Mapping[str, Any]) -> None:
        self.out(json.dumps(payload))

    def _names(self, opts: Mapping[str, Any]) -> list[str]:
        return [opts["kind"]] if opts.get("kind") else list(self.kinds.names())

    def _base_log(self, base: BaseBranch, config: Mapping[str, Any]) -> MaintLog:
        path = f"{config['workflowDir']}/{MaintLog.RELATIVE_PATH}"
        return MaintLog(base.show(path), source=f"{base.ref}:{path}", kinds=self.kinds)

    def _pr_state(self, url: str) -> str | None:
        """The state `gh` reports for the PR at `url` (`OPEN`, `MERGED`, `CLOSED`), or None when it cannot say."""
        try:
            state = json.loads(self.gh_run("gh", ["pr", "view", url, "--json", "state"], cwd=self.root)).get("state")
        except (RuntimeError, OSError, ValueError, AttributeError):
            return None
        return state if isinstance(state, str) else None

    def _due(self, due: DueCheck, opts: Mapping[str, Any]) -> int:
        for kind in self._names(opts):
            self._emit(due.check(kind))
        return 0

    def _corpus(self, due: DueCheck, base: BaseBranch, corpus: TicketCorpus, opts: Mapping[str, Any]) -> int:
        kind = opts["kind"]
        window = due.window(kind)
        end = base.resolve(opts.get("to"))
        document: dict[str, Any] = {"kind": kind, "baseRef": base.ref}
        if "from" in window:
            start = base.resolve(opts["from"]) if "from" in opts else window["from"]
            document.update({"from": start, "to": end, "tickets": corpus.tickets(from_commit=start, to=end)})
        else:
            since = window["since"]
            document.update({"since": since, "to": end, "tickets": corpus.tickets(since=datetime.fromisoformat(since), to=end)})
        self._emit(document)
        return 0

    def _audit(self, base: BaseBranch, config: Mapping[str, Any], opts: Mapping[str, Any]) -> int:
        """Prints the table of the finished tickets on `origin/<base>`; reads only, writes nothing."""
        tickets = AuditRecords(base, TicketCorpus(base, config["ticketsDir"]), self.err).tickets()
        for line in ScaffoldingAudit(tickets, opts.get("window", StepAudit.WINDOW)).table().splitlines():
            self.out(line)
        return 0

    def _status(self, due: DueCheck, log: MaintLog, state: MaintState) -> int:
        for kind in self.kinds.names():
            entry = state.kind(kind)
            self._emit(
                {
                    "kind": kind,
                    "enabled": bool(due.settings(kind).get("enabled", True)),
                    "log": log.last(kind),
                    "state": {"launch": entry["launch"], "finished": entry["finished"], "covered": entry["covered"], "prUrl": entry["prUrl"]},
                    "running": due.running(kind) is not None,
                    "staleLaunch": (state.stale_launch(kind) or {}).get("launchedAt"),
                    "prOpen": due.pr_open(kind),
                }
            )
        return 0

    def _pr(self, state: MaintState, opts: Mapping[str, Any]) -> int:
        with state.transaction():
            state.set_pr(opts["kind"], opts["url"])
            state.save()
        self._emit({"command": "pr", "kind": opts["kind"], "prUrl": opts["url"]})
        return 0

    def _finish(self, state: MaintState, base: BaseBranch, opts: Mapping[str, Any]) -> int:
        kind = opts["kind"]
        with state.transaction():
            running = state.running(kind)
            commit = opts.get("baseCommit") or (running["baseCommit"] if running else base.head())
            state.record_finish(kind, outcome=opts["outcome"], base_commit=commit)
            state.save()
        self._emit({"command": "finish", "kind": kind, "outcome": opts["outcome"], "baseCommit": commit})
        return 0

    def _check_claude_md(self, base: BaseBranch, config: Mapping[str, Any], opts: Mapping[str, Any], cwd: str) -> int:
        """Runs `ClaudeMdCheck` in the worktree of `cwd` against the merge base with `origin/<base>`; reads only, writes nothing."""
        top = str(self.run("git", ["-C", cwd, "rev-parse", "--show-toplevel"]).stdout).strip()
        head = base.head()
        if "baseCommit" in opts:
            commit = base.resolve(opts["baseCommit"])
        else:
            try:
                commit = str(self.run("git", ["-C", top, "merge-base", "HEAD", head]).stdout).strip()
            except LaunchError:
                raise MaintError(f"HEAD of {top} has no common commit with {base.ref}; give --base-commit") from None
        found = ClaudeMdTargets(top, self.run, config, base).resolve(commit)
        budget = opts.get("budget", ClaudeMdCheck.BUDGET)
        log_path = f"{config['workflowDir'].strip('/')}/{MaintLog.RELATIVE_PATH}"
        result = ClaudeMdCheck(
            worktree=top, run=self.run, base_commit=commit, targets=found["targets"], log_path=log_path, report=opts.get("report"), budget=budget
        ).run()
        self._emit(
            {
                "command": "check-claude-md",
                "outcome": result["outcome"],
                "baseRef": base.ref,
                "baseCommit": commit,
                "budget": budget,
                "targets": found["targets"],
                "missingTargets": found["missing"],
                **{name: result[name] for name in ("changed", "changedTargets", "problems", "report", "prBody")},
            }
        )
        return 0 if result["outcome"] == "ok" else 1

    def _merged_prs(self, base: BaseBranch, config: Mapping[str, Any]) -> int:
        limit = config["bootstrap"]["prs"]
        found = MergedPrs(self.root, self.gh_run, self.err).read(base.name, limit)
        self._emit({"command": "merged-prs", "available": found["available"], "baseRef": base.ref, "limit": limit, "prs": found["prs"]})
        return 0

    def _config_proposal(self, project: TicketProject, opts: Mapping[str, Any]) -> int:
        """Shows the proposable keys; with `--apply` writes the named ones. `ConfigProposal` runs `ensure_config` only then."""
        result = ConfigProposal(project, self.err).run(opts.get("proposal"), opts.get("apply", ()))
        self._emit({"command": "config-proposal", **result})
        return 0

    def _record(self, state: MaintState, base: BaseBranch, config: Mapping[str, Any], opts: Mapping[str, Any], cwd: str) -> int:
        kind = opts["kind"]
        top = str(self.run("git", ["-C", cwd, "rev-parse", "--show-toplevel"]).stdout).strip()
        branch = self._branch(cwd)
        if not branch.startswith(f"maint/{kind}-"):
            raise MaintError(f"record writes the log only inside a maintenance worktree (branch maint/{kind}-*), this one is on {branch or 'no branch'}")
        path = Path(top) / config["workflowDir"] / MaintLog.RELATIVE_PATH
        try:
            text = path.read_text(encoding="utf-8") if path.exists() else None
        except OSError as error:
            raise MaintError(f"cannot read {path}: {error}") from error
        log = MaintLog(text, source=str(path), kinds=self.kinds)
        for key in opts.get("tickets", ()):
            TicketProject.check_key(key, config)
        with state.transaction():
            launch = state.kind(kind)["launch"]
            commit = opts.get("baseCommit") or (launch["baseCommit"] if launch and launch["branch"] == branch else base.head())
            entry = self._entry(kind, log, opts, commit.lower())
            log.append(kind, entry)
            LockedStateFile(path, lock_path=path.with_name("log.lock"), error=MaintError, busy="").write(log.data)
            state.record_finish(kind, outcome="delivered", base_commit=entry["baseCommit"])
            state.save()
        self._emit({"command": "record", "kind": kind, "outcome": "delivered", "log": str(path), "entry": entry})
        return 0

    def _entry(self, kind: str, log: MaintLog, opts: Mapping[str, Any], commit: str) -> dict[str, Any]:
        """The log entry of a `record` call; the extra fields are those of the kind's log key."""
        options = self.ENTRY_OPTIONS.get(self.kinds.log_key(kind), ())
        entry: dict[str, Any] = {"n": opts.get("n") or log.next_number(kind)} if "n" in options else {}
        entry.update({"at": LockedStateFile.iso(self.now()), "baseCommit": commit})
        for name in options:
            if name != "n" and name in opts:
                entry[name] = list(opts[name])
        if opts.get("reportOnly"):
            entry["changed"] = []
        entry["report"] = opts["report"]
        return entry

    def _branch(self, cwd: str) -> str:
        try:
            return str(self.run("git", ["-C", cwd, "symbolic-ref", "--short", "-q", "HEAD"]).stdout).strip()
        except LaunchError:
            return ""

    @staticmethod
    def _write(stream: Any) -> Callable[[str], None]:
        def write(line: str) -> None:
            stream.write(f"{line}\n")
            stream.flush()

        return write

    @classmethod
    def main(
        cls,
        argv: Sequence[str] | None = None,
        *,
        env: Mapping[str, str] | None = None,
        run: ProcessRunner.Run = ProcessRunner.default_run,
        gh_run: Callable[..., str] = PrClient.default_run,
        now: Callable[[], datetime] = LockedStateFile._default_now,
        is_alive: Callable[[int], bool] = LockedStateFile._default_is_alive,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
        kinds: MaintKinds | None = None,
        sink: Callable[[str], TelemetrySink] = TelemetrySink,
    ) -> int:
        """Runs the CLI; returns the exit code."""
        argv = sys.argv[1:] if argv is None else argv
        out = out or cls._write(sys.stdout)
        err = err or cls._write(sys.stderr)
        cli = cls(env=os.environ if env is None else env, run=run, gh_run=gh_run, now=now, is_alive=is_alive, out=out, err=err, kinds=kinds, sink=sink)
        try:
            opts = cli.parse_args(argv)
        except LaunchError as error:
            out(json.dumps({"outcome": "usage", "message": str(error)}))
            err(cls.USAGE)
            return 2
        if opts["help"]:
            out(cls.USAGE)
            return 0
        try:
            return cli.execute(opts)
        except (MaintError, TelemetryError, FlowError, LaunchError, OSError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 1


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `MaintCli.main`."""
    return MaintCli.main(argv, **kwargs)
