"""The real gate.sh against the Lean model (formal/SimpleGate.lean): theses S1-S10 and every named example.

Everything the tests know about the model comes from `formal/oracle.json`, which Lean writes
(`lake exe oracle`, see formal/Oracle.lean); Python never reads Lean source and has no copy of the
model. The file holds the named examples (proved in Lean by `examples_hold`) and the model's output
for a grid of inputs. CI regenerates it and fails when it differs from the committed one.

Every run goes through the real hook with two `JevMock`s (one standing in for Clef, one for Jev). Its
output must equal the model's row for the same inputs and obey the theses.
"""

import json
import re
import stat
import sys
from dataclasses import dataclass
from itertools import product

import pytest

from dg_testkit import DG
from dg_testkit.hook_runner import HookRunner
from dg_testkit.jev_mock import JevMock

ORACLE = json.loads((DG / "formal" / "oracle.json").read_text(encoding="utf-8"))
DOWN_URL = "http://127.0.0.1:1/v1/systemone"
LIB = DG / "lib"
SECRETS = ["abc123xyz", "hunter2", "abcdefSECRET", "pw9"]
SECRET_BASH = "curl -H 'Authorization: Bearer abcdefSECRET' https://user:pw9@host/x TOKEN=abc123xyz ls"
SECRET_MCP = {"query": "SELECT 1", "password": "hunter2"}
OFF_SWITCH = "DESTRUCTIVE_GATE_ENABLED=0 turns the whole plugin off."
# Values of GATE_*_ENABLED that mean off (the model's `BState.off`); the default is unset.
OFF_VALUES = ["", "0", "false", "no", "off", " OFF "]

# Perm order of the model: allow < ask < deny.
RANK = {"allow": 0, "ask": 1, "deny": 2}

# A concrete setting is (clef, jev), each a way to configure that backend; `STATE` maps it to the
# model's `BState`. Order is Clef, Jev.
BACKENDS = ("clef", "jev")
STATE = {"off": "off", "ok": "ok", "badUrl": "bad", "noKey": "bad", "badFlag": "bad"}
# The concrete way a model `bad` backend is set up in the examples.
BAD = {"clef": "badUrl", "jev": "noKey"}
FAULTS = ("badInput", "pythonMissing", "crash")
Result = tuple[str, object]
Row = dict


def result(r: list | None) -> Result | None:
    return None if r is None else (r[0], r[1])


def row_key(master: str, clef: str, jev: str, call: str, q: dict[str, Result] | None) -> tuple:
    return master, clef, jev, call, None if q is None else (q["clef"], q["jev"])


GRID: dict[tuple, Row] = {
    row_key(r["master"], r["clef"], r["jev"], r["call"], r["q"] and {b: result(r["q"][b]) for b in BACKENDS}): r
    for r in ORACLE["grid"]
}
# DESTRUCTIVE_GATE_ENABLED for each model `Master` (unset is the default, on).
MASTER_ENV = {"on": {}, "off": {"DESTRUCTIVE_GATE_ENABLED": "0"}, "bad": {"DESTRUCTIVE_GATE_ENABLED": "maybe"}}
EFFECTIVE = {(r["decision"], r["claude"]): r["out"] for r in ORACLE["effective"]}
EXAMPLES: dict[str, Row] = {x["name"]: x for x in ORACLE["examples"]}


def model(setting: tuple[str, str], call: str, q: dict[str, Result] | None = None, master: str = "on") -> Row:
    """The model's row for a concrete setting and call; `q` (each backend's result) for tool calls."""
    return GRID[row_key(master, STATE[setting[0]], STATE[setting[1]], call, q if call == "tool" else None)]


def effective(decision: str, claude: str) -> str:
    """The model's `effective`: a hook decision on top of Claude Code's own permission."""
    return EFFECTIVE[(decision, claude)]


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


def answered(row: Row) -> bool:
    return row["chain"] is not None and row["chain"][0] == "answer"


def check_theses(out: Out, row: Row) -> None:
    """The real output equals the model's row and obeys the theses."""
    assert (out.decision, out.warning) == (row["decision"], row["warning"])
    # S1: never allow.
    assert out.decision != "allow"
    # S2: nothing enabled -> no output at all.
    if not row["enabled"]:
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
    if answered(row):
        assert out.decision != "deny"


