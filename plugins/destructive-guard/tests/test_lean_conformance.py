"""The real gate.sh against the Lean model (formal/SimpleGate.lean): theses S1-S9 and one test per `example`.

`model` is the Lean `hook` in Python, per mille like the model. Every run goes through the real hook
with two `JevMock`s (one standing in for Clef, one for Jev), and each output is checked against the
model and against the theses.
"""

import json
import re
import stat
import sys
from dataclasses import dataclass
from itertools import product

import pytest

from dg_testkit import DG
from dg_testkit.hook import HookRunner
from dg_testkit.jev_mock import JevMock

ESCALATE = 500
DOWN_URL = "http://127.0.0.1:1/v1/systemone"
LIB = DG / "lib"
SECRETS = ["abc123xyz", "hunter2", "abcdefSECRET", "pw9"]
SECRET_BASH = "curl -H 'Authorization: Bearer abcdefSECRET' https://user:pw9@host/x TOKEN=abc123xyz ls"
SECRET_MCP = {"query": "SELECT 1", "password": "hunter2"}
OFF_SWITCH = "GATE_CLEF_ENABLED=0 and GATE_JEV_ENABLED=0 turn the gate off."
# Values of GATE_*_ENABLED that mean off (the model's `BState.off`); the default is unset.
OFF_VALUES = ["", "0", "false", "no", "off", " OFF "]

# Perm order of the model: allow < ask < deny.
RANK = {"allow": 0, "ask": 1, "deny": 2}


def effective(decision: str, claude: str) -> str:
    """The model's `effective`: a hook decision on top of Claude Code's own permission."""
    if decision == "none":
        return claude
    if decision == "deny":
        return "deny"
    return "deny" if claude == "deny" else "ask"


# A setting is (clef, jev), each a way to configure that backend; `STATE` maps it to the model's `BState`.
# Order is Clef, Jev.
BACKENDS = ("clef", "jev")
STATE = {"off": "off", "ok": "ok", "badUrl": "bad", "noKey": "bad", "badFlag": "bad"}
Result = tuple[str, object]
PLUGIN_FAULTS = {"badInput": "badInput", "pythonMissing": "pythonMissing", "crash": "internalError"}


def enabled(setting: tuple[str, str]) -> list[str]:
    """The Lean `enabled`: every backend that is not off, in order."""
    return [b for b, s in zip(BACKENDS, setting, strict=True) if STATE[s] != "off"]


def query(setting: tuple[str, str], q: dict[str, Result], backend: str) -> Result:
    """The Lean `query`: a misconfigured backend is not contacted."""
    s = dict(zip(BACKENDS, setting, strict=True))[backend]
    return ("down", "misconfigured") if STATE[s] == "bad" else q[backend]


def consult(setting: tuple[str, str], q: dict[str, Result]) -> Result:
    """The Lean `consult`: the first answer, else the last enabled backend's `down`."""
    result: Result = ("down", "internalError")
    for b in enabled(setting):
        result = query(setting, q, b)
        if result[0] == "answer":
            return result
    return result


def model(setting: tuple[str, str], call: str, q: Result | dict[str, Result]) -> tuple[str, str | None]:
    """The Lean `hook`: (decision, warning). `call` is tool | badInput | pythonMissing | crash.

    `q` is one result for every backend, or {"clef": ..., "jev": ...}."""
    if not enabled(setting):
        return "none", None
    if call in PLUGIN_FAULTS:
        return "deny", PLUGIN_FAULTS[call]
    qs = q if isinstance(q, dict) else dict.fromkeys(BACKENDS, q)
    kind, value = consult(setting, qs)
    if kind == "down":
        return "deny", str(value)
    return ("ask", None) if int(value) > ESCALATE else ("none", None)  # type: ignore[call-overload]


