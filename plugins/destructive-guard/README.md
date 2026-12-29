# destructive-guard

A `PreToolUse` approval gate for Claude Code. It does one thing:

1. **A classifier is enabled** (`GATE_CLEF_ENABLED=1` and/or
   `GATE_JEV_ENABLED=1`): every Bash command and MCP tool call is sent
   (redacted) to the classifier, together with the configured
   classifier prompt. A risky answer **asks you first**; any other answer leaves
   the call to Claude Code.
   When no enabled classifier can answer, the gate **prints the error and stops
   Claude**.
2. **No classifier is enabled** (the default): the gate does nothing. Claude
   Code behaves exactly as it does without the plugin.

**`DESTRUCTIVE_GATE_ENABLED=0` switches the whole plugin off**, whatever else
is set: the gate, the `.env` guard and the session start hook all exit at once,
without starting Python, and Claude Code behaves exactly as it does without
the plugin. It is on by default.

At each session start the plugin also adds the default settings it does not
find yet to the settings file it is installed in, so every variable, including
those a plugin update adds, shows up there with its default (see
[Default settings](#default-settings)). That never changes a decision.

There are two classifiers, tried in this order: **Clef** (a Jev-compatible
decision model, typically served locally, for example with Ollama at
`http://localhost:11434/v1/systemone`) and **Jev** (the hosted classifier,
needs `TYPESAFE_API_KEY`). The first one that answers decides.

Separately, and also off by default, `GATE_ENV_GUARD=1` blocks Read/Edit/Write
of `.env` files.

- **Asks or stops, never allows.** The hook prints `ask`, nothing, or (when it
  cannot check a call) `deny` and stops Claude. When it prints nothing, Claude
  Code's own permission rules and mode decide, so the plugin can only add
  prompts and never removes one.
- **No rules, no parser.** It judges the command text as the classifier sees it.
- **Privacy depends on the backend.** A Clef on your own machine keeps every
  call local; a remote `GATE_CLEF_URL` or Jev sends the redacted call away (see
  [What is sent](#what-is-sent)).

## Install

```text
/plugin marketplace add gep/gep-claude-marketplace
/plugin install destructive-guard@gep-claude-marketplace
```

The source and tests are in
[gep/gep-claude-marketplace](https://github.com/gep/gep-claude-marketplace).
Install the plugin from one marketplace only: installed from two, its hooks run
twice.

Install it once at user scope, then enable a classifier in the `env` block of
`~/.claude/settings.json`, for example a local Clef:

```json
{ "env": { "GATE_CLEF_ENABLED": "1" } }
```

or Jev:

```json
{ "env": { "GATE_JEV_ENABLED": "1", "TYPESAFE_API_KEY": "..." } }
```

Enable both to have Jev take over when Clef cannot answer.

Requires **Python >= 3.14** (standard library only, no packages to install)
once a classifier is enabled. The hook uses `GATE_INFRA_PYTHON` if set, else
`python3.14`, else `python3` from `PATH`, and starts it in isolated mode
(`-I`). With no suitable Python every Bash and MCP call stops with
`plugin-fault: no Python >= 3.14 found`. Install 3.14 with Homebrew
(`brew install python@3.14`), `uv python install 3.14`, pyenv or python.org,
and set `GATE_INFRA_PYTHON` if it is not first on `PATH`. With no classifier
enabled no Python is started for a call; the session start hook that writes
the default settings still starts it once per session (silent without Python;
`GATE_WRITE_DEFAULTS=0` turns it off).

## How it works

The plugin registers three hooks in `hooks/hooks.json`:

| Hook | Matches | Job |
| --- | --- | --- |
| `PreToolUse` → `hooks/gate.sh` | `Bash`, `mcp__.*` | Ask the enabled classifiers (Clef, then Jev) whether the call is risky; print `ask`, nothing, or the halt |
| `PreToolUse` → `hooks/env-guard.sh` | `Read`, `Edit`, `Write` | With `GATE_ENV_GUARD=1`: block access to `.env` files |
| `SessionStart` → `hooks/session-start.sh` | every session | Add the missing default settings to the install scope's settings file (see [Default settings](#default-settings)) |

### A Bash or MCP call

```mermaid
flowchart TD
    A["Claude wants to run a Bash command or MCP tool"] --> M{"DESTRUCTIVE_GATE_ENABLED<br/>off?"}
    M -->|yes| N["No decision:<br/>Claude Code as without the plugin"]
    M -->|no| B{"GATE_CLEF_ENABLED or<br/>GATE_JEV_ENABLED on?"}
    B -->|no| N
    B -->|yes| C{"Python >= 3.14, hook input readable,<br/>no internal error?"}
    C -->|no| H["HALT: deny + stop Claude<br/>plugin-fault: ..."]
    C -->|yes| R["Redact secrets"]
    R --> CL{"Clef enabled?"}
    CL -->|yes| CA{"Clef configured and answers<br/>within GATE_CLEF_TIMEOUT_MS?"}
    CA -->|yes| J{"risk > threshold?"}
    CA -->|no| JV{"Jev enabled?"}
    CL -->|no| JV
    JV -->|yes| JA{"Jev configured and answers<br/>within GATE_JEV_TIMEOUT_MS?"}
    JA -->|yes| J
    JA -->|no| U["HALT: deny + stop Claude<br/>clef-unavailable; jev-unavailable"]
    JV -->|no| U
    J -->|yes| K["ASK<br/>clef: or jev: choice p=... risk=..."]
    J -->|no| N
```

The enabled backend returns a probability for each choice of the prompt (by
default `read_only`, `reversible_change`, `destructive`). The **risk** is the
sum of the probabilities of the "ask" choices. Above
`GATE_JEV_ESCALATE_THRESHOLD` (default `0.5`) the hook prints `ask`; otherwise
it prints nothing.

An enabled backend that gives no answer falls through to the next one: it is
misconfigured (Jev without `TYPESAFE_API_KEY`, a bad URL or timeout, an
unreadable `GATE_*_ENABLED` value), or it timed out, returned an HTTP error,
could not be reached or sent a malformed answer. A misconfigured backend is not
contacted. Retries on HTTP 429/529 happen inside each backend's timeout budget.

### The halt

When an enabled gate cannot check a call, it does not let the call through and
does not ask a question it cannot back up. It **denies the call and stops
Claude** (`permissionDecision: deny`, `continue: false`), and shows the error as
`systemMessage`, for example:

```text
destructive-guard: cannot check this call: Clef could not be reached; Jev is misconfigured (TYPESAFE_API_KEY is not set). Claude was stopped. DESTRUCTIVE_GATE_ENABLED=0 turns the whole plugin off.
```

The halt is per call: your next prompt runs normally, and the next Bash or MCP
call is checked again. It also applies with an allow rule and in bypass mode
(A10). Read/Edit/Write are never halted.

### Files: the `.env` guard

`env-guard.sh` runs without Python and only with `GATE_ENV_GUARD=1`. It looks
only at the file name of a Read, Edit or Write: `.env`, `.env.*` and `*.env`
are blocked, `.env.example` is allowed. It is independent of the classifiers.

## What it does

| Call | Result |
| --- | --- |
| Any call or session, `DESTRUCTIVE_GATE_ENABLED=0` | nothing at all: no hook runs further, no Python is started |
| Any call, no classifier enabled | nothing: Claude Code as without the plugin |
| Bash command or MCP tool call, a classifier answers "risky" (risk above `GATE_JEV_ESCALATE_THRESHOLD`) | **ask**, reason `clef: <choice> p=... risk=...` or `jev: ...` (whoever answered) |
| Same, the classifier answers "not risky" or is unsure | no decision: Claude Code's own permissions apply |
| Clef enabled but gives no answer, Jev answers | Jev's answer decides (reason `jev: ...`) |
| No enabled backend gives an answer | **halt**, reason `clef-unavailable: <cause>; jev-unavailable: <cause>` (one per enabled backend) |
| Plugin fault with a classifier enabled: unreadable hook input, no suitable Python, internal error | **halt**, reason `plugin-fault: <cause>` |
| Read, Edit or Write of `.env`, `.env.*`, `*.env` (not `.env.example`), `GATE_ENV_GUARD=1` | **blocked**. Only the file name is matched. |
| Any other tool | not gated |

The hook never emits `allow` and cannot print it; `deny` exists only for the
halt. That is what the formal model proves (see [Formal model](#formal-model)).

### Known blind spots

- **Scripts a command runs.** `bash cleanup.sh` is judged by its text only;
  the classifier does not see what `cleanup.sh` contains. Same for
  `psql -f file.sql`.
- **An outage stops every call.** While no enabled classifier answers, each
  Bash and MCP call halts. Unattended agents stop at the first call, which is
  intended. Disable the backend that is down, or both, to get Claude Code's
  own behaviour back.
- **Worst-case latency is the sum of both budgets.** When Clef times out and
  Jev then also fails, a call waits `GATE_CLEF_TIMEOUT_MS` +
  `GATE_JEV_TIMEOUT_MS`, 4.5 s by default.
- **A cold Clef is slow.** The first call after the model was unloaded can
  take about 14 s, longer than the 3 s default budget: that call falls through
  to Jev, or halts when Jev is not enabled.
- Calls from tools other than Bash and `mcp__*` are not gated.

## Errors and what to do

Every error is shown with the halt and starts with
`destructive-guard: cannot check this call:`; it ends with
`DESTRUCTIVE_GATE_ENABLED=0 turns the whole plugin off.`

| Error | What to do |
| --- | --- |
| `Clef did not answer in time (3000 ms)` (same for Jev with `1500 ms`) | Raise `GATE_CLEF_TIMEOUT_MS` / `GATE_JEV_TIMEOUT_MS`, or keep the model warm. |
| `Clef returned http 503` (same for Jev) | Check the key and URL if it repeats (a 401/403 means a wrong key). |
| `Clef could not be reached` (same for Jev) | Start Clef, or check the network; disable the backend while it is down. |
| `Clef's answer was malformed` (same for Jev) | Check the URL and model setting of that backend. |
| `Jev is misconfigured (TYPESAFE_API_KEY is not set)`, `Clef is misconfigured (GATE_CLEF_URL must use https)`, `... (GATE_CLEF_ENABLED must be 0 or 1, got "maybe")`, `... (GATE_JEV_ESCALATE_THRESHOLD must be a number from 0 to 1)` | Fix the named variable. |
| `bad hook input`, `no Python >= 3.14 found (set GATE_INFRA_PYTHON)`, `internal error (...)` | The install is broken: fix Python or update the plugin. |

When several enabled backends fail, their errors are joined with `; `.

## Configuration

Only env variables; no config file is needed. Set them in the `env` block of
`~/.claude/settings.json` for every project, or of a project's
`.claude/settings.json` to override per project. `GATE_LOG` and a file path in
`GATE_JEV_PROMPT` take an absolute path or one relative to the project:
`CLAUDE_PROJECT_DIR` (Claude Code sets it for hooks), else the git root of the
current directory.

| Variable | Default | Meaning |
| --- | --- | --- |
| `DESTRUCTIVE_GATE_ENABLED` | `1` | `0` switches the whole plugin off: every hook (gate, `.env` guard, session start) exits at once and Claude Code behaves as without the plugin. Overrides every other variable. An unreadable value makes every enabled classifier misconfigured, so their calls halt. |
| `GATE_CLEF_ENABLED` | `0` | `1` sends every Bash and MCP call to Clef. |
| `GATE_JEV_ENABLED` | `0` | `1` sends every Bash and MCP call to Jev (after Clef, when Clef is enabled and gives no answer). |
| `GATE_ENV_GUARD` | `0` | `1` blocks Read/Edit/Write of env files. Independent of the classifiers. |
| `GATE_WRITE_DEFAULTS` | `1` | `0` stops writing the default settings at session start (see [Default settings](#default-settings)). A bad value is a notice only; nothing is written. |
| `GATE_LOG` | unset | File to append one JSON line per checked call: `ts`, `tool`, `command` or `input` (redacted), `backend` (who answered, `null` when none), `fallback` (`[{backend, error, latencyMs}]`, the backends tried before), `probabilities`, `risk`, `usage`, `latencyMs` (all backends together), `decision` (`ask`/`deny`/`none`), `reason`, `warning`. Missing directories are created. Not logged: calls with no classifier enabled and plugin faults that stop before Python runs. |
| `GATE_INFRA_PYTHON` | unset | Python interpreter for the hook (see [Install](#install)). A broken value is a plugin fault, with no fallback. |
| `GATE_CLEF_URL` | `http://localhost:11434/v1/systemone` | Clef endpoint: `https`, or plain `http` only to `localhost`/`127.0.0.1`/`[::1]`. |
| `GATE_CLEF_MODEL` | `clef` | Model name sent with the request. |
| `GATE_CLEF_TIMEOUT_MS` | `3000` | Clef's own time budget including retries on 429/529, 1-30000. |
| `GATE_CLEF_API_KEY` | unset | Optional bearer token for Clef; no `Authorization` header when unset. |
| `TYPESAFE_API_KEY` | unset | Your Jev key, sent only to Jev as a bearer token. Required when Jev is enabled. |
| `GATE_JEV_URL` | `https://api.typesafe.ai/v1/systemone` | Jev endpoint. Must be `https` (plain `http` only to loopback). |
| `GATE_JEV_MODEL` | `jev-latest` | Model name sent with the request. |
| `GATE_JEV_TIMEOUT_MS` | `1500` | Jev's own time budget including retries on 429/529, 1-30000. |
| `GATE_JEV_ESCALATE_THRESHOLD` | `0.5` | Shared by both backends. Ask when the risk (the `ask` choices together) is above this, 0-1. |
| `GATE_JEV_PROMPT` | `destructive` | Shared. Built-in prompt (`destructive`, `cloud-change`), a path to your own prompt JSON, or the prompt itself as inline JSON (a value starting with `{`). |
| `GATE_JEV_INSTRUCTIONS` | the prompt's text | Shared. Replaces the prompt's question text. |
| `GATE_JEV_ENVIRONMENT` | the prompt's text | Shared. Replaces `context.environment` (who runs the calls, and where). |
| `GATE_JEV_CONTEXT` | the prompt's text | Shared. Replaces `context.project` (describe your project: what is precious, what is regenerable). |
| `GATE_JEV_POLICY` | the prompt's text | Shared. Replaces `context.policy` (what needs a person). |
| `GATE_JEV_INPUTS` | the prompt's text | Shared. Replaces `context.inputs` (what the fields of the call mean). |

Booleans accept `0/1`, `true/false`, `yes/no`, `on/off`; empty counts as unset.
An invalid value makes the backend it belongs to misconfigured (an unreadable
`GATE_*_ENABLED` value counts as enabled and misconfigured, a bad shared value
makes every enabled backend misconfigured), so it gives no answer and the call
halts unless another enabled backend answers.

Removed variables (ignored): `GATE_ENABLED` (3.0; since 3.1.0
`DESTRUCTIVE_GATE_ENABLED` is the master switch), and from 0.8 `GATE_JEV`, `GATE_CHECKS`, `GATE_RULES_FILE`,
`GATE_RULES`, `GATE_DISABLE_RULES`, `GATE_STRICT`, `GATE_JEV_ALLOW_THRESHOLD`,
`GATE_JEV_CAN_LIFT`, `GATE_JEV_SCOPE`, `GATE_JEV_LOG`.

### Default settings

At session start the plugin adds every variable that has a default and is not
set yet to the `env` block of the settings file it is installed in:
`.claude/settings.local.json` for a local install, `.claude/settings.json` for
a project install, `~/.claude/settings.json` (or
`$CLAUDE_CONFIG_DIR/settings.json`) for a user install. The install scope is
the most specific of these files whose `enabledPlugins` turns
`destructive-guard@…` on. This runs whether or not a classifier is enabled, so
after a plugin update its new variables appear there with their defaults, and
the session message says once which ones were added.

- A variable that is already set, in any settings file, in the shell or as an
  empty value in that file, is never touched.
- Variables without a default (`GATE_LOG`, `GATE_INFRA_PYTHON`,
  `GATE_CLEF_API_KEY`, `TYPESAFE_API_KEY`) are not written.
- The five prompt texts get the texts of the prompt `GATE_JEV_PROMPT` selects
  at that moment (`destructive` by default).
- **Written values are pinned.** A later plugin version with another default
  does not change them, and in a project or local file they override your user
  settings. This matters most for the prompt texts: they keep the wording of the
  version that wrote them, and they override the texts of any prompt you pick
  later with `GATE_JEV_PROMPT`. To pick another prompt, or to get a newer
  wording, delete the five text variables; the next session writes the new
  prompt's texts.
- `GATE_WRITE_DEFAULTS=0` stops it, and so does `DESTRUCTIVE_GATE_ENABLED=0`
  (the hook then exits before starting Python); a deleted variable is otherwise
  added back at the next session.

## The classifiers: Clef and Jev

Both speak the same protocol (same request, same answer shape). Clef is tried
first and is typically a local model, so calls stay on your machine and cost
nothing; measured with the full `destructive` prompt, a new call takes about
2 s, a repeated one about 100 ms, a cold model load about 14 s. Jev is the
hosted classifier.

### What is sent

One HTTPS (or loopback HTTP) `POST` per enabled backend tried, with
`authorization: Bearer <key>` (`TYPESAFE_API_KEY` for Jev, `GATE_CLEF_API_KEY`
for Clef only when set) and a JSON body:

- `model`, and the prompt: question id, instructions and criteria
  (choices with descriptions and examples).
- `state.context`: the prompt's `environment`, `project`, `policy` and `inputs` texts.
- For Bash: the **command** as text (redacted, at most 8000 characters) and
  notes on what was cut. Nothing is parsed and no script is read.
- For MCP: the **tool name** and its **input** as JSON (redacted, at most
  8000 characters; SQL string literals and dollar-quoted bodies replaced).

Redaction replaces credentials in URLs (`https://user:pass@`), `Bearer`/
`Basic`/`Token` values, values of secret-looking names (containing
`token`, `password`/`pwd`, `secret`, `api_key`, `auth...`, `credential`,
`private_key`) as `NAME=...`, `NAME: ...`, `--password ...` or JSON keys, all
shell env assignments, long hex strings and long base64-like runs. Every call
is sent, including one that mentions a `.env` file (its file contents are
never read). Nothing else (no file, no conversation text) leaves the machine.

### The question

Default prompt `destructive` (`prompts/destructive.json`): *"Could this call
delete, overwrite or irreversibly change data or resources, on the local
machine or in any remote service?"* with choices `read_only` and
`reversible_change` (not risky) and `destructive` (ask). The prompt
`cloud-change` (`prompts/cloud-change.json`) asks before any change to cloud
resources, infrastructure or databases instead. Select one with
`GATE_JEV_PROMPT`; both backends use it.

A prompt file has the shape of `prompts/destructive.json`: `question` (snake_case
id), `instructions`, `context` (`project`, `policy` strings), `criteria`
(choice -> description and examples), and `ask` (the choices whose
probabilities add up to the risk) and optionally `safe` (the other choices,
disjoint from `ask`).

Every text the classifier gets comes from the prompt; the gate adds only the
call itself and its `notes` (what was cut). So every part of it can be set
through env variables: the five texts one by one (`GATE_JEV_INSTRUCTIONS`,
`GATE_JEV_ENVIRONMENT`, `GATE_JEV_CONTEXT`, `GATE_JEV_POLICY`,
`GATE_JEV_INPUTS`, applied on top of the chosen prompt), and the criteria,
examples and `ask`/`safe` choices by a whole prompt in `GATE_JEV_PROMPT`, as a
file or inline JSON. Prompt texts are sent as they are, without redaction:
do not put secrets in them.

## Migration from 2.0

Version 3.0 cuts the gate down to the two rules at the top. **It is a breaking
change:**

| Situation | 2.0 | 3.0 |
| --- | --- | --- |
| Defaults | both backends on; every call asks without a local Clef or key | both off: the plugin does nothing |
| Off switch | `GATE_ENABLED=0` | `DESTRUCTIVE_GATE_ENABLED=0` (since 3.1.0); both classifiers off (the default) also leaves calls alone |
| No enabled backend answers | ask with a warning | **halt**: deny + stop Claude, with the error |
| Plugin fault | ask with a warning | **halt** (with a classifier enabled) |
| Misconfigured enabled backend | skipped silently; halt when nothing usable | gives no answer; halts when no other backend answers |
| Halt scope | the whole session: prompts blocked, every call denied | the one call; the next prompt and call run normally |
| Session start warning, prompt gate | yes | removed |
| `.env` in a Bash or MCP call | not sent, no decision | sent (redacted) and judged like any call |
| `.env` file guard | on by default | `GATE_ENV_GUARD=1` (off by default) |
| `/destructive-guard:check` | dry-run and config | removed |

To keep 2.0's Clef + Jev chain, set `GATE_CLEF_ENABLED=1`, `GATE_JEV_ENABLED=1`
and, for the file guard, `GATE_ENV_GUARD=1`.

## Troubleshooting

- **Why did it ask?** The reason says which classifier (`clef:` or `jev:`)
  judged it risky, with the choice and risk. Set `GATE_LOG=/tmp/gate.jsonl` to
  see backend, risk, latency and errors per call.
- **Claude stopped with `cannot check this call`.** No enabled classifier
  answered; the error names each one's cause. Fix it, or disable that backend.
- **It is slow.** Clef then Jev together can take their budgets' sum (4.5 s by
  default). Disable the one that is down, or lower its timeout.
- **It asks too often or too rarely.** Move `GATE_JEV_ESCALATE_THRESHOLD`
  (lower = more asks) or describe your project with `GATE_JEV_CONTEXT` and
  `GATE_JEV_POLICY`.
- **Turn it off for one project:** `"DESTRUCTIVE_GATE_ENABLED": "0"` in that
  project's `.claude/settings.json` (or `.claude/settings.local.json`) `env`.

## Development

```bash
uv sync                                    # once: dev tools (pytest, ruff); needs uv and Python 3.14
uv run pytest plugins/destructive-guard    # tests (live tests are skipped)
cd plugins/destructive-guard/formal && PATH="$HOME/.elan/bin:$PATH" lake build --wfail   # Lean model (needs elan)
cd plugins/destructive-guard/formal && PATH="$HOME/.elan/bin:$PATH" lake exe oracle > oracle.json   # after a model change
```

The hook tests run against local mock backends, so no test needs a key; run
the suite with `env -u TYPESAFE_API_KEY` so nothing reaches the real service.
`tests/live/` talks to the real Jev (marker `live_jev`; needs
`TYPESAFE_API_KEY`, run with `uv run pytest -m live_jev`; CI runs it in the
`jev-live` job) and to a local Clef (marker `live_clef`; needs a reachable
`GATE_CLEF_URL`, run with `uv run pytest -m live_clef`; CI does not run it).
`tests/test_lean_conformance.py` checks the real hook against the Lean model
through `formal/oracle.json`, which Lean generates; regenerate it after every
model change (CI fails when it is stale).

| Path | What |
| --- | --- |
| `hooks/hooks.json` | `Bash\|mcp__.*` -> `gate.sh`; `Read\|Edit\|Write` -> `env-guard.sh` |
| `hooks/gate.sh` | Exits silently with no classifier enabled; interpreter lookup, runs the hook; halts on a plugin fault (no Python, engine failure) |
| `hooks/env-guard.sh` | Env-file guard (`GATE_ENV_GUARD=1`) |
| `hooks/session-start.sh` | Session start: writes the missing default settings (`GATE_WRITE_DEFAULTS=0` turns it off) |
| `lib/gate_main.py`, `lib/settings_main.py` | Entry stubs of the gate and the session start hook (check the Python version, then the package) |
| `lib/destructive_guard/settings_defaults.py` | `SettingsDefaults`: the defaults and the install scope's settings file |
| `lib/destructive_guard/gate_config.py` | Env flags (`GATE_CLEF_ENABLED`, `GATE_JEV_ENABLED`, `GATE_ENV_GUARD`) and `GATE_LOG` |
| `lib/destructive_guard/gate_hook.py` | `GateHook`: the model's `hook` function (the fallback chain) |
| `lib/destructive_guard/hook_out.py`, `down.py` | `HookOut` (cannot represent allow; deny only for the halt) and `Down` |
| `lib/destructive_guard/classifier/settings/` | Backend configuration (Clef and Jev): `Backends`, `BackendConfig`, `JevConfig` defaults, `BackendConfigError` |
| `lib/destructive_guard/classifier/client/` | Prompt, redaction, request; the abstract `ClassifierClient` (time budget, retries, answer parsing) with `ClefClient` (key optional) and `JevClient` (key always sent) |
| `lib/destructive_guard/classifier/classifier_judge.py` | A backend's answer -> hook output |
| `prompts/*.json` | Built-in prompts |
| `formal/SimpleGate.lean` | The Lean 4 model (dev-only) |
| `formal/Oracle.lean`, `formal/oracle.json` | Exports the model's examples and outputs; the tests read the JSON (dev-only) |

### Formal model

`formal/SimpleGate.lean` is a Lean 4 model of the gate. It proves theses
S1-S10: the hook never allows (S1); with no classifier enabled it prints nothing
and the permission is exactly Claude Code's own (S2); it asks exactly when an
enabled classifier answered risky (S3); it denies exactly when a classifier is
enabled and the call could not be checked, and a warning comes only with that
deny (S4, S8); it can only add prompts or deny (S5); lowering the threshold
never removes an ask (S6); the backends see only redacted payloads, and a
misconfigured backend is never contacted (S7); Clef answers first and Jev takes
over when Clef gives no answer (S9); with `DESTRUCTIVE_GATE_ENABLED=0` it
prints nothing whatever the backends, and an unreadable value contacts no
backend (S10). The code files carry tables mapping each
Lean function to the code that implements it.

The tests never read Lean source and keep no copy of the model. The named
examples are data in the model (`examples`, proved by `examples_hold`), and
`lake exe oracle` (`formal/Oracle.lean`) writes them, with the model's output
for a grid of inputs (every setting, plugin fault and pair of classifier
results), to `formal/oracle.json`. `tests/test_lean_conformance.py` runs each
example through the real hook under its name and looks the expected output of
every other run up in the grid. CI regenerates the file and fails when it
differs from the committed one, so after a model change run `lake exe oracle >
oracle.json` and commit the result. Lean is a development aid: it ships as
source, you never build it, and the plugin runs without it.

#### Claude Code assumptions

The proofs cover the hook's output. What Claude Code does with that output is
assumed, and was checked against Claude Code **2.1.330**, using the docs
([hooks](https://code.claude.com/docs/en/hooks),
[permissions](https://code.claude.com/docs/en/permissions),
[permission modes](https://code.claude.com/docs/en/permission-modes)) and a
throwaway hook run with `claude -p`. The full evidence table is in the header
of `formal/SimpleGate.lean`. Re-check these after a Claude Code upgrade that
touches hooks or permissions.

| # | Assumption | Result | Source |
| --- | --- | --- | --- |
| A1 | A hook `ask` makes Claude Code prompt even when a settings `allow` rule matches the call. | verified | [hooks: PreToolUse decision control](https://code.claude.com/docs/en/hooks#pretooluse-decision-control) |
| A2 | A settings `deny` wins over a hook `ask`; hooks cannot bypass deny. | verified | [permissions: precedence among rules, hooks and mods](https://code.claude.com/docs/en/permissions#precedence-among-rules-hooks-and-mods) |
| A3 | No hook decision leaves the call to Claude Code's permission rules and mode. | verified | [hooks: how a hook resolves](https://code.claude.com/docs/en/hooks#how-a-hook-resolves) |
| A4 | In `bypassPermissions` mode a hook `ask` still prompts. | verified by test only; the docs do not state it | [permission modes](https://code.claude.com/docs/en/permission-modes) |
| A5 | In auto mode a hook `ask` is handled like any `ask` (a prompt). Protected-path and unsandboxed-retry exceptions are not modelled. | verified | [hooks: ask decisions in auto mode](https://code.claude.com/docs/en/hooks#pretooluse-ask-decisions-in-auto-mode) |
| A6 | `systemMessage` from `PreToolUse` is shown to the user. | verified | [hooks: JSON output](https://code.claude.com/docs/en/hooks#json-output) |
| A7 | One `PreToolUse` output may carry both `systemMessage` and `permissionDecision`; both take effect. | verified in default, bypass, auto and dontAsk modes | [hooks: JSON output](https://code.claude.com/docs/en/hooks#json-output) |
| A10 | `PreToolUse` `permissionDecision: "deny"` with `continue: false` and `stopReason`: the call does not run and Claude stops, also with an allow rule and in bypass mode. | verified | [hooks: PreToolUse decision control](https://code.claude.com/docs/en/hooks#pretooluse-decision-control) |

A8 and A9 (`SessionStart`, `UserPromptSubmit`) were dropped in 3.0 together
with those hooks. The session start hook that writes the default settings came
back in 3.1.0 outside the model: it never decides anything, and its
`systemMessage` is only a notice. If A1 or A4 stopped holding, the gate could not ask on
allow-listed commands or in bypass mode; S5 would still hold, because the
plugin never allows. If A10 stopped holding, the halt would deny the call
without stopping Claude.

## Design decisions and history

This section replaces the finished plan files that used to sit in
`docs/plans/` (the lean gate plan and the Clef plan, one file per work
package, included).
Git history keeps the full text.

### Origin and binding decisions

The gate started as an in-repo hook of a private project. It was ported
into this marketplace as a plugin of its own, separate from the ticket
workflow, so it protects every session, whether a person or an agent runs it.
Decisions that still bind:

- **Configured only through env variables.** Files are referenced *by* env
  variables (`GATE_JEV_PROMPT`, `GATE_LOG`), never required. Relative paths
  resolve against `CLAUDE_PROJECT_DIR`, else the git root.
- **Never allows.** The gate asks or has no opinion, and since 3.0 it denies
  only to halt a call it cannot check. This held for every version and is now a
  proved thesis (S1, S5).
- **The `.env` guard lives here,** off by default since 3.0 (D21).
- **Public repo hygiene.** No source-project names, no provider-specific
  prompts, and no named MCP servers. Tests use fictional tools (`cloudctl`,
  `mcp__db__execute_sql`).

Versions 0.x also had these decisions, all superseded by 1.0 (and the Jev-only parts again by 2.0): the default
`destructive` rule pack had to be useful with zero config; the gate failed
closed on any configuration or engine error (`gate-config:`); `GATE_STRICT`
defaulted to `0` to keep a global gate quiet; Jev was an optional layer where a
confident answer won and the rules decided the rest.

### Python port (0.8, November 2026)

The engine was rewritten from JavaScript to Python, and the repo now contains
no JavaScript at all. Behaviour didn't change. How:

- **Runtime:** Python >= 3.14, standard library only, no venv for users.
  3.11 was considered and rejected; the cost is that most machines must
  install 3.14 first. Jev uses `urllib.request`.
- **Interpreter lookup:** `GATE_INFRA_PYTHON`, else `python3.14`, else
  `python3`, always run with `-I` so a planted `json.py` in the project
  can't hijack the gate. The entry stubs parse on Python 3.7, check the
  version and exit `3` when it's too old. The bash wrappers stay because
  "no interpreter -> ask" has to live outside the interpreter.
- **Tests first:** a contract suite and a 537-case corpus were made green
  against the old implementation, then each module was ported under them.
- **Latency** (full hook call, p50/p95): about 79/84 ms on Python against
  118/127 ms on the old runtime, before Jev was involved.

### Class refactor (November 2026)

Every function moved into a class, one class per file, with no change in
behaviour. Each exception has its own file too (`config_error.py`, `backend_config_error.py`; until 1.1.1 they shared `errors.py`). Most of this code was
deleted again in 1.0; what remains (now `classifier/`, `gate_config.py`, `gate_hook.py`, the
class-per-file layout) keeps the shape.

In 3.0.3 the multi-class `jev/backends.py` and `outcome.py` were split and every module was renamed
after its class (`gate_config.py`, `gate_hook.py`, `hook_out.py`, …); `tests/test_one_class_per_file.py`
enforces both. The `jev/` package served Clef as well, so it became `classifier/`: `settings/` (which
backends are enabled and their configuration, `BackendConfigError` included), `client/` (prompt,
redaction, request, HTTP client) and `classifier_judge.py` (answer -> hook output). The classes lost
their Jev prefix (`ClassifierClient`, `ClassifierRequest`, `ClassifierPrompt`, `ClassifierJudge`) except
`JevConfig`, which holds Jev's own defaults. The built-in prompts moved from `jev/` to `prompts/`; they
are still chosen by name, and the `GATE_JEV_*` variables are unchanged.
`ClassifierClient` is abstract: it owns the call (time budget, retries, answer parsing, never raises) and
each backend's subclass supplies the authentication, `ClefClient` sending `Authorization` only when
`GATE_CLEF_API_KEY` is set, `JevClient` always sending `TYPESAFE_API_KEY`. `GateHook.CLIENTS` picks the
subclass by backend name.

### Formal model

A Lean 4 model of the gate was built first (November 2026), before the code was
changed to match it. An earlier plan to model the 0.8 rule gate was dropped
unbuilt. The model's theses are machine-checked (S1-S10 in 1.0, S11-S12 added with Clef in 2.0, cut down to S1-S9 in 3.0, S10 added with the master switch in 3.1.0), CI builds it with
`lake build --wfail`, the code files carry model-to-code tables, and
`tests/test_lean_conformance.py` runs the real hook against the model. Where
code and model disagree, fix the model first, then the code.

### The lean gate (1.0, November 2026)

Goal: the gate behaves exactly like the model. Jev alone decides: risky means
ask, otherwise no decision. When Jev cannot answer, a person decides. About
2 600 of 4 400 lines of the engine, shell parser, script scanner, rule loader
and fail-closed gate were deleted. Decisions, all taken with the author:

| # | Question | Decision |
| --- | --- | --- |
| D1 | Adopt the design, which drops the fail-closed guarantee? | Yes. Without a key the plugin only blocks `.env` files; the README says so plainly. **Superseded by D17 (2.0):** with no usable classifier the session halts. |
| D2 | Is "Jev off" its own state? | No. `GATE_JEV` was removed. Jev is on whenever the gate is enabled; no key is a misconfiguration. `GATE_ENABLED=0` is the only off switch. **Superseded by D13 (2.0):** `GATE_JEV_ENABLED=0` and `GATE_CLEF_ENABLED=0` exist; `GATE_ENABLED=0` remains the off switch for everything. |
| D3 | Warn on every call when misconfigured? | No. A `SessionStart` hook warns once; per call a misconfigured gate is silent. Runtime failures, `.env` skips and bad input warn per call. **In part superseded (2.0):** a misconfigured setting as a whole (nothing usable, a bad flag or shared value) halts; one misconfigured backend is still silent per call. |
| D4 | Keep sending the scripts a command runs to Jev? | No (final). No parser and no script scanning: the command text goes to Jev as it is, redacted. `bash cleanup.sh` is judged by its text only; this is a documented blind spot. There is no parse-error case. |
| D5 | `check` without rules? | Kept. `--config` shows the Jev settings and session warnings; a call check always asks Jev and prints `ask`/`none` with the risk. |
| D6 | gated-dev planner's `## Gated operations` table | The column is `Gate`, filled from `check` only when `.claude/gated-dev.json` has `"dryRunGate": true` (each check is a Jev request that sends the command); otherwise `unknown`. |
| D7 | Claude Code assumptions in the model | Verified against the docs and a throwaway hook; recorded in [Claude Code assumptions](#claude-code-assumptions) with the version. |
| D8 | Ship Lean with the plugin? | Source only (about 10 KB), dev-only, `.lake/` gitignored. |
| D9 | MCP input that mentions `.env` | Skipped like Bash: nothing is sent, a warning is shown. (0.8 dropped the `.env` lines and sent the rest.) |
| D10 | Noise during a Jev outage | Every gated call prompts while Jev is down; that is intended, and the ask reason names the cause on every prompt. The warning names `GATE_ENABLED=0` as the way out. A rate limit for the warning was kept as an option if the trial finds it too noisy. |
| D11 | Jev configured but unavailable | Warning **and** ask (reason `jev-unavailable: <cause>`). The first draft fell back to Claude Code's own permissions there and was changed. `.env` calls are never sent, so they are not "unavailable". |
| D12 | Bad hook input, no Python, internal error | Ask with the error as the reason, always, with or without a key. `gate.sh` asks by itself when it finds no Python. S1 and S5 still hold. |

Work packages, in order: L0 model and Claude Code assumptions, LJ0 tests
against the real Jev (a CI job with the key as a secret, never on fork PRs),
L1 the Jev-only hook, session warning and conformance tests, L2 deletion of
the rule gate, L3 model-to-code cross-references, L4 the `check` skill on Jev,
L5 the gated-dev follow-up (`Gate` column instead of `Rule ID`), L6 this
README and 1.0.0.

Risks accepted: every Bash and MCP call now waits on Jev (default budget
1500 ms); every call's redacted text leaves the machine once a key is set;
an outage or a broken install means prompts, not silence; scripts and
`.env`-mentioning calls are judged only by Claude Code's own permissions.

### Clef and the halt (2.0, November 2026)

Goal: a second classifier, **Clef** (Jev-compatible, typically served locally),
with Jev as the fallback, and no silent gate when neither can run. Measured
with the full `destructive` prompt: about 2.1 s for a new call, about 100 ms
for a repeated one, about 14 s on a cold model load; the answer shape is Jev's,
so the unchanged client talks to both. Decisions, taken with the author:

| # | Question | Decision |
| --- | --- | --- |
| D13 | How are the classifiers switched on? | Two flags, `GATE_CLEF_ENABLED` and `GATE_JEV_ENABLED`, both default `1`. |
| D14 | Order | Fixed: Clef first, Jev second. |
| D15 | Fallback | A backend that is not usable is skipped. A usable backend that does not answer (timeout, HTTP, network, malformed) falls through to the next; the first answer decides. All usable backends down: ask with a warning (D11 kept). |
| D16 | What is "usable"? | Enabled **and** its settings valid (Jev needs `TYPESAFE_API_KEY`; Clef needs a valid URL, the key is optional). A misconfigured but enabled backend is skipped per call and named in the session warning. A bad shared value breaks both. |
| D17 | No backend usable while `GATE_ENABLED=1` | **Halt**: session start error, every prompt rejected (new `UserPromptSubmit` hook), every Bash/MCP call denied with `continue: false`. The way out: fix a setting or `GATE_ENABLED=0`. |
| D18 | A bad `GATE_*` flag (`GATE_ENV_GUARD=maybe`, `GATE_CLEF_ENABLED=maybe`) | Halts too, as the gate cannot tell what was meant. |

Details fixed while building: the halt is checked before the `.env` skip, so a
halted gate denies a `.env`-mentioning call as well; no Python is never a halt
(`gate.sh` asks on every call, session start warns, the prompt gate is silent);
a plugin fault in the prompt gate never blocks a prompt; the `.env` warning
says "not sent to a classifier". Behaviour changes that made this 2.0.0:
the defaults ask on every call when no Clef runs and no key is set, the gate can
now `deny` (only halted), and the ask reasons name the backend.

Work packages, in order: C0 the Claude Code assumptions A8-A10 for the halt,
C1 the Lean model (S1, S3, S5 changed; S11, S12 added) before any code, C2 the
per-backend configuration, C3 the hook's fallback chain and the halt, C4 session
start and the prompt gate (`halt.py`), C5 the `check` skill showing and running
the chain, C6 live tests against a local Clef (`live_clef`), C7 this README and
2.0.0.

Risks accepted: the worst-case wait per call is the sum of both budgets (4.5 s by
default); a cold Clef load (about 14 s) falls through once; every call asks when
no classifier runs; the halt applies to agent sessions started by the ticket
workflow too, since the hooks are global (its orchestrator treats a denial as a
checkpoint).


### The simple gate (3.0, December 2026)

Goal: two rules and nothing else. With a classifier enabled, every Bash and
MCP call is checked with the prompt; with none enabled, Claude Code behaves as
without the plugin. Everything 2.0 added beyond that was removed. Decisions,
taken with the author:

| # | Question | Decision |
| --- | --- | --- |
| D19 | Defaults and off switch | `GATE_CLEF_ENABLED` and `GATE_JEV_ENABLED` default to `0`; both off is the off switch. `GATE_ENABLED` is removed. Supersedes D13 and the off-switch part of D2. |
| D20 | An enabled classifier cannot answer (down, misconfigured, plugin fault) | Print the error and halt: `deny` + `continue: false`, per call. Supersedes D11, D12, D16 and D17 (no session halt, no prompt gate, no session start warning). |
| D21 | `.env` | The file guard stays, as a separate opt-in (`GATE_ENV_GUARD=1`). The `.env` skip in the hook is removed: every call is sent, redacted. Supersedes D9 and the `.env` part of the binding decisions. |
| D22 | Dry-run (`/destructive-guard:check`) | Removed, and with it the workflow's `dryRunGate` and `Gate` column. Supersedes D5, D6. |
| D23 | Lean model | Cut down to the new hook (S1-S9); A8 and A9 dropped. |
| D24 | How the tests know the model (3.0.1) | Lean exports it: the examples became proved data, `lake exe oracle` writes them and a grid of outputs to `oracle.json`, and the tests read only that. The hand-written Python copy of the model and the parsing of `.lean` text were removed. |
| D25 | Show the settings and the new ones of an update (3.1.0) | Brings back upstream's 1.1 settings writer on a `SessionStart` hook, for the 3.0 variables: every variable with a default is added to the install scope's settings file when it is missing, whether or not a classifier is enabled. The prompt texts are written with the selected prompt's text and pinned like every other value. `GATE_WRITE_DEFAULTS=0` turns it off. Partly reverses D20's "no session start hook"; the hook only writes settings and decides nothing. |
| D26 | One switch for the whole plugin (3.1.0) | `DESTRUCTIVE_GATE_ENABLED` (default on, named for the plugin so it cannot clash with other tools' `GATE_*`): `0` makes all three hooks exit at once in bash, so Claude Code behaves as without the plugin; it overrides every other variable. An unreadable value makes every enabled backend misconfigured (they halt), like an unreadable backend flag. Modelled as `Setting.master` (S10). Partly reverses D19's "both off is the off switch"; the old `GATE_ENABLED` stays ignored. |

### Known gaps

- Statically nothing is caught any more: the classifier (Clef or Jev) judges
  the text of the command or MCP input. Destructive work hidden in a script (`bash cleanup.sh`),
  `psql -f file.sql` or a SQL file fed to a client is invisible to it.
- The interactive display of the halt was verified with `claude -p` only (no
  TTY).
