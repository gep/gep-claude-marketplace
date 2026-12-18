"""PreToolUse hook (the Lean model's `hook`): one Bash or MCP call in, no decision, ask or the halt out.

Both backends off (`GATE_CLEF_ENABLED`, `GATE_JEV_ENABLED` unset or false): the hook prints nothing and
Claude Code behaves as without the plugin. Otherwise the call goes (redacted) to the enabled backends in
order, Clef first, Jev second; the first answer decides: a risky answer asks, any other gives no decision,
so Claude Code's own permissions apply. An enabled backend that does not answer (misconfigured, timeout,
HTTP, network, malformed) falls through to the next. No answer at all, or a plugin fault, halts: `deny` +
`continue: false` with the error. Never `allow`.

Lean model (formal/SimpleGate.lean) -> code; tests/test_lean_conformance.py checks it via formal/oracle.json:

| Lean                                  | Here                                                             |
| ------------------------------------- | ---------------------------------------------------------------- |
| `hook`                                | `GateHook.main` (input, setting) and `GateHook.decide` (call)    |
| `enabled s = []` -> no output         | `main` returns before reading the input                          |
| `Call.tool p`                         | `GateHook.call_of`                                               |
| `Call.badInput`, `Call.crash`         | `HookOut.fault(BAD_INPUT / INTERNAL_ERROR, ...)` in `main`       |
| `Call.pythonMissing`                  | `hooks/gate.sh` (Python lookup fails; never reaches this file)   |
| `e.redact`                            | `ClassifierRequest.build_state`                                         |
| `q b` (the request to backend `b`)    | `GateHook.CLIENTS[b]().ask(state, cfg)` (`ClefClient` / `JevClient`)    |
| `BState.bad` in the chain             | a `BackendConfigError` entry: a `MISCONFIGURED` failure, not sent    |
| `consult q p (enabled s)`             | the loop in `GateHook.decide` (first answer, else all failures)  |
| `judge c (.answer r)`                 | `ClassifierJudge.judge` (reason names the backend)                      |
| `judge c (.down w)` (last `w`)        | `HookOut.unavailable(*failures)` (warning = last failure's kind) |
| `HookOut`, `Down`                     | `hook_out.HookOut`, `down.Down`                                   |
"""

import json
import os
import sys
import time
from collections.abc import Mapping, Sequence
from typing import Any, BinaryIO, ClassVar

from .classifier.classifier_judge import ClassifierJudge
from .classifier.client.classifier_client import ClassifierClient
from .classifier.client.classifier_request import ClassifierRequest
from .classifier.client.clef_client import ClefClient
from .classifier.client.jev_client import JevClient
from .classifier.settings.backend_config_error import BackendConfigError
from .down import Down
from .failure import Failure
from .gate_log import GateLog
from .hook_out import HookOut


