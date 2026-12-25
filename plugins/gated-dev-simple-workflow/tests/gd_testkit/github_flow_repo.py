"""A main checkout with a GitHub tracker, a fake git and a fake `gh`."""

import json
from datetime import UTC, datetime
from urllib.parse import quote

from gated_dev.completed_run import CompletedRun
from gated_dev.flow.flow_cli import FlowCli
from gated_dev.flow.flow_state import FlowState
from gated_dev.flow.github_candidates import GithubCandidates
from gated_dev.flow.github_flow_set import GithubFlowSet
from gated_dev.flow.github_issues import GithubIssues
from gated_dev.launch.ticket_project import TicketProject
from gd_testkit.flow_clock import FlowClock


class GithubFlowRepo:
    """`endpoints` maps an endpoint of `gh api` to its pages (lists) or its object; an unknown one fails like an HTTP 404."""

    CLOCK = datetime(2026, 12, 22, 9, 0, 0, tzinfo=UTC)
    REPO = "acme/web"
    HOST = "github.com"
    HEAD = "0123abc"

    def __init__(self, tmp_path, *, tracker=None, **config):
        self.tmp = tmp_path
        self.runs: dict[str, list[str]] = {}  # key -> branches of live worktrees
        self.branches: list[str] = []  # refs from for-each-ref
        self.endpoints: dict[str, list | dict] = {"user": {"login": "me"}}
        self.merge_pages = False  # True: `gh` prints one array for all pages, as newer versions may
        self.gh_calls: list[list[str]] = []
        self.err: list[str] = []
        self.origin = f"git@github.com:{self.REPO}.git"
        cfg = tmp_path / ".claude" / "gated-dev-simple-workflow"
        cfg.mkdir(parents=True)
        (cfg / "config.json").write_text(json.dumps({"tracker": {"type": "github", **(tracker or {})}, **config}))

    # --- GitHub ---------------------------------------------------------------

    def issue(self, number, *, repo=REPO, status="Todo", category="planned", author="ann", association="OWNER", assignees=(), blocked=0, **fields):
        """An issue as the REST API returns it; `status=None` where statuses are unavailable."""
        return {
            "number": number,
            "title": f"Issue {number}",
            "state": "open",
            "status": {"id": 1, "name": status, "category": category} if status else None,
            "html_url": f"https://github.com/{repo}/issues/{number}",
            "repository_url": f"https://api.github.com/repos/{repo}",
            "user": {"login": author},
            "author_association": association,
            "assignees": [{"login": a} for a in assignees],
            "labels": [{"name": "bug"}],
            "issue_dependencies_summary": {"blocked_by": blocked, "total_blocked_by": blocked},
            **fields,
        }

    def add(self, path, answer):
        self.endpoints[f"repos/{self.REPO}/{path}"] = answer

    def parent(self, number, *pages):
        self.add(f"issues/{number}", self.issue(number, title="The epic"))
        self.add(f"issues/{number}/sub_issues?per_page=100", list(pages))

    def label(self, name, *pages):
        self.add("labels?per_page=100", [[{"name": "other"}], [{"name": name}]])
        self.add(f"issues?labels={quote(name, safe='')}&state=all&per_page=100", list(pages))

    def milestone(self, number, title, *pages):
        url = f"https://github.com/{self.REPO}/milestone/{number}"
        self.add("milestones?state=all&per_page=100", [[{"number": 99, "title": "Other", "html_url": "x"}, {"number": number, "title": title, "html_url": url}]])
        self.add(f"issues?milestone={number}&state=all&per_page=100", list(pages))

    def blockers(self, number, *blockers):
        self.add(f"issues/{number}/dependencies/blocked_by?per_page=100", [list(blockers)])

    def gh(self, cmd, args, *, cwd=None):
        if cmd == "git":
            return self.git(cmd, args).stdout
        self.gh_calls.append(list(args))
        # The flow only reads: `gh api` sends a GET unless it gets a method, a field or an input.
        assert args[:2] == ["api", "--hostname"] and args[4:] in ([], ["--paginate"]), args
        answer = self.endpoints.get(args[3]) if args[2] == self.HOST else None
        if answer is None:
            raise RuntimeError(f"gh {' '.join(args)} failed: gh: Not Found (HTTP 404)")
        if isinstance(answer, dict | str):
            return answer if isinstance(answer, str) else json.dumps(answer)
        pages = answer if "--paginate" in args else answer[:1]
        if self.merge_pages:
            return json.dumps([item for page in pages for item in page])
        return "".join(json.dumps(page) for page in pages)

    @property
    def asked(self):
        return [args[3] for args in self.gh_calls]

    # --- git ------------------------------------------------------------------

    def git(self, file, argv):
        if argv[-1] == "--git-common-dir":
            return CompletedRun(f"{self.tmp / '.git'}\n", "")
        if "rev-parse" in argv:  # HEAD, and origin/main as last fetched
            return CompletedRun(f"{self.HEAD}\n", "")
        if "status" in argv:
            return CompletedRun("", "")
        if "get-url" in argv:
            return CompletedRun(f"{self.origin}\n", "")
        if "for-each-ref" in argv:
            prefixes = [a for a in argv if a.startswith("refs/")]
            hits = [b for b in self.branches if any(f"refs/heads/{b}".startswith(p) or f"refs/remotes/{b}".startswith(p) for p in prefixes)]
            return CompletedRun("".join(f"{b}\n" for b in hits), "")
        if "log" in argv:
            return CompletedRun("", "")
        blocks = [f"worktree {self.tmp}\nbranch refs/heads/main"]
        blocks += [f"worktree {self.tmp / b.replace('/', '-')}\nbranch refs/heads/{b}" for branches in self.runs.values() for b in branches]
        return CompletedRun("\n\n".join(blocks) + "\n", "")

    # --- what the tests run ---------------------------------------------------

    def issues(self):
        return GithubIssues(self.REPO, host=self.HOST, run=self.gh, cwd=str(self.tmp))

    def state(self, name="GH-1"):
        flow_set = GithubFlowSet(name)
        return FlowState(
            directory=self.tmp / ".git" / "gated-dev" / "flow", parent=flow_set.name, file_stem=flow_set.file_stem,
            now=lambda: self.CLOCK, is_alive=lambda pid: False,
        )  # fmt: skip

    def candidates(self, name="GH-1", state=None):
        project = TicketProject(str(self.tmp), self.git)
        return GithubCandidates(project, self.issues()).list(flow_set=GithubFlowSet(name), config=project.read_config(), state=state or self.state(name))

    def sources(self, name="GH-1", state=None):
        project = TicketProject(str(self.tmp), self.git)
        return GithubCandidates(project, self.issues()).sources(flow_set=GithubFlowSet(name), config=project.read_config(), state=state or self.state(name))

    def cli(self, *argv, clock: FlowClock | None = None):
        out: list[str] = []
        code = FlowCli.main(
            list(argv), env={}, run=self.git, gh_run=self.gh, sleep=clock.sleep if clock else lambda s: None,
            now=clock.now if clock else lambda: self.CLOCK, is_alive=lambda pid: False, out=out.append, err=self.err.append,
        )  # fmt: skip
        return code, json.loads(out[-1])