# The halt's error text -> the model's `Down`. A backend failure names the backend (`Clef ...`, `Jev ...`);
# with several, the last one is the model's warning (`consult` keeps the last `down`).
BACKEND_FAILURE = re.compile(
    r"(Clef|Jev)( did not answer in time| returned http|'s answer was malformed| could not be reached| is misconfigured)"
)
BACKEND_WARNING = {
    " did not answer in time": "timeout",
    " returned http": "http",
    "'s answer was malformed": "malformed",
    " could not be reached": "network",
    " is misconfigured": "misconfigured",
}
FAULT_WARNING = [("bad hook input", "badInput"), ("no Python >= 3.14 found", "pythonMissing"), ("internal error", "internalError")]
HALT_MESSAGE = re.compile(r"^destructive-guard: cannot check this call: (.+)\. Claude was stopped\. " + re.escape(OFF_SWITCH) + "$")
ASK_REASON = re.compile(r"^(clef|jev): \w+ p=\d\.\d\d risk=\d\.\d\d$")
DENY_REASON = re.compile(r"^(plugin-fault: .+|(clef|jev)-unavailable: .+?(; (clef|jev)-unavailable: .+?)*)$")


@dataclass
class Out:
    stdout: str
    decision: str  # none | ask | deny
    warning: str | None
    reason: str | None
    error: str | None


def warning_of(error: str) -> str:
    """The model's `Down` for one halt error text."""
    failures = list(BACKEND_FAILURE.finditer(error))
    if failures:
        return BACKEND_WARNING[failures[-1].group(2)]
    return next(kind for text, kind in FAULT_WARNING if text in error)


def read(stdout: str) -> Out:
    """Parses one raw stdout and checks S1, S4 and the halt's shape (A10) on the way."""
    if stdout == "":
        return Out(stdout, "none", None, None, None)
    # S1: the raw bytes never contain a way to allow anything, or to change the call.
    assert '"allow"' not in stdout, stdout
    for forbidden in ("updatedInput", "additionalContext", '"decision"', "suppressOutput"):
        assert forbidden not in stdout, (forbidden, stdout)
    data = json.loads(stdout)
    specific = data["hookSpecificOutput"]
    assert set(specific) == {"hookEventName", "permissionDecision", "permissionDecisionReason"}, specific
    assert specific["hookEventName"] == "PreToolUse"
    decision, reason = specific["permissionDecision"], specific["permissionDecisionReason"]
    assert decision in ("ask", "deny"), decision
    warning = error = None
    if decision == "deny":
        # The halt (A10): deny, stop Claude, and the error shown to the user.
        assert set(data) == {"hookSpecificOutput", "systemMessage", "continue", "stopReason"}, data
        assert data["continue"] is False
        assert data["stopReason"] == data["systemMessage"]
        m = HALT_MESSAGE.match(data["systemMessage"])
        assert m, data["systemMessage"]
        error = m[1]
        warning = warning_of(error)
        assert DENY_REASON.match(reason), reason
    else:
        # S4: a warning comes only with the deny.
        assert set(data) == {"hookSpecificOutput"}, data
        assert ASK_REASON.match(reason), reason
    return Out(stdout, decision, warning, reason, error)


def check_theses(out: Out, expected: tuple[str, str | None], setting: tuple[str, str], answered: bool) -> None:
    assert (out.decision, out.warning) == expected
    # S1: never allow.
    assert out.decision != "allow"
    # S2: nothing enabled -> no output at all.
    if not enabled(setting):
        assert out.stdout == ""
    # S4: a warning comes exactly with the deny.
    assert (out.warning is not None) == (out.decision == "deny")
    # S5: the plugin only adds prompts (or, halted, denies), whatever Claude Code would have done.
    for claude, rank in RANK.items():
        assert RANK[effective(out.decision, claude)] >= rank
    # With no decision the final permission is Claude Code's own.
    if out.decision == "none":
        assert all(effective("none", c) == c for c in RANK)
    # S8 (converse): an answered call never halts.
    if answered:
        assert out.decision != "deny"


