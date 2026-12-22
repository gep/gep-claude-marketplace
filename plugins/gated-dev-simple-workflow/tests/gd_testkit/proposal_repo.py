"""A repository whose base branch carries config proposals, for the tests of `launch.py --apply-proposals`."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from gated_dev.launch.launch_cli import LaunchCli
from gated_dev.proposals.config_proposal import ConfigProposal

from .git_repo import GitRepo
from .launch_result import LaunchResult
from .maint_repo import MaintRepo


class ProposalRepo:
    """`root` (a `MaintRepo`) and a second clone made before anything was proposed.

    `publish` commits the proposals file on `main` and pushes it; `cli` runs `launch.py` in process in any checkout.
    """

    PATH = "docs/workflow/config-proposals.json"
    NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)

    def __init__(self, tmp: Path, *, config: dict | None = None) -> None:
        self.maint = MaintRepo(tmp, config=config)
        self.root = self.maint.root
        self.maint.git("clone", "-q", str(self.maint.tmp / "origin.git"), str(self.maint.tmp / "clone"))
        self.clone = (self.maint.tmp / "clone").resolve()

    def entry(self, key: str, proposed: object, current: object = None, **changes: object) -> dict:
        """A proposal of this key and value, valid unless `changes` say otherwise."""
        return {"key": key, "current": current, "proposed": proposed, "evidence": ["PROJ-1", "PROJ-2"], "reason": "Seen in both tickets.", **changes}

    def id(self, entry: dict) -> str:
        return ConfigProposal(entry, 1).id

    def publish(self, *entries: object) -> None:
        self.publish_bytes((json.dumps({"version": 1, "proposals": list(entries)}, indent=2) + "\n").encode())

    def publish_bytes(self, content: bytes) -> None:
        """Commits this content as the proposals file on `main` and pushes it."""
        file = self.root / self.PATH
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
        self.maint.git("add", "--", self.PATH)
        self.maint.git("commit", "-q", "-m", "docs(retro): propose")
        self.maint.git("push", "-q", "origin", "main")

    def fetch(self, checkout: Path) -> None:
        GitRepo.git(checkout, "fetch", "-q", "origin", "main")

    def cli(self, *argv: str, cwd: Path | None = None, ask: Callable[[str], str] | None = None) -> LaunchResult:
        """`launch.py --apply-proposals <argv>` in `cwd` (default `root`)."""
        return self.launch("--apply-proposals", *argv, cwd=cwd, ask=ask)

    def launch(self, *argv: str, cwd: Path | None = None, ask: Callable[[str], str] | None = None) -> LaunchResult:
        out: list[str] = []
        err: list[str] = []
        code = LaunchCli.main(
            [*argv, "--cwd", str(cwd or self.root)], env={}, run=self.maint.run, out=out.append, err=err.append, now=lambda: self.NOW, ask=ask
        )
        return LaunchResult(code, "\n".join(out), "\n".join(err))

    def config_path(self, checkout: Path | None = None) -> Path:
        return (checkout or self.root) / ".claude" / "gated-dev-simple-workflow" / "config.json"

    def config(self, checkout: Path | None = None) -> dict:
        return json.loads(self.config_path(checkout).read_text(encoding="utf-8"))

    def answers_dir(self, checkout: Path | None = None) -> Path:
        return (checkout or self.root) / ".git" / "gated-dev" / "proposals"

    def answers(self, checkout: Path | None = None) -> dict[str, str]:
        """The recorded answer per proposal id."""
        raw = json.loads((self.answers_dir(checkout) / "answers.json").read_text(encoding="utf-8"))
        return {answer["id"]: answer["answer"] for answer in raw["answers"]}
