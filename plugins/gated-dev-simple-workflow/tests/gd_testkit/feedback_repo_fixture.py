"""A project with plugin notes and a recording fake `gh`, for the tests of `feedback.py`."""

import json
import re
from itertools import pairwise
from pathlib import Path
from typing import Any, ClassVar

from gated_dev.feedback.feedback_cli import FeedbackCli
from gated_dev.feedback.project_names import ProjectNames
from gated_dev.feedback.scrub_entry import ScrubEntry
from gated_dev.launch.ticket_project import TicketProject

from .flow_clock import FlowClock
from .retro_repo import RetroRepo


class FeedbackRepoFixture:
    """A `RetroRepo` with the directories `docs`, `tests` and `billing`, the ticket PROJ-1 and a worktree on `maint/retro-3`.

    `cli` runs one command in process, in the worktree unless `cwd` is given. `gh` answers the four calls of `FeedbackRepo`
    from `issues` and `account`, records them in `calls` and fails for the kinds in `failures` (`user`, `list`, `create`,
    `comment`) with that message; any other call is an AssertionError, and so is every call while `gh_allowed` is false.
    """

    TARGET = "acme/web"
    ISSUES = f"https://github.com/{TARGET}/issues"
    # The owner differs from the target's: it is on the scrub list, the target is in every `gh` call.
    REMOTE = "https://git.example.com/shop/storefront.git"
    USER = "jdoe"
    HOST = "buildbox.lan"
    API: ClassVar[list[str]] = ["api", "--hostname", "github.com"]
    POST: ClassVar[list[str]] = ["--method", "POST"]
    ITEMS: ClassVar[dict[str, str]] = {
        "What happened": "A plan step named a flag the tool does not have.",
        "Numbers": "3 tickets of the window, plan stage.",
        "Suggested change": "The planner checks a flag against the tool help.",
        "Why not guidance or config": "The planner file says nothing about flags.",
    }

    def __init__(self, tmp: Path) -> None:
        self.retro = RetroRepo(tmp)
        self.maint = self.retro.maint
        self.root = self.retro.root
        self.maint.add_ticket("PROJ-1")
        self.retro.commit_base({"tests/one.txt": "1\n", "billing/one.txt": "1\n"})
        self.maint.git("remote", "add", "upstream", self.REMOTE)
        self.configure(pluginFeedback={"enabled": True, "repo": self.TARGET})
        self.worktree = self.retro.start()
        self.report = self.retro.report
        self.log = self.worktree / RetroRepo.LOG
        self.clock = FlowClock()
        self.env: dict[str, str] = {}
        self.issues: list[dict[str, Any]] = []
        self.account = "octo-dev"
        self.failures: dict[str, str] = {}
        self.calls: list[tuple[str, list[str]]] = []
        self.gh_allowed = True

    @property
    def config_file(self) -> Path:
        return self.root / TicketProject.CONFIG_PATH

    def configure(self, **keys: object) -> None:
        self.config_file.write_text(json.dumps({"workflowDir": RetroRepo.WORKFLOW_DIR, **keys}, indent=2) + "\n", encoding="utf-8")

    def note(self, slug: str = "plan/known-flag", **items: str) -> str:
        """A complete note; an item is replaced by its first word in lower case (`numbers="..."`)."""
        lines = [f"- {label}: {items.get(label.split()[0].lower(), text)}" for label, text in self.ITEMS.items()]
        return "\n".join([f"### {slug}", "", *lines, "", "Evidence: PROJ-1, PROJ-2", ""])

    def write_report(self, *notes: str) -> None:
        self.retro.write(self.report, self.retro.report_text("\n".join(notes)))

    def commit_report(self, number: int, *notes: str) -> str:
        """A report on `origin/main`; returns its path."""
        path = f"{RetroRepo.WORKFLOW_DIR}/retro/retro-{number}.md"
        self.retro.commit_base({path: self.retro.report_text("\n".join(notes))})
        return path

    def add_issue(self, title: str, state: str = "open", **more: object) -> dict[str, Any]:
        number = 7 + len(self.issues)
        issue = {"number": number, "title": title, "state": state, "url": f"{self.ISSUES}/{number}", "pr": False, **more}
        self.issues.append(issue)
        return issue

    def cli(self, *argv: str, cwd: Path | None = None) -> tuple[int, list[dict[str, Any]], list[str]]:
        """`(exit code, JSON documents on stdout, stderr lines)`."""
        out: list[str] = []
        err: list[str] = []
        code = FeedbackCli.main(
            [*argv, "--cwd", str(cwd or self.worktree)],
            env=self.env,
            run=self.maint.run,
            gh_run=self.gh,
            now=self.clock.now,
            user=lambda: self.USER,
            host=lambda: self.HOST,
            out=out.append,
            err=err.append,
        )
        return code, [json.loads(line) for line in out], err

    def offer(self) -> list[dict[str, Any]]:
        """The note lines of `offer --report`, which has to succeed without a warning."""
        code, docs, err = self.cli("offer", "--report", self.report)
        assert (code, docs[-1], err) == (0, {"command": "offer", "outcome": "ok"}, [])
        return docs[:-1]

    def send(self, slug: str, digest: str) -> tuple[int, dict[str, Any], list[str]]:
        code, [doc], err = self.cli("send", "--slug", slug, "--digest", digest, "--report", self.report)
        return code, doc, err

    def gh(self, cmd: str, args: list[str], *, cwd: str | None = None) -> str:
        """A runner of the shape of `PrClient.default_run`."""
        assert cmd == "gh"
        assert self.gh_allowed, f"gh was called: {args}"
        kind = self._kind(args)
        self.calls.append((kind, list(args)))
        if kind in self.failures:
            raise RuntimeError(f"gh {' '.join(args)} failed: {self.failures[kind]}")
        if kind == "user":
            return f"{self.account}\n"
        if kind == "list":
            return "".join(f"{json.dumps(issue)}\n" for issue in self.issues)
        if kind == "create":
            return json.dumps(self.add_issue(self.fields(args)["title"]))
        return "{}"

    def writes(self) -> list[tuple[str, dict[str, str]]]:
        """`(kind, fields)` of every call that writes on GitHub."""
        return [(kind, self.fields(args)) for kind, args in self.calls if kind in ("create", "comment")]

    def fields(self, args: list[str]) -> dict[str, str]:
        """The `-f name=value` fields of a call."""
        pairs = [value.partition("=") for flag, value in pairwise(args) if flag == "-f"]
        return {name: value for name, _, value in pairs}

    def read_back(self, shown: str) -> tuple[str, str]:
        """The title and the body a reader takes from the text of the stop."""
        lines = shown.split("\n")
        start = next(index for index, line in enumerate(lines) if re.fullmatch("~{3,}", line))
        [title] = [line.removeprefix("Title: ") for line in lines[:start] if line.startswith("Title: ")]
        end = lines.index(lines[start], start + 1)
        assert end == len(lines) - 1
        return title, "\n".join(lines[start + 1 : end])

    def records(self) -> list[dict[str, Any]]:
        """The sent notes in the log of the worktree."""
        return json.loads(self.log.read_text(encoding="utf-8")).get("pluginFeedback", []) if self.log.exists() else []

    def files(self) -> dict[str, bytes]:
        """Every file of the main checkout and the worktree, git's own included, by path."""
        return {str(path): path.read_bytes() for top in (self.root, self.worktree) for path in sorted(top.rglob("*")) if path.is_file()}

    def scrub_list(self) -> list[ScrubEntry]:
        config = {"tracker": None}
        return ProjectNames(self.root, self.worktree, config, self.maint.run, self.USER, self.HOST).entries()

    def _kind(self, args: list[str]) -> str:
        assert args[:3] == self.API, args
        rest = args[3:]
        issues = f"repos/{self.TARGET}/issues"
        if rest[0] == "user":
            return "user"
        if rest[0] == f"{issues}?state=all&per_page=100":
            return "list"
        assert rest[:2] == self.POST, args
        if rest[2] == issues:
            return "create"
        assert re.fullmatch(rf"{re.escape(issues)}/\d+/comments", rest[2]), args
        return "comment"