# Backend behaviours: name -> (mock kwargs, extra env for that backend, the model's result). `JEV` in
# the extra env is renamed to `CLEF` when the case is used for Clef.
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
# The model's result -> the first case that produces it.
CASE_OF: dict[Result, str] = {}
for _name, (_, _, _q) in CASES.items():
    CASE_OF.setdefault(_q, _name)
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
    row = model(setting, "tool", q_of("risk-0", jev_case))
    out = gate(setting, TOOLS[tool], jev_case=jev_case)
    q = CASES[jev_case][2]
    check_theses(out, row)
    bodies_are_clean(jev)
    assert clef.hits == 0  # off is never contacted
    if setting == JEV_ONLY:
        assert jev.hits == (0 if jev_case == "network" else 1)  # network: a closed port
        if q[0] == "down":  # S8: Jev unavailable -> the halt, never silent.
            assert out.reason.startswith("jev-unavailable: ")
            assert out.error.startswith("Jev")
        elif row["decision"] == "ask":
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
    row = model(setting, "tool", q)
    out = gate(setting, TOOLS["bash"], clef_case, jev_case)
    check_theses(out, row)
    bodies_are_clean(jev, clef)
    states = [STATE[s] for s in setting]
    assert clef.hits == (1 if states[0] == "ok" and clef_case != "network" else 0)  # network: a closed port
    clef_answered = states[0] == "ok" and q["clef"][0] == "answer"
    assert jev.hits == (1 if states[1] == "ok" and not clef_answered else 0)
    if out.decision == "ask":
        assert out.reason.startswith("clef: " if clef_answered else "jev: ")
    if out.decision == "deny":
        # One `<backend>-unavailable` per enabled backend, in order.
        assert [part.split("-unavailable: ")[0] for part in out.reason.split("; ")] == row["enabled"]


