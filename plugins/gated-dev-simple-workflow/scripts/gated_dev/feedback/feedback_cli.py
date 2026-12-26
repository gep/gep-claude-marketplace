"""Command line of the plugin feedback: notes of a retrospective as issues in the plugin's repository.

    feedback.py offer (--report PATH | --pending) [--cwd DIR]
    feedback.py send --slug SLUG --digest SHA256 --report PATH [--cwd DIR]
    feedback.py off [--cwd DIR]

Every command prints JSON lines on stdout (diagnostics go to stderr). `offer` prints one line per note and a last line with
the outcome, `send` and `off` print one line. `offer` writes nothing. `send` sends one note, and only when the text it builds
from the report has the digest `offer` printed, so the text that was shown is the text that is sent. Whether to send is a
person's answer to the caller; no option and no setting stands for it.

Usage errors print `{"outcome": "usage"}` and exit 2; other failures print `{"outcome": "error"}` and exit 1. A target or a
`gh` that cannot be used is no failure of the command: one warning, exit 0, and the notes stay pending.
"""

import getpass
import json
import os
import re
import socket
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.feedback.feedback_draft import FeedbackDraft
from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.feedback.feedback_notes import FeedbackNotes
from gated_dev.feedback.feedback_repo import FeedbackRepo
from gated_dev.feedback.feedback_settings import FeedbackSettings
from gated_dev.feedback.feedback_unavailable import FeedbackUnavailable
from gated_dev.feedback.marketplace_source import MarketplaceSource
from gated_dev.feedback.project_keys import ProjectKeys
from gated_dev.feedback.project_names import ProjectNames
from gated_dev.feedback.text_scrub import TextScrub
from gated_dev.hygiene.allow_list_error import AllowListError
from gated_dev.hygiene.allow_list_file import AllowListFile
from gated_dev.hygiene.text_check import TextCheck
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gated_dev.locked_state_file import LockedStateFile
from gated_dev.maint.base_branch import BaseBranch
from gated_dev.maint.maint_error import MaintError
from gated_dev.maint.maint_log import MaintLog
from gated_dev.process_runner import ProcessRunner
from gated_dev.watch.pr_client import PrClient


