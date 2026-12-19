"""Runs the guidance CLI in process against a real repository."""

import json

from gated_dev.guidance.guidance_cli import GuidanceCli


class GuidanceCliRunner:
    """`GuidanceCli.main` with captured output; `run` returns the exit code, the stdout lines and the stderr lines."""

    def run(self, *argv: str) -> tuple[int, list[str], list[str]]:
        out: list[str] = []
        err: list[str] = []
        code = GuidanceCli.main(list(argv), out=out.append, err=err.append)
        return code, [line for chunk in out for line in chunk.splitlines()], err

    def lines(self, *argv: str) -> tuple[int, list[dict]]:
        """The exit code and the JSON objects the command printed."""
        code, out, _ = self.run(*argv)
        return code, [json.loads(line) for line in out if line.startswith("{")]