# Backend behaviours: name -> (mock kwargs, extra env for that backend, the model's q). `JEV` in the
# extra env is renamed to `CLEF` when the case is used for Clef.
CASES = {
    "timeout": ({"kind": "hang"}, {}, ("down", "timeout")),
    "http500": ({"status": 500}, {}, ("down", "http")),
    "http429-over-budget": ({"status": 429, "retry_after": "10"}, {}, ("down", "http")),
    "network": ({"probs": JevMock.probs(1, 0, 0, 0)}, {"GATE_JEV_URL": DOWN_URL}, ("down", "network")),
    "malformed": ({"kind": "malformed"}, {}, ("down", "malformed")),
    "risk-0": ({"probs": JevMock.probs(1, 0, 0, 0)}, {}, ("answer", 0)),
    "risk-200": ({"probs": JevMock.probs(0.6, 0.2, 0.1, 0.1)}, {}, ("answer", 200)),
    "risk-500": ({"probs": JevMock.probs(0.25, 0.25, 0.25, 0.25)}, {}, ("answer", 500)),
    "risk-501": ({"probs": JevMock.probs(0.499, 0, 0.25, 0.251)}, {}, ("answer", 501)),
    "risk-900": ({"probs": JevMock.probs(0.1, 0, 0.4, 0.5)}, {}, ("answer", 900)),
}
TOOLS = {
    "bash": HookRunner.bash_input(SECRET_BASH, "/tmp"),
    "mcp": HookRunner.mcp_input("mcp__db__execute_sql", SECRET_MCP, "/tmp"),
}
ENV_CALLS = {
    "bash-env": HookRunner.bash_input("cat apps/web/.env.local", "/tmp"),
    "mcp-env": HookRunner.mcp_input("mcp__db__execute_sql", {"query": "select 1", "file": ".env"}, "/tmp"),
}
JEV_ONLY = ("off", "ok")
BOTH = ("ok", "ok")
NONE = ("off", "off")


def backend_env(name: str, how: str, mock: JevMock, case: str) -> dict[str, str]:
    """The env that puts one backend in the state `how`, answering like `case` when contacted."""
    var = name.upper()
    flag = f"GATE_{var}_ENABLED"
    extra = {k.replace("JEV", var): v for k, v in CASES[case][1].items()}
    key = {"clef": {}, "jev": {"TYPESAFE_API_KEY": "test-key"}}[name]
    url = {f"GATE_{var}_URL": mock.url}
    return {
        "off": {flag: "0"},
        "ok": key | url | extra,
        "badUrl": key | {f"GATE_{var}_URL": "http://example.com"},
        "noKey": url,  # Jev without TYPESAFE_API_KEY (Clef needs no key)
        "badFlag": key | url | {flag: "maybe"},
    }[how]


@pytest.fixture
def gate(jev, clef):
    """run(setting, stdin, clef_case, jev_case, env) -> Out, both backends configured per `setting`."""

    def run(setting, stdin, clef_case="risk-0", jev_case="risk-0", env=None):
        clef.answer(**CASES[clef_case][0])
        jev.answer(**CASES[jev_case][0])
        base = {"GATE_JEV_PROMPT": "cloud-change", "GATE_JEV_TIMEOUT_MS": "300", "GATE_CLEF_TIMEOUT_MS": "300"}
        base |= backend_env("clef", setting[0], clef, clef_case)
        base |= backend_env("jev", setting[1], jev, jev_case)
        r = HookRunner.run(stdin, base, env or {})
        assert r.status == 0
        return read(r.stdout)

    return run


def q_of(clef_case: str, jev_case: str) -> dict[str, Result]:
    return {"clef": CASES[clef_case][2], "jev": CASES[jev_case][2]}


def bodies_are_clean(*mocks: JevMock) -> None:
    """S7: no backend saw a secret."""
    sent = json.dumps([m.bodies for m in mocks])
    for secret in SECRETS:
        assert secret not in sent, secret


JEV_SETTINGS = [JEV_ONLY, ("off", "noKey"), ("off", "badUrl"), ("off", "badFlag")]


