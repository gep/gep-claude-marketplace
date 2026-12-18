"""HookOut: the only writer of PreToolUse output; it cannot say allow, denies only for the halt and keeps S4."""

import json

import pytest

from destructive_guard.down import Down
from destructive_guard.failure import Failure
from destructive_guard.hook_out import HookOut

OFF = "GATE_CLEF_ENABLED=0 and GATE_JEV_ENABLED=0 turn the gate off."


def halt_message(error: str) -> str:
    return f"destructive-guard: cannot check this call: {error}. Claude was stopped. {OFF}"


def halt_json(reason: str, error: str) -> dict:
    """The halt (A10): deny, stop Claude, and the error as `stopReason` and `systemMessage`."""
    return {
        "continue": False,
        "stopReason": halt_message(error),
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
        "systemMessage": halt_message(error),
    }


def test_none_is_no_output():
    out = HookOut("none")
    assert out.to_json() is None
    assert out.message() is None


def test_ask_bytes():
    out = HookOut("ask", "jev: destructive p=0.90 risk=0.95")
    assert out.message() is None
    assert out.to_json() == (
        '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask",'
        '"permissionDecisionReason":"jev: destructive p=0.90 risk=0.95"}}'
    )


def test_halt_bytes():
    out = HookOut.unavailable(Failure("jev", Down.HTTP, "http 503"))
    assert out.to_json() == (
        '{"continue":false,"stopReason":"destructive-guard: cannot check this call: Jev returned http 503. '
        f'Claude was stopped. {OFF}",'
        '"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny",'
        '"permissionDecisionReason":"jev-unavailable: http 503"},'
        f'"systemMessage":"destructive-guard: cannot check this call: Jev returned http 503. Claude was stopped. {OFF}"}}'
    )


def test_halt_keeps_non_ascii_and_escapes_quotes():
    out = HookOut.unavailable(Failure("jev", Down.MISCONFIGURED, 'GATE_JEV_ENABLED must be 0 or 1, got "ä"'))
    text = out.to_json()
    assert "ä" in text
    assert json.loads(text) == halt_json(
        'jev-unavailable: GATE_JEV_ENABLED must be 0 or 1, got "ä"',
        'Jev is misconfigured (GATE_JEV_ENABLED must be 0 or 1, got "ä")',
    )


@pytest.mark.parametrize("backend", ["clef", "jev"])
@pytest.mark.parametrize(
    ("kind", "detail", "text"),
    [
        (Down.TIMEOUT, "timeout after 1500 ms", "{} did not answer in time (1500 ms)"),
        (Down.HTTP, "http 404", "{} returned http 404"),
        (Down.NETWORK, "network error", "{} could not be reached"),
        (Down.MALFORMED, "malformed answer", "{}'s answer was malformed"),
        (Down.MISCONFIGURED, "TYPESAFE_API_KEY is not set", "{} is misconfigured (TYPESAFE_API_KEY is not set)"),
    ],
)
def test_one_backend_unavailable(backend, kind, detail, text):
    name = {"clef": "Clef", "jev": "Jev"}[backend]
    out = HookOut.unavailable(Failure(backend, kind, detail))
    assert (out.decision, out.warning) == ("deny", kind)
    assert out.reason == f"{backend}-unavailable: {detail}"
    assert out.error == text.format(name)
    assert json.loads(out.to_json()) == halt_json(out.reason, out.error)


def test_chain_unavailable_names_each_backend_in_order():
    out = HookOut.unavailable(
        Failure("clef", Down.NETWORK, "network error"), Failure("jev", Down.TIMEOUT, "timeout after 1500 ms")
    )
    assert (out.decision, out.warning) == ("deny", Down.TIMEOUT)  # the model: the last backend's reason
    assert out.reason == "clef-unavailable: network error; jev-unavailable: timeout after 1500 ms"
    assert out.message() == halt_message("Clef could not be reached; Jev did not answer in time (1500 ms)")


def test_chain_misconfigured_clef_then_jev_down():
    out = HookOut.unavailable(
        Failure("clef", Down.MISCONFIGURED, "GATE_CLEF_URL must use https"), Failure("jev", Down.HTTP, "http 500")
    )
    assert out.warning == Down.HTTP
    assert out.reason == "clef-unavailable: GATE_CLEF_URL must use https; jev-unavailable: http 500"
    assert out.error == "Clef is misconfigured (GATE_CLEF_URL must use https); Jev returned http 500"