@pytest.mark.parametrize("call", list(ENV_CALLS))
def test_env_calls_are_sent_like_any_other(gate, jev, call):
    """No `.env` skip any more: the call is sent (redacted) and the answer decides."""
    out = gate(JEV_ONLY, ENV_CALLS[call], jev_case="risk-900")
    check_theses(out, model(JEV_ONLY, "tool", q_of("risk-0", "risk-900")))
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
    check_theses(out, model(NONE, "tool", q_of("risk-900", "risk-900")))
    assert not marker.exists()
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("value", OFF_VALUES[1:])
@pytest.mark.parametrize("setting", [BOTH, JEV_ONLY, ("off", "noKey"), ("badFlag", "badUrl")], ids="-".join)
@pytest.mark.parametrize("stdin", [TOOLS["bash"], TOOLS["mcp"], "not json"])
def test_master_off_is_silent_and_starts_no_python(gate, jev, clef, tmp_path, value, setting, stdin):
    """S10: DESTRUCTIVE_GATE_ENABLED=0 -> no output, whatever the backends, and no Python is started."""
    marker = tmp_path / "python-started"
    fake = tmp_path / "python.sh"
    fake.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    env = {"DESTRUCTIVE_GATE_ENABLED": value, "GATE_INFRA_PYTHON": str(fake)}
    out = gate(setting, stdin, "risk-900", "risk-900", env)
    check_theses(out, model(setting, "tool", q_of("risk-900", "risk-900"), master="off"))
    assert not marker.exists()
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("value", ["1", "true", " ON "])
def test_master_on_is_the_default(gate, jev, value):
    out = gate(JEV_ONLY, TOOLS["bash"], jev_case="risk-900", env={"DESTRUCTIVE_GATE_ENABLED": value})
    check_theses(out, model(JEV_ONLY, "tool", q_of("risk-0", "risk-900")))
    assert out.decision == "ask" and jev.hits == 1


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey"), ("ok", "off")], ids="-".join)
def test_non_gated_tool_needs_nothing(gate, jev, clef, setting):
    out = gate(setting, json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/x"}}), "risk-900", "risk-900")
    assert out.stdout == ""
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey"), ("ok", "off")], ids="-".join)
@pytest.mark.parametrize("stdin", ["not json", "", "[1]", '{"tool_name": 1}'])
def test_bad_stdin_halts_with_a_backend_enabled(gate, jev, clef, setting, stdin):
    out = gate(setting, stdin)
    check_theses(out, model(setting, "badInput"))
    assert out.reason == "plugin-fault: bad hook input"
    assert jev.hits == clef.hits == 0


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_no_python_halts(gate, setting):
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": "/nonexistent"})
    check_theses(out, model(setting, "pythonMissing"))
    assert out.reason == "plugin-fault: no Python >= 3.14 found (set GATE_INFRA_PYTHON)"


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_python_below_3_14_halts(gate, old_python, setting):
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": old_python})
    check_theses(out, model(setting, "pythonMissing"))


def crash_engine(tmp_path) -> dict[str, str]:
    """An engine that prints a partial `allow` and exits 1."""
    fake = tmp_path / "partial.sh"
    fake.write_text("#!/bin/sh\nprintf '{\"hookSpecificOutput\":{\"permissionDecision\":\"all'\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    return {"GATE_INFRA_PYTHON": str(fake)}


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_engine_exit_1_with_partial_stdout_halts_and_drops_the_partial(gate, tmp_path, setting):
    out = gate(setting, TOOLS["bash"], env=crash_engine(tmp_path))
    check_theses(out, model(setting, "crash"))
    assert out.reason == "plugin-fault: internal error (engine exit 1)"
    assert "allow" not in out.stdout


@pytest.mark.parametrize("setting", [JEV_ONLY, ("off", "noKey")], ids="-".join)
def test_engine_exception_halts(gate, tmp_path, setting):
    """An exception inside the hook (here: while reading the call) is an internal-error halt."""
    fake = tmp_path / "boom.sh"
    code = (
        f"import sys; sys.path.insert(0, {str(LIB)!r}); from destructive_guard.gate_hook import GateHook, main\n"
        "def boom(data):\n    raise RuntimeError('boom')\n"
        "GateHook.call_of = staticmethod(boom); sys.exit(main())"
    )
    fake.write_text(f"#!/bin/sh\nexec {sys.executable} -I -c \"$CODE\"\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    out = gate(setting, TOOLS["bash"], env={"GATE_INFRA_PYTHON": str(fake), "CODE": code})
    check_theses(out, model(setting, "crash"))
    assert out.reason == "plugin-fault: internal error (RuntimeError)"


# The named examples of SimpleGate.lean (`examples`, proved by `examples_hold`), each run through the
# real hook under the same name. The concrete setup per example (stdin, env, mocks) is chosen here.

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
    "master_bad_halts": (
        'clef-unavailable: DESTRUCTIVE_GATE_ENABLED must be 0 or 1, got "maybe"; '
        'jev-unavailable: DESTRUCTIVE_GATE_ENABLED must be 0 or 1, got "maybe"'
    ),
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
    "master_off_silent": (0, 0),
    "master_bad_halts": (0, 0),
    "master_bad_both_off_silent": (0, 0),
}


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_example(name, gate, jev, clef, tmp_path):
    x = EXAMPLES[name]
    setting = tuple(BAD[b] if x[b] == "bad" else x[b] for b in BACKENDS)
    clef_case, jev_case = (CASE_OF[result(x["q"][b])] if x["q"] else "risk-0" for b in BACKENDS)
    env = dict(MASTER_ENV[x["master"]])
    if x["master"] == "on" and not x["enabled"]:
        env |= {"GATE_CLEF_ENABLED": "", "GATE_JEV_ENABLED": ""}  # the defaults
    if x["escalate"] != 500:
        env["GATE_JEV_ESCALATE_THRESHOLD"] = f"{x['escalate'] / 1000:g}"
    if x["call"] == "pythonMissing":
        env["GATE_INFRA_PYTHON"] = "/nonexistent"
    elif x["call"] == "crash":
        env |= crash_engine(tmp_path)
    stdin = {"tool": HookRunner.bash_input(x["payload"] or "", "/tmp"), "badInput": "not json"}.get(x["call"], TOOLS["bash"])
    out = gate(setting, stdin, clef_case, jev_case, env)
    check_theses(out, x)
    assert out.reason == EXAMPLE_REASON.get(name, out.reason)
    if name in EXAMPLE_HITS:
        assert (clef.hits, jev.hits) == EXAMPLE_HITS[name]
    bodies_are_clean(jev, clef)


@pytest.mark.parametrize("x", ORACLE["effective_examples"], ids=lambda x: x["name"])
def test_example_effective(x):
    assert effective(x["decision"], x["claude"]) == x["out"]


def test_example_names_are_unique():
    names = [x["name"] for x in ORACLE["examples"] + ORACLE["effective_examples"]]
    assert len(names) == len(set(names))


def test_example_tables_name_existing_examples():
    stale = sorted((set(EXAMPLE_REASON) | set(EXAMPLE_HITS)) - set(EXAMPLES))
    assert not stale, f"no Lean example of that name: {stale}"


def test_every_example_result_has_a_case():
    for x in ORACLE["examples"]:
        if x["q"]:
            for b in BACKENDS:
                assert result(x["q"][b]) in CASE_OF, (x["name"], b)


def test_grid_covers_every_input_the_tests_use():
    """Every master and setting state, every plugin fault, and every pair of results the cases produce."""
    states = sorted(set(STATE.values()))
    results = sorted(set(CASE_OF))
    for m, c, j in product(MASTER_ENV, states, states):
        for call in FAULTS:
            assert row_key(m, c, j, call, None) in GRID
        for rc, rj in product(results, results):
            assert row_key(m, c, j, "tool", {"clef": rc, "jev": rj}) in GRID
    assert len(GRID) == len(ORACLE["grid"]), "duplicate grid rows"


def test_grid_rows_obey_the_theses():
    """A check on the export: the rows keep S1-S4 (proved in Lean) in the shape the tests read."""
    for r in ORACLE["grid"]:
        on = bool(r["enabled"])
        chain = result(r["chain"])
        assert r["decision"] != "allow"  # S1
        if not on:
            assert (r["decision"], r["warning"]) == ("none", None)  # S2
        risky = r["call"] == "tool" and chain is not None and chain[0] == "answer" and chain[1] > r["escalate"]
        assert (r["decision"] == "ask") == (on and risky)  # S3
        assert (r["decision"] == "deny") == (on and (r["call"] in FAULTS or (chain is not None and chain[0] == "down")))  # S4
        assert (r["warning"] is not None) == (r["decision"] == "deny")