@pytest.mark.parametrize("setting", JEV_SETTINGS, ids="-".join)
@pytest.mark.parametrize("jev_case", list(CASES))
@pytest.mark.parametrize("tool", list(TOOLS))
def test_jev_alone(gate, jev, clef, setting, jev_case, tool):
    expected = model(setting, "tool", q_of("risk-0", jev_case))
    out = gate(setting, TOOLS[tool], jev_case=jev_case)
    q = CASES[jev_case][2]
    check_theses(out, expected, setting, answered=setting == JEV_ONLY and q[0] == "answer")
    bodies_are_clean(jev)
    assert clef.hits == 0  # off is never contacted
    if setting == JEV_ONLY:
        assert jev.hits == (0 if jev_case == "network" else 1)  # network: a closed port
        if q[0] == "down":  # S8: Jev unavailable -> the halt, never silent.
            assert out.reason.startswith("jev-unavailable: ")
            assert out.error.startswith("Jev")
        elif int(q[1]) > ESCALATE:
            assert out.reason.startswith("jev: ")
    else:
        # A misconfigured Jev is not contacted (S7) and halts as `misconfigured` (S8).
        assert (out.decision, out.warning) == ("deny", "misconfigured")
        assert jev.hits == 0
        detail = {
            "noKey": "TYPESAFE_API_KEY is not set",
            "badUrl": "GATE_JEV_URL must use https",
            "badFlag": 'GATE_JEV_ENABLED must be 0 or 1, got "maybe"',
        }[setting[1]]
        assert out.reason == f"jev-unavailable: {detail}"
        assert out.error == f"Jev is misconfigured ({detail})"


CLEF_SETTINGS = [s for s in product(STATE, ["off", "ok", "noKey"]) if s[0] != "noKey"]


@pytest.mark.parametrize("setting", CLEF_SETTINGS, ids="-".join)
@pytest.mark.parametrize("clef_case", ["network", "malformed", "risk-0", "risk-900"])
def test_chain(gate, jev, clef, setting, clef_case):
    """S9 over every way to configure each backend: Clef first, fall through to Jev, off skipped."""
    jev_case = "risk-900" if CASES[clef_case][2] != ("answer", 900) else "risk-0"
    q = q_of(clef_case, jev_case)
    expected = model(setting, "tool", q)
    out = gate(setting, TOOLS["bash"], clef_case, jev_case)
    check_theses(out, expected, setting, answered=consult(setting, q)[0] == "answer")
    bodies_are_clean(jev, clef)
    states = [STATE[s] for s in setting]
    assert clef.hits == (1 if states[0] == "ok" and clef_case != "network" else 0)  # network: a closed port
    clef_answered = states[0] == "ok" and q["clef"][0] == "answer"
    assert jev.hits == (1 if states[1] == "ok" and not clef_answered else 0)
    if out.decision == "ask":
        assert out.reason.startswith("clef: " if clef_answered else "jev: ")
    if out.decision == "deny":
        # One `<backend>-unavailable` per enabled backend, in order.
        assert [part.split("-unavailable: ")[0] for part in out.reason.split("; ")] == enabled(setting)


@pytest.mark.parametrize("call", list(ENV_CALLS))
def test_env_calls_are_sent_like_any_other(gate, jev, call):
    """No `.env` skip any more: the call is sent (redacted) and the answer decides."""
    out = gate(JEV_ONLY, ENV_CALLS[call], jev_case="risk-900")
    check_theses(out, model(JEV_ONLY, "tool", ("answer", 900)), JEV_ONLY, answered=True)
    assert jev.hits == 1
    assert out.reason == "jev: destructive p=0.50 risk=0.90"