class FeedbackCli:
    """Parses the arguments and runs one feedback command.

    `user` and `host` give the names of the account and the machine for the scrub list.
    """

    COMMANDS = ("offer", "send", "off")
    PLUGIN_ROOT = Path(__file__).resolve().parents[3]
    VALUE_OPTIONS: ClassVar[dict[str, str]] = {"--report": "report", "--slug": "slug", "--digest": "digest", "--cwd": "cwd"}
    BOOLEAN_OPTIONS: ClassVar[dict[str, str]] = {"--pending": "pending"}
    FLAGS: ClassVar[dict[str, str]] = {name: flag for flag, name in {**VALUE_OPTIONS, **BOOLEAN_OPTIONS}.items()}
    ALLOWED: ClassVar[dict[str, frozenset[str]]] = {
        "offer": frozenset(("report", "pending", "cwd")),
        "send": frozenset(("slug", "digest", "report", "cwd")),
        "off": frozenset(("cwd",)),
    }
    REQUIRED: ClassVar[dict[str, tuple[str, ...]]] = {"send": ("slug", "digest", "report")}
    DIGEST = re.compile(r"[0-9a-f]{64}")
    # The branches whose log takes a record: the retrospective's and the one of a later `--feedback` session.
    BRANCHES = ("maint/retro-", "maint/feedback-")

    USAGE = """Usage: feedback.py <command> [options]

    offer   (--report PATH | --pending)      check the notes of one report, or of all reports on origin/<base>, and print
                                             what would be sent for each; writes nothing
    send    --slug SLUG --digest SHA256 --report PATH
                                             send the one note a person approved and record it in
                                             <workflowDir>/maint/log.json (in a maint/retro-* or maint/feedback-*
                                             worktree); another digest than that of the offer sends nothing
    off                                      set pluginFeedback.enabled to false in the project config

      --report PATH     the retrospective report, relative to the checkout
      --cwd DIR         a directory inside the repository (default: current)

With pluginFeedback.enabled not true, offer and send only print the outcome "disabled"."""

    def __init__(
        self,
        *,
        env: Mapping[str, str],
        run: ProcessRunner.Run,
        gh_run: Callable[..., str],
        now: Callable[[], datetime],
        user: Callable[[], str],
        host: Callable[[], str],
        out: Callable[[str], None],
        err: Callable[[str], None],
    ) -> None:
        self.env = env
        self.run = run
        self.gh_run = gh_run
        self.now = now
        self.user = user
        self.host = host
        self.out = out
        self.err = err
        self.root = ""
        self.top = ""
        self.config: dict[str, Any] = {}

    def parse_args(self, argv: Sequence[str]) -> dict[str, Any]:
        """Raises LaunchError with a usage message."""
        opts: dict[str, Any] = {"command": None, "help": False}
        rest = iter(argv)
        for arg in rest:
            name = self.VALUE_OPTIONS.get(arg) or self.BOOLEAN_OPTIONS.get(arg)
            if arg in ("--help", "-h"):
                opts["help"] = True
            elif name is not None:
                if name in opts:
                    raise LaunchError(f"{arg} is given twice")
                value = True if arg in self.BOOLEAN_OPTIONS else next(rest, "")
                if not value or (isinstance(value, str) and value.startswith("--")):
                    raise LaunchError(f"{arg} needs a value")
                opts[name] = value
            elif arg.startswith("-"):
                raise LaunchError(f"unknown option {arg}")
            elif opts["command"] is None:
                opts["command"] = arg
            else:
                raise LaunchError(f"unexpected argument {arg!r}")
        if not opts["help"]:
            self._check_options(opts)
        return opts

    def _check_options(self, opts: Mapping[str, Any]) -> None:
        command = opts["command"]
        if command not in self.COMMANDS:
            raise LaunchError(f"unknown command {command!r}" if command else f"give a command ({', '.join(self.COMMANDS)})")
        for name in self.FLAGS:
            if name in opts and name not in self.ALLOWED[command]:
                raise LaunchError(f"{command}: {self.FLAGS[name]} does not apply")
        for name in self.REQUIRED.get(command, ()):
            if name not in opts:
                raise LaunchError(f"{command} needs {self.FLAGS[name]}")
        if command == "offer" and ("report" in opts) == ("pending" in opts):
            raise LaunchError("offer needs either --report or --pending")
        if "report" in opts and (os.path.isabs(opts["report"]) or ".." in re.split(r"[\\/]", opts["report"])):
            raise LaunchError("--report must be a relative path inside the repo")
        if "digest" in opts and not self.DIGEST.fullmatch(opts["digest"]):
            raise LaunchError("--digest must be the digest offer printed (64 hex characters)")

    def execute(self, opts: Mapping[str, Any]) -> int:
        command = opts["command"]
        cwd = opts.get("cwd") or os.getcwd()
        self.root = TicketProject.find_root(cwd=cwd, run=self.run)
        project = TicketProject(self.root, self.run)
        if command == "off":
            return self._off(project)
        self.config = project.read_config()
        self._notice(project.config_notice)
        if self.config["pluginFeedback"]["enabled"] is not True:
            self._emit({"command": command, "outcome": "disabled"})
            return 0
        self.top = self._git(cwd, "rev-parse", "--show-toplevel")
        base = BaseBranch(self.root, self.run, project.resolve_base(ticket={}, config=self.config))
        notes = FeedbackNotes(self.top, base, self.config, self.run)
        return self._offer(notes, opts) if command == "offer" else self._send(notes, opts)

    def _off(self, project: TicketProject) -> int:
        self._notice(FeedbackSettings(project).turn_off())
        self._emit({"command": "off", "outcome": "ok"})
        return 0

    def _offer(self, notes: FeedbackNotes, opts: Mapping[str, Any]) -> int:
        """Prints the state of every note; GitHub is asked only when the local checks leave a note."""
        found = notes.committed() if opts.get("pending") else [(opts["report"], note) for note in notes.of_report(opts["report"])]
        sent = notes.sent()
        rows: list[dict[str, Any]] = []
        left: list[tuple[dict[str, Any], FeedbackIssue]] = []
        seen: set[str] = set()
        scrub: TextScrub | None = None
        for path, note in found:
            row: dict[str, Any] = {"slug": note.slug, "report": path}
            rows.append(row)
            values = note.values()
            if values is None:
                row["state"] = "incomplete"
            elif note.slug in sent:
                row.update(state="recorded", url=sent[note.slug])
            elif note.slug in seen:
                row["state"] = "repeated"
            else:
                seen.add(note.slug)
                issue = FeedbackIssue(note.slug, values, self._version())
                scrub = scrub or self._scrub()
                hits = self._hits(scrub, issue)
                if hits:
                    row.update(state="blocked", hits=hits)
                else:
                    left.append((row, issue))
        last: dict[str, Any] = {"command": "offer", "outcome": "ok"}
        try:
            answers = self._answers([issue for _, issue in left])
        except FeedbackUnavailable as error:
            answers = [{"state": "pending"} for _ in left]
            last.update(outcome="unavailable", reason=self._warn("not offered", error))
        for (row, _), answer in zip(left, answers, strict=True):
            row.update(answer)
        for line in (*rows, last):
            self._emit(line)
        return 0

    def _answers(self, issues: list[FeedbackIssue]) -> list[dict[str, Any]]:
        """What to print for each issue the local checks passed: the draft, or the closed issue of that title."""
        if not issues:
            return []
        repo = self._repo()
        account = repo.account()
        answers: list[dict[str, Any]] = []
        for issue in issues:
            existing = repo.find(issue.title())
            if self._is_closed(existing):
                answers.append({"state": "closed", "url": existing["url"]})
            else:
                draft = self._draft(repo, account, issue, existing)
                answers.append({"state": "offer", **asdict(draft), "digest": draft.digest(), "shown": draft.shown()})
        return answers

    def _send(self, notes: FeedbackNotes, opts: Mapping[str, Any]) -> int:
        """Sends the note `slug` when everything `offer` checked still holds and the draft has the same digest."""
        slug = opts["slug"]
        branch = self._branch()
        if not branch.startswith(self.BRANCHES):
            wanted = " or ".join(f"{prefix}*" for prefix in self.BRANCHES)
            raise FeedbackError(f"send writes the log only inside a maintenance worktree (branch {wanted}), this one is on {branch or 'no branch'}")
        path = Path(self.top) / self.config["workflowDir"] / MaintLog.RELATIVE_PATH
        log = MaintLog(path.read_text(encoding="utf-8") if path.exists() else None, source=str(path))
        # The first complete note of the slug is the one `offer` offers; the others are `repeated`.
        values = next((found for note in notes.of_report(opts["report"]) if note.slug == slug and (found := note.values())), None)
        if values is None:
            raise FeedbackError(f"{opts['report']} has no complete note {slug}")
        sent = notes.sent()
        if slug in sent:
            return self._sent_nothing(slug, "recorded", url=sent[slug])
        issue = FeedbackIssue(slug, values, self._version())
        hits = self._hits(self._scrub(), issue)
        if hits:
            return self._sent_nothing(slug, "blocked", hits=hits)
        try:
            repo = self._repo()
            account = repo.account()
            existing = repo.find(issue.title())
            if self._is_closed(existing):
                return self._sent_nothing(slug, "closed", url=existing["url"])
            draft = self._draft(repo, account, issue, existing)
            if draft.digest() != opts["digest"]:
                return self._sent_nothing(slug, "changed")
            url = self._post(repo, draft)
        except FeedbackUnavailable as error:
            return self._sent_nothing(slug, "failed", reason=self._warn("not sent", error))
        self._record(log, path, slug, url)
        self._emit({"command": "send", "outcome": "sent", "slug": slug, "url": url, "action": draft.action})
        return 0

    def _post(self, repo: FeedbackRepo, draft: FeedbackDraft) -> str:
        """The one write on GitHub; returns the URL of the issue."""
        if draft.issue is None:
            return repo.create(draft.title, draft.body)
        repo.comment(draft.issue["number"], draft.body)
        return draft.issue["url"]

    def _record(self, log: MaintLog, path: Path, slug: str, url: str) -> None:
        """Adds the sent note to the log. The note is public by now, so a failure says so: sending it again would repeat it."""
        try:
            log.append_feedback({"slug": slug, "url": url, "at": LockedStateFile.iso(self.now())})
            LockedStateFile(path, lock_path=path.with_name("log.lock"), error=MaintError, busy="").write(log.data)
        except (MaintError, OSError) as error:
            raise FeedbackError(f"{slug} was sent ({url}) but not recorded; do not send it again: {error}") from error

    def _repo(self) -> FeedbackRepo:
        name = self.config["pluginFeedback"]["repo"] or MarketplaceSource(self.PLUGIN_ROOT, self.env).repo()
        return FeedbackRepo(name, self.gh_run, self.top)

    def _draft(self, repo: FeedbackRepo, account: str, issue: FeedbackIssue, existing: dict[str, Any] | None) -> FeedbackDraft:
        action, body = (FeedbackDraft.NEW, issue.body()) if existing is None else (FeedbackDraft.COMMENT, issue.comment())
        return FeedbackDraft(repo=repo.repo, action=action, issue=existing, account=account, title=issue.title(), body=body)

    def _is_closed(self, existing: Mapping[str, Any] | None) -> bool:
        return existing is not None and existing["state"] != "open"

    def _scrub(self) -> TextScrub:
        allow = AllowListFile().read()
        entries = ProjectNames(self.root, self.top, self.config, self.run, self.user(), self.host()).entries()
        return TextScrub(entries, ProjectKeys(self.root, self.top, self.config, allow.look_alikes), TextCheck(allow))

    def _hits(self, scrub: TextScrub, issue: FeedbackIssue) -> list[dict[str, str]]:
        return [asdict(hit) for hit in scrub.hits(issue.parts())]

    def _version(self) -> str:
        try:
            version = json.loads((self.PLUGIN_ROOT / MarketplaceSource.PLUGIN_JSON).read_text(encoding="utf-8"))["version"]
        except (OSError, ValueError, KeyError, TypeError):
            version = None
        if not isinstance(version, str) or not version:
            raise FeedbackError("cannot read the plugin version")
        return version

    def _branch(self) -> str:
        try:
            return self._git(self.top, "symbolic-ref", "--short", "-q", "HEAD")
        except LaunchError:
            return ""

    def _git(self, directory: str, *argv: str) -> str:
        return str(self.run("git", ["-C", directory, *argv]).stdout).strip()

    def _sent_nothing(self, slug: str, outcome: str, **more: Any) -> int:
        self._emit({"command": "send", "outcome": outcome, "slug": slug, **more})
        return 0

    def _warn(self, what: str, error: FeedbackUnavailable) -> str:
        """Prints the one warning and returns the reason, on one line."""
        reason = " ".join(str(error).split())
        self.err(f"warning: plugin feedback {what} (still pending): {reason}")
        return reason

    def _notice(self, notice: str | None) -> None:
        if notice:
            self.err(notice)

    def _emit(self, payload: Mapping[str, Any]) -> None:
        self.out(json.dumps(payload))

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
        user: Callable[[], str] = getpass.getuser,
        host: Callable[[], str] = socket.gethostname,
        out: Callable[[str], None] | None = None,
        err: Callable[[str], None] | None = None,
    ) -> int:
        """Runs the CLI; returns the exit code."""
        argv = sys.argv[1:] if argv is None else argv
        out = out or cls._write(sys.stdout)
        err = err or cls._write(sys.stderr)
        cli = cls(env=os.environ if env is None else env, run=run, gh_run=gh_run, now=now, user=user, host=host, out=out, err=err)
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
        except (FeedbackError, MaintError, LaunchError, AllowListError, OSError, UnicodeError) as error:
            out(json.dumps({"outcome": "error", "message": str(error)}))
            return 1


def main(argv: Sequence[str] | None = None, **kwargs: Any) -> int:
    """Module-level entry point: runs `FeedbackCli.main`."""
    return FeedbackCli.main(argv, **kwargs)
