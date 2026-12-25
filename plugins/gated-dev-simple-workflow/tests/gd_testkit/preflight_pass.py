"""A requirements pass of one flow of a fake repository, and the seeding command on the same repository."""

import json

from gated_dev.requirements.preflight_seed_cli import PreflightSeedCli
from gated_dev.requirements.requirements_store import RequirementsStore


class PreflightPass:
    """`repo` is a `FileFlowRepo` or a `GithubFlowRepo`, `parent` its flow; the test plays the agent."""

    def __init__(self, repo, parent: str) -> None:
        self.repo = repo
        self.parent = parent

    @property
    def store(self) -> RequirementsStore:
        return RequirementsStore(self.repo.state().directory)

    def flow(self, command: str, *argv) -> dict:
        code, line = self.repo.cli(command, "--parent", self.parent, *argv)
        assert code == 0, line
        return line

    def read(self, *argv, **results) -> None:
        """A whole pass: lists, writes the result of each ticket (`results`: `K_1={...}`) and collects batch by batch."""
        for batch in self.flow("requirements", *argv)["batches"]:
            for key in batch:
                self._write_result(key, results.get(key.replace("-", "_"), {}))
            assert self.flow("collect", *batch)["refused"] == []

    def answer(self, key: str, *items: str) -> dict:
        return self.flow("answer", key, *[part for item in items for part in ("--item", item)])

    def seed(self, *argv) -> tuple[int, dict]:
        """`preflight_seed.py` with the fake `git` and `gh` of the repository: the exit code and the JSON line."""
        out: list[str] = []
        code = PreflightSeedCli.main(list(argv), run=self.repo.git, gh_run=self.repo.gh, out=out.append, err=lambda line: None)
        return code, json.loads(out[-1])

    def _write_result(self, key: str, fields: dict) -> None:
        """The result file, as the agent of `key` writes it."""
        source = json.loads(self.store.input_path(key).read_text())
        empty = {"questions": [], "dependsOn": [], "needs": [], "humanWork": [], "provisional": False}
        data = {**empty, "ticketHash": source["ticketHash"], "baseCommit": source["baseCommit"], **fields}
        self.store.result_path(key).write_text(json.dumps(data))