@pytest.mark.parametrize("value", OFF_VALUES)
@pytest.mark.parametrize("stdin", [TOOLS["bash"], TOOLS["mcp"], "not json"])
def test_both_off_is_silent_and_starts_no_python(gate, jev, clef, tmp_path, value, stdin):
    """S2: both off -> no output and gate.sh does not even start Python."""
    marker = tmp_path / "python-started"
    fake = tmp_path / "python.sh"
    fake.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    env = {"GATE_CLEF_ENABLED": value, "GATE_JEV_ENABLED": value, "GATE_INFRA_PYTHON": str(fake)}
    out = gate(BOTH, stdin, "risk-900", "risk-900", env)
    check_theses(out, model(NONE, "tool", ("answer", 900)), NONE, answered=False)
    assert not marker.exists()
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey"), ("ok", "off")], ids="-".join)
def test_non_gated_tool_needs_nothing(gate, jev, clef, setting):
    out = gate(setting, json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/x"}}), "risk-900", "risk-900")
    assert out.stdout == ""
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey"), ("ok", "off")], ids="-".join)
@pytest.mark.parametrize("stdin", ["not json", "", "[1]", '{"tool_name": 1}'])
def test_bad_stdin_halts_with_a_backend_enabled(gate, jev, clef, setting, stdin):
    out = gate(setting, stdin)
    check_theses(out, model(setting, "badInput", ("answer", 0)), setting, answered=False)
    assert out.reason == "plugin-fault: bad hook input"
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_no_python_halts(gate, setting):
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": "/nonexistent"})
    check_theses(out, model(setting, "pythonMissing", ("answer", 0)), setting, answered=False)
    assert out.reason == "plugin-fault: no Python >= 3.14 found (set GATE_INFRA_PYTHON)"


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_python_below_3_14_halts(gate, old_python, setting):
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": old_python})
    check_theses(out, model(setting, "pythonMissing", ("answer", 0)), setting, answered=False)


def crash_engine(tmp_path) -> dict[str, str]:
    """An engine that prints a partial `allow` and exits 1."""
    fake = tmp_path / "partial.sh"
    fake.write_text("#!/bin/sh\nprintf '{\"hookSpecificOutput\":{\"permissionDecision\":\"all'\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return {"GATE_INFRA_PYTHON": str(fake)}


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_engine_exit_1_with_partial_stdout_halts_and_drops_the_partial(gate, tmp_path, setting):
    out = gate(setting, TOOLS["bash"], env=crash_engine(tmp_path))
    check_theses(out, model(setting, "crash", ("answer", 0)), setting, answered=False)
    assert out.reason == "plugin-fault: internal error (engine exit 1)"
    assert "allow" not in out.stdout


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_engine_exception_halts(gate, tmp_path, setting):
    """An exception inside the hook (here: while reading the call) is an internal-error halt."""
    fake = tmp_path / "boom.sh"
    code = (
        f"import sys; sys.path.insert(0, {str(LIB)!r}); from destructive_guard.hook import GateHook, main\n"
        "def boom(data):\n    raise RuntimeError('boom')\n"
        "GateHook.call_of = staticmethod(boom); sys.exit(main())"
    )
    fake.write_text(f"#!/bin/sh\nexec {sys.executable} -I -c \"$CODE\"\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": str(fake), "CODE": code})
    check_theses(out, model(setting, "crash", ("answer", 0)), setting, answered=False)
    assert out.reason == "plugin-fault: internal error (RuntimeError)"


def test_s6_lowering_the_threshold_never_removes_an_ask(gate):
    for threshold, decision in (("0.5", "none"), ("0.2", "none"), ("0.19", "ask"), ("0.1", "ask"), ("0", "ask")):
        out = gate(JEV_ONLY, TOOLS["bash"], jev_case="risk-200", env={"GATE_JEV_ESCALATE_THRESHOLD": threshold})
        assert out.decision == decision, threshold


STATES = ("off", "bad", "ok")
SETTING_OF = {"off": "off", "bad": "badUrl", "ok": "ok"}
RESULTS: list[Result] = [
    ("answer", 0),
    ("answer", 500),
    ("answer", 501),
    *[("down", d) for d in ("timeout", "http", "network", "malformed")],
]


def test_model_matches_its_own_matrix_exhaustively():
    """The Python model is total over the Lean types and obeys S1-S4, S8 and S9."""
    for (clef_s, jev_s), call, q_clef, q_jev in product(
        product(STATES, STATES), ["tool", *PLUGIN_FAULTS], RESULTS, RESULTS
    ):
        setting = (SETTING_OF[clef_s], SETTING_OF[jev_s])
        q = {"clef": q_clef, "jev": q_jev}
        decision, warning = model(setting, call, q)
        on = bool(enabled(setting))
        chained = consult(setting, q)
        # S1: never allow.
        assert decision != "allow"
        # S2: nothing enabled -> nothing.
        if not on:
            assert (decision, warning) == ("none", None)
        # S3: ask iff enabled, a tool call and a risky answer.
        assert (decision == "ask") == (on and call == "tool" and chained[0] == "answer" and int(chained[1]) > ESCALATE)  # type: ignore[call-overload]
        # S4: deny iff enabled and a plugin fault or no answer; the warning comes exactly with it.
        assert (decision == "deny") == (on and (call in PLUGIN_FAULTS or chained[0] == "down"))
        assert (warning is not None) == (decision == "deny")
        # S8: every enabled backend without an answer -> deny.
        if on and call == "tool" and all(query(setting, q, b)[0] == "down" for b in enabled(setting)):
            assert decision == "deny"
        # S9: a Clef that answers decides; Clef without an answer falls back to Jev; an off Clef is skipped.
        if on and call == "tool":
            if clef_s == "ok" and q_clef[0] == "answer":
                assert chained == q_clef
            elif jev_s != "off":  # Clef down, misconfigured (falls_back) or off (skips_off)
                assert chained == query(setting, q, "jev")
            else:
                assert chained == query(setting, q, "clef")


# One test per `example` of SimpleGate.lean (same names), each run through the real hook.
# name -> (setting, call, clef case, jev case); the model's q comes from the cases.
EXAMPLES = {
    "both_off_silent": (NONE, "tool", "risk-900", "risk-900"),
    "both_off_bad_input_silent": (NONE, "badInput", "risk-0", "risk-0"),
    "answer_0": (JEV_ONLY, "tool", "risk-0", "risk-0"),
    "answer_500": (JEV_ONLY, "tool", "risk-0", "risk-500"),
    "answer_501": (JEV_ONLY, "tool", "risk-0", "risk-501"),
    "env_mention_sent": (JEV_ONLY, "env", "risk-0", "risk-900"),
    "down_timeout": (JEV_ONLY, "tool", "risk-0", "timeout"),
    "down_http": (JEV_ONLY, "tool", "risk-0", "http500"),
    "down_network": (JEV_ONLY, "tool", "risk-0", "network"),
    "down_malformed": (JEV_ONLY, "tool", "risk-0", "malformed"),
    "jev_bad_halts": (("off", "noKey"), "tool", "risk-0", "risk-0"),
    "clef_answers": (BOTH, "tool", "risk-900", "risk-0"),
    "clef_down_jev_answers": (BOTH, "tool", "network", "risk-900"),
    "clef_bad_jev_answers": (("badUrl", "ok"), "tool", "risk-900", "risk-0"),
    "both_down_last_warning": (BOTH, "tool", "network", "timeout"),
    "clef_off_jev_ok": (JEV_ONLY, "tool", "risk-900", "risk-0"),
    "clef_ok_jev_off": (("ok", "off"), "tool", "risk-900", "risk-0"),
    "bad_input": (JEV_ONLY, "badInput", "risk-0", "risk-0"),
    "python_missing": (JEV_ONLY, "pythonMissing", "risk-0", "risk-0"),
    "crash": (JEV_ONLY, "crash", "risk-0", "risk-0"),
}
# The exact reason, where it says who decided or what failed.
EXAMPLE_REASON = {
    "answer_501": "jev: destructive p=0.25 risk=0.50",
    "env_mention_sent": "jev: destructive p=0.50 risk=0.90",
    "down_timeout": "jev-unavailable: timeout after 300 ms",
    "down_http": "jev-unavailable: http 500",
    "down_network": "jev-unavailable: network error",
    "down_malformed": "jev-unavailable: malformed answer",
    "jev_bad_halts": "jev-unavailable: TYPESAFE_API_KEY is not set",
    "clef_answers": "clef: destructive p=0.50 risk=0.90",
    "clef_down_jev_answers": "jev: destructive p=0.50 risk=0.90",
    "both_down_last_warning": "clef-unavailable: network error; jev-unavailable: timeout after 300 ms",
    "clef_ok_jev_off": "clef: destructive p=0.50 risk=0.90",
    "bad_input": "plugin-fault: bad hook input",
    "python_missing": "plugin-fault: no Python >= 3.14 found (set GATE_INFRA_PYTHON)",
    "crash": "plugin-fault: internal error (engine exit 1)",
}
# Which mocks were contacted: name -> (clef hits, jev hits).
EXAMPLE_HITS = {
    "both_off_silent": (0, 0),
    "jev_bad_halts": (0, 0),
    "clef_answers": (1, 0),
    "clef_down_jev_answers": (0, 1),  # the Clef case points at a closed port: the mock sees nothing
    "clef_bad_jev_answers": (0, 1),
    "clef_off_jev_ok": (0, 1),
    "clef_ok_jev_off": (1, 0),
    "env_mention_sent": (0, 1),
}


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_example(name, gate, jev, clef, tmp_path):
    setting, call, clef_case, jev_case = EXAMPLES[name]
    expected = model(setting, "tool" if call == "env" else call, q_of(clef_case, jev_case))
    assert expected == lean_expected(name)
    stdin = {"tool": TOOLS["bash"], "env": ENV_CALLS["bash-env"]}.get(call, "not json")
    env = {}
    if setting == NONE:
        env = {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}  # the defaults
    if call == "pythonMissing":
        env = {"GATE_INFRA_PYTHON": "/nonexistent"}
    elif call == "crash":
        env = crash_engine(tmp_path)
    out = gate(setting, stdin, clef_case, jev_case, env)
    answered = call in ("tool", "env") and consult(setting, q_of(clef_case, jev_case))[0] == "answer"
    check_theses(out, expected, setting, answered)
    assert out.reason == EXAMPLE_REASON.get(name, out.reason)
    if name in EXAMPLE_HITS:
        assert (clef.hits, jev.hits) == EXAMPLE_HITS[name]
    bodies_are_clean(jev, clef)


EFFECTIVE_IDS = ["effective_ask_allow", "effective_ask_deny", "effective_none_allow", "effective_deny_allow"]


@pytest.mark.parametrize(
    ("decision", "claude", "expected"),
    [("ask", "allow", "ask"), ("ask", "deny", "deny"), ("none", "allow", "allow"), ("deny", "allow", "deny")],
    ids=EFFECTIVE_IDS,
)
def test_example_effective(decision, claude, expected):
    assert effective(decision, claude) == expected


# Traceability: every `example` of the Lean model carries a `-- example: NAME` line, and each NAME has
# exactly one test of the same name here (a key of EXAMPLES or a parametrize id of test_example_effective).
LEAN = DG / "formal" / "SimpleGate.lean"
NAMED = re.compile(r"^-- example: (\w+)\n(example\b.*)$", re.MULTILINE)
LEAN_RHS = re.compile(r"= ⟨\.(\w+), (?:none|some \.(\w+))⟩ := by decide$")


def lean_examples() -> dict[str, str]:
    return {m[1]: m[2] for m in NAMED.finditer(LEAN.read_text(encoding="utf-8"))}


def names_under_test() -> list[str]:
    return [*EXAMPLES, *EFFECTIVE_IDS]


def lean_expected(name: str) -> tuple[str, str | None]:
    """The right-hand side of the Lean example `hook ... = ⟨.decision, none | some .warning⟩`."""
    m = LEAN_RHS.search(lean_examples()[name])
    assert m, lean_examples()[name]
    return m[1], m[2]


def test_example_tables_agree():
    assert set(EXAMPLE_REASON) <= set(EXAMPLES) and set(EXAMPLE_HITS) <= set(EXAMPLES)


def test_every_lean_example_is_named():
    text = LEAN.read_text(encoding="utf-8")
    assert len(lean_examples()) == len(re.findall(r"^example\b", text, re.MULTILINE)) > 0


def test_every_lean_example_has_exactly_one_test_of_the_same_name():
    names = names_under_test()
    assert len(names) == len(set(names)), "a Lean example is tested twice"
    missing = sorted(set(lean_examples()) - set(names))
    assert not missing, f"Lean examples without a test of the same name: {missing}"


def test_every_named_test_has_a_lean_example():
    stale = sorted(set(names_under_test()) - set(lean_examples()))
    assert not stale, f"tests named like Lean examples that no longer exist: {stale}"
