"""What the hook prints: no decision, `ask`, or the halt (`deny` + stop Claude, with the error).

The Lean model's `HookOut` (formal/SimpleGate.lean). `HookOut.to_json` is the only place
that writes hook output for `PreToolUse`.

Lean model -> code:

| Lean                                       | Here                                                          |
| ------------------------------------------ | ------------------------------------------------------------- |
| `HookOut`                                  | `HookOut` (`decision`, `warning`; `reason` and texts on top)  |
| `HookDecision.none` / `.ask`               | `decision == "none"` / `"ask"`                                |
| `HookDecision.deny` (the halt, with a `Down`) | `HookOut.unavailable` / `HookOut.fault`: `deny` + `continue: false` (A10) |
| `HookDecision.allow`                       | not representable                                             |
"""

import json
from dataclasses import dataclass
from typing import Literal

from .down import Down

# Display names of the backends in user-facing messages.
BACKEND_NAMES = {"clef": "Clef", "jev": "Jev"}

OFF_SWITCH = "GATE_CLEF_ENABLED=0 and GATE_JEV_ENABLED=0 turn the gate off."


@dataclass(frozen=True)
class Failure:
    """One enabled backend that gave no answer: its name, why, and the detail for the reason."""

    backend: str  # "clef" | "jev"
    kind: Down
    detail: str  # e.g. "http 503", "timeout after 1500 ms", "network error", "TYPESAFE_API_KEY is not set"

    def __post_init__(self) -> None:
        if not self.kind.backend:
            raise ValueError(f"{self.kind} is not a backend failure")

    @property
    def text(self) -> str:
        """The failure for the error message, naming the backend."""
        name = BACKEND_NAMES.get(self.backend, self.backend)
        return {
            Down.TIMEOUT: f"{name} did not answer in time ({self.detail.removeprefix('timeout after ')})",
            Down.HTTP: f"{name} returned {self.detail}",
            Down.NETWORK: f"{name} could not be reached",
            Down.MALFORMED: f"{name}'s answer was malformed",
            Down.MISCONFIGURED: f"{name} is misconfigured ({self.detail})",
        }[self.kind]


@dataclass(frozen=True)
class HookOut:
    decision: Literal["none", "ask", "deny"]  # no "allow" in the type; "deny" only for the halt
    reason: str | None = None  # set iff decision is "ask" or "deny"
    warning: Down | None = None  # set iff decision is "deny": why the call could not be checked
    error: str | None = None  # the halt's error text (without prefix)

    def __post_init__(self) -> None:
        if (self.decision in ("ask", "deny")) != (self.reason is not None):
            raise ValueError("a reason comes with ask or deny, and only with them")
        if (self.decision == "deny") != (self.warning is not None):
            raise ValueError("a warning comes with deny (the halt), and only with it")

    @classmethod
    def fault(cls, kind: Down, detail: str | None = None) -> HookOut:
        """A plugin fault: halt with `plugin-fault: <text>`."""
        if not kind.plugin_fault:
            raise ValueError(f"{kind} is not a plugin fault")
        text = {
            Down.BAD_INPUT: "bad hook input",
            Down.PYTHON_MISSING: "no Python >= 3.14 found (set GATE_INFRA_PYTHON)",
            Down.INTERNAL_ERROR: f"internal error ({detail or 'unknown'})",
        }[kind]
        return cls("deny", f"plugin-fault: {text}", kind, text)

    @classmethod
    def unavailable(cls, *failures: Failure) -> HookOut:
        """Every enabled backend was tried and none answered: halt with one `<backend>-unavailable: <detail>`
        per backend joined by `; `; the warning is the last one's kind (model)."""
        if not failures:
            raise ValueError("unavailable needs at least one failure")
        reason = "; ".join(f"{f.backend}-unavailable: {f.detail}" for f in failures)
        return cls("deny", reason, failures[-1].kind, "; ".join(f.text for f in failures))

    def message(self) -> str | None:
        """The error shown to the user (`systemMessage` and `stopReason`), or None when there is none."""
        if self.error is None:
            return None
        return f"destructive-guard: cannot check this call: {self.error}. Claude was stopped. {OFF_SWITCH}"

    def to_json(self) -> str | None:
        """ask -> permissionDecision; deny (halt) -> permissionDecision deny, `continue: false`, `stopReason`
        and `systemMessage`; no decision -> None (no output)."""
        if self.decision == "none":
            return None
        out: dict = {}
        if self.decision == "deny":
            out["continue"] = False
            out["stopReason"] = self.message()
        out["hookSpecificOutput"] = {
            "hookEventName": "PreToolUse",
            "permissionDecision": self.decision,
            "permissionDecisionReason": self.reason,
        }
        if self.decision == "deny":
            out["systemMessage"] = self.message()
        return json.dumps(out, ensure_ascii=False, separators=(",", ":"))