class GateHook:
    """Reads one hook input from stdin, decides it and writes the output to stdout."""

    # The client of each backend, by the backend name in its settings.
    CLIENTS: ClassVar[dict[str, type[ClassifierClient]]] = {"clef": ClefClient, "jev": JevClient}

    @classmethod
    def client_for(cls, cfg: Mapping[str, Any]) -> ClassifierClient:
        """A new client for the backend whose settings `cfg` are."""
        return cls.CLIENTS[ClassifierJudge.backend_of(cfg)]()

    @staticmethod
    def _reject_constant(name: str) -> Any:
        # JSON.parse refuses NaN and Infinity; Python's json accepts them by default.
        raise ValueError(f"invalid JSON constant {name}")

    @classmethod
    def parse(cls, stdin: BinaryIO) -> dict:
        """The hook input: a JSON object with a string `tool_name`. Raises ValueError or TypeError otherwise."""
        text = stdin.read().decode("utf-8", errors="replace")
        data = json.loads(text, parse_constant=cls._reject_constant)
        if not isinstance(data, dict) or not isinstance(data.get("tool_name"), str):
            raise TypeError("not a hook input")
        return data

    @staticmethod
    def call_of(data: Mapping[str, Any]) -> dict | None:
        """A Bash call with a string command, or an MCP call; anything else needs no decision."""
        tool = data["tool_name"]
        tool_input = data.get("tool_input")
        if tool == "Bash":
            command = tool_input.get("command") if isinstance(tool_input, dict) else None
            return {"tool": "Bash", "command": command} if isinstance(command, str) else None
        if tool.startswith("mcp__"):
            return {"tool": tool, "input": tool_input if tool_input is not None else {}}
        return None

    @staticmethod
    def write(out: HookOut) -> None:
        text = out.to_json()
        if text is not None:
            sys.stdout.buffer.write(text.encode("utf-8", errors="replace"))
            sys.stdout.buffer.flush()

    @classmethod
    def decide(
        cls,
        call: Mapping[str, Any],
        chain: Mapping[str, Any] | Sequence[Mapping[str, Any] | BackendConfigError],
        record: dict[str, Any],
    ) -> HookOut:
        """Call -> the enabled backends in order -> output. `chain` is one settings dict or a non-empty list of
        settings dicts (usable backends) and `BackendConfigError`s (misconfigured ones, labelled with the backend).
        Fills `record` for GATE_LOG: `backend` (who answered, or None) and `fallback` (the ones that did not)."""
        entries = [chain] if isinstance(chain, Mapping) else list(chain)
        if not entries:
            raise ValueError("decide needs an enabled backend (none enabled means no decision)")
        fallback: list[dict[str, Any]] = []
        record.update(backend=None, fallback=fallback)
        state = ClassifierRequest.build_state(call)
        record["command" if call["tool"] == "Bash" else "input"] = state.get("command", state.get("input"))
        failures: list[Failure] = []
        total_ms = 0
        for entry in entries:
            if isinstance(entry, BackendConfigError):
                backend = entry.backend or "jev"
                failures.append(Failure(backend, Down.MISCONFIGURED, entry.message))
                fallback.append({"backend": backend, "error": f"misconfigured: {entry.message}", "latencyMs": None})
                continue
            cfg = entry
            result = cls.client_for(cfg).ask(state, cfg)
            total_ms += result.get("latencyMs") or 0
            probs = result.get("probabilities")
            if not probs:
                error = str(result.get("error") or "network")
                failures.append(ClassifierJudge.failure(error, cfg))
                fallback.append({"backend": ClassifierJudge.backend_of(cfg), "error": error, "latencyMs": result.get("latencyMs")})
                continue
            prompt = ClassifierRequest._prompt_of(cfg)
            record.update(
                backend=ClassifierJudge.backend_of(cfg),
                probabilities=probs,
                risk=ClassifierJudge.risk(probs, prompt),
                usage=result.get("usage"),
                latencyMs=total_ms,
            )
            return ClassifierJudge.judge(result, cfg)
        record.update(probabilities=None, risk=None, usage=None, latencyMs=total_ms)
        return HookOut.unavailable(*failures)

    @staticmethod
    def chain_of(backends: Any) -> list[Mapping[str, Any] | BackendConfigError]:
        """The enabled backends as `decide` takes them: a config for `ok`, the error for `bad`."""
        return [st.config if st.kind == "ok" else st.error for _, st in backends.enabled]

    @classmethod
    def main(cls, stdin: BinaryIO | None = None, env: Mapping[str, str] | None = None) -> int:
        from .classifier.settings.backends import Backends
        from .gate_config import GateConfig

        stdin = sys.stdin.buffer if stdin is None else stdin
        env = os.environ if env is None else env
        record: dict[str, Any] = {}
        log_path: str | None = None
        out: HookOut | None = None
        try:
            log_path = GateConfig.log_path(env)
            chain = cls.chain_of(Backends.read(env))
            if not chain:
                return 0  # both backends off: Claude Code's own behaviour
            try:
                data = cls.parse(stdin)
            except Exception:  # noqa: BLE001 - any unreadable input is a plugin fault
                out = HookOut.fault(Down.BAD_INPUT)
            else:
                record["tool"] = data["tool_name"]
                call = cls.call_of(data)
                if call is None:
                    return 0
                t0 = time.monotonic()
                out = cls.decide(call, chain, record)
                record.setdefault("latencyMs", round((time.monotonic() - t0) * 1000))
        except Exception as e:  # noqa: BLE001
            out = HookOut.fault(Down.INTERNAL_ERROR, type(e).__name__)
        record.update(
            decision=out.decision,
            reason=out.reason,
            warning=out.warning.value if out.warning else None,
        )
        cls.write(out)
        GateLog.write(log_path, record)
        return 0


def main(stdin: BinaryIO | None = None, env: Mapping[str, str] | None = None) -> int:
    return GateHook.main(stdin, env)
