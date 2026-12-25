"""A main checkout of a file-based flow, with a fake git."""

import json
from pathlib import Path

from gated_dev.completed_run import CompletedRun
from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow.flow_state import FlowState
from gated_dev.launch_error import LaunchError
from gd_testkit.flow_clock import FlowClock


class FileFlowRepo:
    """A main checkout with ticket files, fake worktrees, branches, `Ticket-Merge` trailers and `origin/<base>`."""

    HEAD = "0123abc"

    def __init__(self, tmp_path: Path, config=None, *, origin: bool = True):
        self.tmp = tmp_path
        self.has_origin = origin
        self.runs: dict[str, str] = {}  # key -> branch of a live worktree
        self.branches: list[str] = []  # refs from for-each-ref
        self.merged: set[str] = set()  # keys with a Ticket-Merge trailer on origin
        self.pushed: dict[str, str] = {}  # path -> text on the remote
        self.fetched: dict[str, str] = {}  # path -> text of origin/<base> as last fetched
        self.fetch_fails = False
        self.checkout = self.HEAD  # the commit of the main checkout
        self.dirty = ""  # what `git status --porcelain=v1 -z` prints
        self.calls: list[list[str]] = []  # git arguments, without the leading `-C <dir>`
        self.err: list[str] = []
        cfg = tmp_path / ".claude" / "gated-dev-simple-workflow"
        cfg.mkdir(parents=True)
        (cfg / "config.json").write_text(json.dumps(config or {}))

    def text(self, title, front) -> str:
        lines = [f"{k}: {json.dumps(v) if isinstance(v, list) else v}" for k, v in front.items()]
        head = "---\n" + "\n".join(lines) + "\n---\n" if lines else ""
        return f"{head}\n# {title}\n\nBody.\n" if title else f"{head}\nno title\n"

    def ticket(self, key, title="Do it", **front):
        """A ticket file in the main checkout."""
        d = self.tmp / "docs" / "tickets" / key
        d.mkdir(parents=True, exist_ok=True)
        (d / "ticket.md").write_text(self.text(title, front))

    def origin_ticket(self, key, title="Do it", **front):
        """A ticket file on the remote only: visible after the next `git fetch`."""
        self.pushed[f"docs/tickets/{key}/ticket.md"] = self.text(title, front)

    def git(self, file, argv):
        args = argv[2:] if argv[0] == "-C" else argv
        self.calls.append(list(args))
        if args[-1] == "--git-common-dir":  # absolute, as `rev-parse --path-format=absolute` answers
            return CompletedRun(f"{self.tmp / '.git'}\n", "")
        if args == ["rev-parse", "HEAD"]:
            return CompletedRun(f"{self.checkout}\n", "")
        if "status" in args:
            return CompletedRun(self.dirty, "")
        if args[0] in ("remote", "fetch", "symbolic-ref", "rev-parse", "ls-tree", "show") or args[:1] == ["-c"]:
            return CompletedRun(self._origin(args), "")
        if "for-each-ref" in args:
            prefixes = [a for a in args if a.startswith("refs/")]
            hits = [b for b in self.branches if any(f"refs/heads/{b}".startswith(p) or f"refs/remotes/{b}".startswith(p) for p in prefixes)]
            return CompletedRun("".join(f"{b}\n" for b in hits), "")
        if "log" in args:
            grep = next(a for a in args if a.startswith("--grep="))[len("--grep=") :]
            key = grep.removeprefix("Ticket-Merge: ")
            return CompletedRun(f"Merge\n\n{grep}\n\0" if key in self.merged else "", "")
        blocks = [f"worktree {self.tmp}\nbranch refs/heads/main"]
        blocks += [f"worktree {self.tmp / f'wt-{k}'}\nbranch refs/heads/{b}" for k, b in self.runs.items()]
        return CompletedRun("\n\n".join(blocks) + "\n", "")

    def _origin(self, args) -> str:
        """The answers about `origin`; without the remote every one of them fails, as real git does."""
        args = args[2:] if args[0] == "-c" else args
        if not self.has_origin:
            raise LaunchError("git failed: error: No such remote 'origin'")
        if args[0] == "remote":
            return "git@example.com:acme/web.git\n"
        if args[0] == "symbolic-ref":
            return "origin/main\n"
        if args[0] == "rev-parse":
            return f"{self.HEAD}\n"
        if args[0] == "fetch":
            if self.fetch_fails:
                raise LaunchError("git failed: fatal: unable to access the remote\nTry again")
            self.fetched = dict(self.pushed)
            return ""
        if args[0] == "ls-tree":
            return "".join(f"{path}\n" for path in sorted(self.fetched) if path.startswith(args[-1]))
        path = args[-1].removeprefix(f"{self.HEAD}:")
        if path not in self.fetched:
            raise LaunchError(f"git failed: fatal: path '{path}' does not exist")
        return self.fetched[path]

    def warnings(self) -> list[str]:
        """The warnings on stderr, without the notices about the config file."""
        return [line for line in self.err if line.startswith("warning:")]

    def gh(self, cmd, args, *, cwd=None):
        return self.git(cmd, args).stdout

    def state(self, parent="all"):
        return FlowState(directory=self.tmp / ".git" / "gated-dev" / "flow", parent=parent, now=lambda: FlowClock.T0, is_alive=lambda pid: False)

    def cli(self, *argv, clock: FlowClock | None = None):
        out: list[str] = []
        code = FlowCli.main(
            list(argv), env={}, run=self.git, gh_run=self.gh, sleep=clock.sleep if clock else lambda s: None,
            now=clock.now if clock else lambda: FlowClock.T0, is_alive=lambda pid: False, out=out.append, err=self.err.append,
        )  # fmt: skip
        return code, json.loads(out[-1])
