"""The PR watcher's world: a ticket's `state.json` and a scripted fake `gh`."""

import json
from pathlib import Path

from gd_testkit.fake_bin import FakeBin
from gd_testkit.gh_fail import GhFail


class WatchScenario:
    """A ticket directory with a `state.json` in stage `done` and a fake `gh` that scripts the polls."""

    PR_URL = "https://github.com/o/r/pull/7"

    def __init__(self, base: Path, state_extra: dict | None = None):
        self.base = base
        self.ticket_dir = base / "project" / "docs" / "tickets" / "PROJ-9"
        self.ticket_dir.mkdir(parents=True)
        self.state_path = self.ticket_dir / "state.json"
        self.initial = {
            "key": "PROJ-9",
            "stage": "done",
            "prUrl": self.PR_URL,
            "updatedAt": "2026-10-22T07:00:00Z",
            **(state_extra or {}),
        }
        self.state_path.write_text(json.dumps(self.initial, indent=2))
        self.fb = FakeBin(base / "fake")
        self.sleep_log = base / "sleeps.log"

    def gh(self, polls: list):
        """Script `gh`: a poll is a view dict (optional "inline" list, "write_state" dict and "base_head"), or GhFail.

        A successful poll is two calls (`pr view`, then `api .../comments`); a failed one only the first.
        "base_head" (a sha, or GhFail) adds a third call, `api .../git/ref/heads/<branch>`: give it exactly when
        the watcher looks the base head up (an open, conflicting PR with the conflict check on).
        """
        script: list[dict] = []
        for poll in polls:
            if isinstance(poll, GhFail):
                script.append({"status": 1, "stderr": poll.message})
                continue
            rest = {k: v for k, v in poll.items() if k not in ("inline", "write_state", "base_head")}
            script.append({"stdout": json.dumps(rest)})
            api: dict = {"stdout": "\n".join(json.dumps(c) for c in poll.get("inline", []))}
            if "write_state" in poll:
                api["write"] = {str(self.state_path): json.dumps({**self.initial, **poll["write_state"]})}
            script.append(api)
            head = poll.get("base_head")
            if isinstance(head, GhFail):
                script.append({"status": 1, "stderr": head.message})
            elif head is not None:
                script.append({"stdout": f"{head}\n"})
        self.fb.add("gh", script=script, snapshot=[str(self.state_path)])

    def state(self) -> dict:
        return json.loads(self.state_path.read_text())

    def view_calls(self) -> list[dict]:
        return [c for c in self.fb.calls("gh") if c["argv"][0] == "pr"]

    def snapshots(self) -> list[dict]:
        """state.json as each `gh pr view` saw it: after the heartbeat of the previous poll."""
        return [json.loads(c["files"][str(self.state_path)]) for c in self.view_calls()]

    def sleeps(self) -> list[int]:
        return [int(x) for x in self.sleep_log.read_text().split()] if self.sleep_log.exists() else []
