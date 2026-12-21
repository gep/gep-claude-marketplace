"""A fake `gh` executable, so no test reaches GitHub."""

import json
import stat
import sys
from pathlib import Path


class FakeGh:
    """A stub `gh` that records its argv and answers `gh api repos/<repo>/commits/<sha>/pulls` per sha."""

    _STUB = """#!{python} -I
import json, os, sys
tmp = {tmp!r}
with open(os.path.join(tmp, "calls.jsonl"), "a") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")
with open(os.path.join(tmp, "answers.json")) as handle:
    answers = json.load(handle)
sha = sys.argv[-1].split("/")[-2]
answer = answers.get(sha, {{"stdout": "[]", "status": 0, "stderr": ""}})
sys.stdout.write(answer["stdout"])
sys.stderr.write(answer["stderr"])
sys.exit(answer["status"])
"""

    def __init__(self, tmp: Path):
        self._tmp = Path(tmp)
        self._tmp.mkdir(parents=True, exist_ok=True)
        self._answers: dict[str, dict] = {}
        self._calls = self._tmp / "calls.jsonl"
        self.path = self._tmp / "gh"
        self.path.write_text(self._STUB.format(python=sys.executable, tmp=str(self._tmp)))
        self.path.chmod(self.path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self._save()

    def _save(self) -> None:
        (self._tmp / "answers.json").write_text(json.dumps(self._answers))

    def pulls(self, sha: str, entries: list[dict]) -> None:
        """Answer `sha` with API entries (dicts with number, title, labels, merged_at)."""
        self.raw(sha, json.dumps(entries))

    def raw(self, sha: str, text: str, status: int = 0, stderr: str = "") -> None:
        self._answers[sha] = {"stdout": text, "status": status, "stderr": stderr}
        self._save()

    def fail(self, sha: str, stderr: str = "boom") -> None:
        self.raw(sha, "", status=1, stderr=stderr)

    def calls(self) -> list[list[str]]:
        if not self._calls.exists():
            return []
        return [json.loads(line) for line in self._calls.read_text().splitlines() if line]