@pytest.mark.parametrize(
    ("kind", "detail", "text"),
    [
        (Down.BAD_INPUT, None, "bad hook input"),
        (Down.PYTHON_MISSING, None, "no Python >= 3.14 found (set GATE_INFRA_PYTHON)"),
        (Down.INTERNAL_ERROR, "KeyError", "internal error (KeyError)"),
        (Down.INTERNAL_ERROR, None, "internal error (unknown)"),
    ],
)
def test_plugin_fault_halts(kind, detail, text):
    out = HookOut.fault(kind, detail)
    assert (out.decision, out.warning, out.error) == ("deny", kind, text)
    assert out.reason == f"plugin-fault: {text}"
    assert json.loads(out.to_json()) == halt_json(f"plugin-fault: {text}", text)


def test_fault_texts_match_gate_sh():
    """gate.sh writes the no-Python halt itself; it must say what HookOut.fault says."""
    from dg_testkit import DG

    script = (DG / "hooks" / "gate.sh").read_text(encoding="utf-8")
    assert HookOut.fault(Down.PYTHON_MISSING).error in script
    assert OFF in script
    assert "destructive-guard: cannot check this call: $2. Claude was stopped." in script


@pytest.mark.parametrize("kind", [d for d in Down if not d.plugin_fault])
def test_fault_needs_a_plugin_fault(kind):
    with pytest.raises(ValueError):
        HookOut.fault(kind)


@pytest.mark.parametrize("kind", [d for d in Down if not d.backend])
def test_failure_needs_a_backend_kind(kind):
    with pytest.raises(ValueError):
        Failure("jev", kind, "x")


def test_unavailable_needs_a_failure():
    with pytest.raises(ValueError):
        HookOut.unavailable()


def test_output_never_says_allow_and_denies_only_with_continue_false():
    outs = [
        HookOut("none"),
        HookOut("ask", "r"),
        HookOut.fault(Down.BAD_INPUT),
        HookOut.unavailable(Failure("clef", Down.NETWORK, "network error"), Failure("jev", Down.HTTP, "http 503")),
    ]
    for out in outs:
        text = out.to_json()
        if text is None:
            continue
        assert '"allow"' not in text
        data = json.loads(text)
        halted = data["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert halted == (out.decision == "deny")
        assert ("continue" in data) == halted == ("systemMessage" in data) == ("stopReason" in data)
        if halted:
            assert data["continue"] is False
    with pytest.raises(TypeError):
        HookOut("allow", "r", None, None, extra=1)  # type: ignore[call-arg]


def test_deny_needs_a_reason_and_a_warning():
    with pytest.raises(ValueError):
        HookOut("deny", "r")
    with pytest.raises(ValueError):
        HookOut("deny", None, Down.NETWORK)


@pytest.mark.parametrize("kind", list(Down))
@pytest.mark.parametrize(("decision", "reason"), [("ask", "r"), ("none", None)])
def test_warning_only_with_deny(kind, decision, reason):
    with pytest.raises(ValueError):
        HookOut(decision, reason, kind)  # type: ignore[arg-type]


def test_ask_needs_a_reason_and_none_cannot_have_one():
    with pytest.raises(ValueError):
        HookOut("ask")
    with pytest.raises(ValueError):
        HookOut("none", "reason")


def test_down_matches_the_model():
    """The Lean `Down`: five backend failures and three plugin faults, each exactly one of the two."""
    assert [d.value for d in Down] == [
        "timeout", "http", "network", "malformed", "misconfigured", "badInput", "pythonMissing", "internalError",
    ]
    assert {d for d in Down if d.backend} == {Down.TIMEOUT, Down.HTTP, Down.NETWORK, Down.MALFORMED, Down.MISCONFIGURED}
    assert {d for d in Down if d.plugin_fault} == {Down.BAD_INPUT, Down.PYTHON_MISSING, Down.INTERNAL_ERROR}
    assert all(d.backend != d.plugin_fault for d in Down)


def test_down_names_match_the_lean_model():
    from dg_testkit import DG

    lean = (DG / "formal" / "SimpleGate.lean").read_text(encoding="utf-8")
    block = lean.split("inductive Down where", 1)[1].split("deriving", 1)[0]
    names = [n.strip() for line in block.splitlines() for n in line.strip().lstrip("|").split("|") if n.strip()]
    assert names == [d.value for d in Down]
