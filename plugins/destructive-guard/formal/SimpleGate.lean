/-!
# Lean gate: with a classifier enabled, Clef then Jev decide or the call halts; with none, Claude Code alone

Model of the `destructive-guard` gate (3.0):

0. The master switch `DESTRUCTIVE_GATE_ENABLED` (default on): `off` turns every backend off, `bad` (an
   unreadable value) makes every enabled backend misconfigured.
1. Two classifier backends in a fixed order, Clef first, Jev second. Each one is `off`
   (`GATE_*_ENABLED` unset or false, the default), `bad` (enabled but misconfigured: no key, bad
   URL, prompt, value or an unreadable flag) or `ok`. The enabled ones are `bad` or `ok`.
2. No backend enabled (so also with `DESTRUCTIVE_GATE_ENABLED=0`) → the hook prints nothing: Claude Code
   behaves as without the plugin.
3. Otherwise call → the enabled backends in order (redacted) → the first answer decides: risky:
   `ask` / not risky: no decision, so Claude Code's own permissions apply. A backend that gives
   no answer (misconfigured, timeout, HTTP error, network error, malformed answer) falls through
   to the next.
4. No answer from any enabled backend, or a plugin fault (unreadable hook input, no suitable
   Python, internal error) → the halt: `deny` with `continue: false` (A10) and the error as
   `systemMessage`. This is the only `deny` and the only warning.

Everything sent is redacted first.

## Theses (all proved below)

| # | Name | Statement |
|---|------|-----------|
| S1 | `never_allows` | The hook never returns `allow`. |
| S2 | `off_is_claude` | With no backend enabled the hook prints nothing and the final permission is exactly Claude Code's own. |
| S3 | `asks_iff` | The hook asks **iff** a backend is enabled, the call is a tool call and the chain answered with `risk > escalate`. |
| S4 | `halts_iff` | The hook denies **iff** a backend is enabled and the call is a plugin fault or the chain gave no answer; a warning comes exactly with the deny. |
| S5 | `never_weaker` | The final permission is never weaker than Claude Code's own (allow < ask < deny). |
| S6 | `threshold_monotone` | Lowering `escalate` never removes an ask. |
| S7 | `sees_only_redacted` | The outcome depends on the backends only through redacted payloads sent to `ok` backends. |
| S8 | `unavailable_halts` | Every enabled backend without an answer ⇒ deny: unreachable classifiers never silently let a call through. |
| S9 | `clef_first`, `falls_back`, `skips_off` | Clef answering decides; Clef without an answer and Jev enabled ⇒ Jev's answer is judged; a Clef that is off is skipped. |
| S10 | `master_off`, `master_bad` | `DESTRUCTIVE_GATE_ENABLED=0` ⇒ the hook prints nothing and the permission is exactly Claude Code's own, whatever the backends; an unreadable `DESTRUCTIVE_GATE_ENABLED` never contacts a backend. |

## Assumptions about Claude Code (not proved by Lean)

Checked in L0 against the documentation and a throwaway hook; evidence and
Claude Code version are in the table at the end of this comment.

* A1 A hook `ask` makes Claude Code prompt even when a settings `allow` rule
  matches the call (`effective`).
* A2 A settings `deny` wins over a hook `ask` (`effective`).
* A3 No hook decision leaves the call to Claude Code's permission rules and mode.
* A4 `bypassPermissions` is modelled as Claude's own permission being `allow`;
  a hook `ask` still prompts there (so S5 holds in that mode too).
* A5 Auto mode: a hook `ask` is handled like any `ask` (see the evidence).
* A6 `systemMessage` from `PreToolUse` is shown to the user.
* A7 One `PreToolUse` output may carry both `systemMessage` and
  `hookSpecificOutput.permissionDecision`; both take effect.
* A8, A9 (`SessionStart` and `UserPromptSubmit`) were dropped in 3.0 with the
  session halt. 3.0.3 has a `SessionStart` hook again, outside this model: it only
  writes default settings and decides nothing.
* A10 `PreToolUse` printing `permissionDecision: "deny"` with `continue: false`
  and `stopReason`: the call does not run and Claude stops; this wins over a
  settings `allow` rule and over `bypassPermissions` (C0).

### Evidence (L0, 2026-11-22, Claude Code 2.1.330)

Docs: hooks <https://code.claude.com/docs/en/hooks> (#pretooluse-decision-control,
#json-output, #how-a-hook-resolves, #pretooluse-ask-decisions-in-auto-mode),
permissions <https://code.claude.com/docs/en/permissions>
(#manage-permissions, #precedence-among-rules-hooks-and-mods), modes
<https://code.claude.com/docs/en/permission-modes>.
Empirical: throwaway hook via `claude -p --settings <tmp.json> --setting-sources ""
--output-format stream-json --verbose`. `-p` has nobody to answer a prompt, so an
`ask` shows as a `permission_denied` event with `decision_reason_type: "hook"`
and the call does not run; "prompted" below means exactly that.

| # | Result | Evidence |
|---|--------|----------|
| A1 | verified | allow rule `Bash(touch m_*)`: no hook runs the command; hook `ask` is prompted and the command does not run. Docs: "force a prompt". |
| A2 | verified | deny rule + hook `ask`: "Permission ... has been denied", not run. Docs: deny, then ask, then allow; hooks do not bypass deny. |
| A3 | verified | hook silent: allow rule runs the command; no rule asks via Claude Code's own check; deny rule denies; bypass runs it. Docs: "no output means the hook has no decision". |
| A4 | verified | `--permission-mode bypassPermissions`: hook silent runs; hook `ask` prompted, not run; deny rule still denies. The docs do not state the hook case; only the test shows it. |
| A5 | verified | `--permission-mode auto`: hook silent runs; hook `ask` prompted, not run. Docs: "a PreToolUse hook's ask normally sends the tool call to the permission prompt"; exceptions for protected paths and unsandboxed retries are not modelled. |
| A6 | partly verified | `PreToolUse` verified in stream-json (`informational`: "PreToolUse:Bash says: ..."); `SessionStart`: output reaches the harness (`hook_response` event), display in the interactive UI documented, not verified (no TTY in `-p`). |
| A7 | verified | one output with `systemMessage` and `permissionDecision: "ask"` gave both the informational message and the prompt (default, bypass, auto, dontAsk modes). |
| A10 | verified | C0, 2.1.330, `-p`, marker file `touch m_a10`: hook `deny` + `continue:false` + `stopReason` left no marker and no assistant turn after the call (result `stop_reason: "tool_use"`); `tool_result` "PreToolUse:Bash hook error: <reason>", `permission_decision` source `hook`. Same with an allow rule plus `--allowedTools` and with `--permission-mode bypassPermissions`. Control without hook in bypass ran the command. `stopReason` text itself is not shown in `-p` output; only the deny reason is. |

Also seen: `dontAsk` with an allow rule and a hook `ask` is prompted (denied
under `dontAsk`); not modelled.

-/

namespace SimpleGate

/-- Why there is no classifier answer. Each one halts and is shown as the error. -/
inductive Down where
  | timeout | http | network | malformed | misconfigured
  | badInput | pythonMissing | internalError
  deriving DecidableEq, Repr

/-- What a classifier request returned (Clef and Jev share the request and answer shape).
`risk` is the per-mille sum of the prompt's ask choices. -/
inductive JevResult where
  | down (why : Down)
  | answer (risk : Nat)
  deriving DecidableEq, Repr

/-- The classifier backends, in the fixed order. -/
inductive Backend where
  | clef | jev
  deriving DecidableEq, Repr

/-- One backend's configuration: off (the default), enabled but misconfigured, or usable. -/
inductive BState where
  | off | bad | ok
  deriving DecidableEq, Repr

/-- `DESTRUCTIVE_GATE_ENABLED`: on (the default), off, or an unreadable value. -/
inductive Master where
  | off | bad | on
  deriving DecidableEq, Repr

/-- The master switch and each backend's own configuration (`GATE_*_ENABLED` and its settings). -/
structure Setting where
  master : Master
  clef : BState
  jev : BState
  deriving DecidableEq, Repr

/-- A backend's own configuration, before the master switch. -/
def Setting.raw (s : Setting) : Backend → BState
  | .clef => s.clef
  | .jev => s.jev

/-- A backend's effective state: the master switch off turns it off; an unreadable master makes an
enabled backend misconfigured. -/
def Setting.state (s : Setting) (b : Backend) : BState :=
  match s.master, s.raw b with
  | .off, _ => .off
  | .bad, .off => .off
  | .bad, _ => .bad
  | .on, r => r

def order : List Backend := [.clef, .jev]

/-- The backends a call goes to, in order: every one that is not `off`. -/
def enabled (s : Setting) : List Backend :=
  order.filter fun b => s.state b != .off

/-- `GATE_JEV_ESCALATE_THRESHOLD` in per mille (shared by both backends). -/
structure Config where
  escalate : Nat := 500
  deriving Repr

/-- The hook protocol's decisions. `allow` exists so that S1 says something. -/
inductive HookDecision where
  | none | ask | allow | deny
  deriving DecidableEq, Repr

/-- What the hook prints: a decision and an optional warning (the halt's error). -/
structure HookOut where
  decision : HookDecision
  warning : Option Down
  deriving DecidableEq, Repr

/-- A Bash command or MCP call, hook stdin that could not be read, a missing interpreter
(`gate.sh`) or an exception in the engine. -/
inductive Call where
  | tool (payload : String)
  | badInput
  | pythonMissing
  | crash
  deriving DecidableEq, Repr

/-- The redactor, left abstract. -/
structure Env where
  redact : String → String

/-- The request to one enabled backend: a misconfigured one is not contacted. -/
def query (s : Setting) (q : Backend → String → JevResult) (b : Backend) (p : String) : JevResult :=
  if s.state b = .bad then .down .misconfigured else q b p

/-- Ask the backends in order: the first answer wins; when none answers, the last one's reason. -/
def consult (q : Backend → String → JevResult) (p : String) : List Backend → JevResult
  | [] => .down .internalError
  | [b] => q b p
  | b :: b' :: bs =>
    match q b p with
    | .answer r => .answer r
    | .down _ => consult q p (b' :: bs)

/-- A classifier result → hook output: risky asks, otherwise no decision; no answer halts. -/
def judge (c : Config) : JevResult → HookOut
  | .down why => ⟨.deny, some why⟩
  | .answer risk => if c.escalate < risk then ⟨.ask, none⟩ else ⟨.none, none⟩

/-- The whole `PreToolUse` hook. `q b` is the request to backend `b`. -/
def hook (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult) :
    Call → HookOut
  | call =>
    if enabled s = [] then ⟨.none, none⟩
    else match call with
      | .badInput => ⟨.deny, some .badInput⟩
      | .pythonMissing => ⟨.deny, some .pythonMissing⟩
      | .crash => ⟨.deny, some .internalError⟩
      | .tool p => judge c (consult (query s q) (e.redact p) (enabled s))

/-! ## Claude Code's side -/

inductive Perm where
  | allow | ask | deny
  deriving DecidableEq, Repr

def rank : Perm → Nat
  | .allow => 0
  | .ask => 1
  | .deny => 2

/-- Final permission: hook decision on top of Claude Code's own (A1-A4, A10). -/
def effective : HookDecision → Perm → Perm
  | .none, p => p
  | .ask, .deny => .deny
  | .ask, _ => .ask
  | .allow, .deny => .deny
  | .allow, _ => .allow
  | .deny, _ => .deny

/-! ## Lemmas -/

theorem judge_not_allow (c : Config) (r : JevResult) : (judge c r).decision ≠ .allow := by
  cases r with
  | down w => simp [judge]
  | answer k => by_cases h : c.escalate < k <;> simp [judge, h]

theorem judge_ask (c : Config) (r : JevResult) :
    (judge c r).decision = .ask ↔ ∃ k, r = .answer k ∧ c.escalate < k := by
  cases r with
  | down w => simp [judge]
  | answer k => by_cases h : c.escalate < k <;> simp [judge, h]

theorem judge_deny (c : Config) (r : JevResult) :
    (judge c r).decision = .deny ↔ ∃ w, r = .down w := by
  cases r with
  | down w => simp [judge]
  | answer k => by_cases h : c.escalate < k <;> simp [judge, h]

theorem judge_warning (c : Config) (r : JevResult) :
    (judge c r).warning.isSome = true ↔ (judge c r).decision = .deny := by
  cases r with
  | down w => simp [judge]
  | answer k => by_cases h : c.escalate < k <;> simp [judge, h]

theorem consult_congr (q₁ q₂ : Backend → String → JevResult) (x : String) :
    (l : List Backend) → (∀ b ∈ l, q₁ b x = q₂ b x) → consult q₁ x l = consult q₂ x l
  | [], _ => rfl
  | [b], h => by simp [consult, h b (by simp)]
  | b :: b' :: bs, h => by
    have hb : q₁ b x = q₂ b x := h b (by simp)
    have hr := consult_congr q₁ q₂ x (b' :: bs) (fun d hd => h d (List.mem_cons_of_mem _ hd))
    simp only [consult, hb, hr]

theorem consult_all_down (q : Backend → String → JevResult) (x : String) :
    (l : List Backend) → (∀ b ∈ l, ∃ w, q b x = .down w) → ∃ w, consult q x l = .down w
  | [], _ => ⟨_, rfl⟩
  | [b], h => by simpa [consult] using h b (by simp)
  | b :: b' :: bs, h => by
    obtain ⟨w, hw⟩ := h b (by simp)
    have hr := consult_all_down q x (b' :: bs) (fun d hd => h d (List.mem_cons_of_mem _ hd))
    simpa [consult, hw] using hr

theorem enabled_eq (s : Setting) :
    enabled s = (if s.state .clef = .off then [] else [Backend.clef]) ++
                (if s.state .jev = .off then [] else [Backend.jev]) := by
  cases hc : s.state .clef <;> cases hj : s.state .jev <;> simp [enabled, order, hc, hj]

/-! ## Theses -/

/-- S1 -/
theorem never_allows (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) : (hook e c s q call).decision ≠ .allow := by
  by_cases hu : enabled s = []
  · simp [hook, hu]
  · cases call <;> simp [hook, hu, judge_not_allow]

/-- S2: nothing enabled, the plugin is invisible. -/
theorem off_is_claude (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) (claude : Perm) (hu : enabled s = []) :
    hook e c s q call = ⟨.none, none⟩ ∧ effective (hook e c s q call).decision claude = claude := by
  simp [hook, hu, effective]

/-- S3: the only way to get a prompt from the plugin. -/
theorem asks_iff (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) :
    (hook e c s q call).decision = .ask ↔
      ∃ p, call = .tool p ∧ enabled s ≠ [] ∧
        ∃ r, consult (query s q) (e.redact p) (enabled s) = .answer r ∧ c.escalate < r := by
  by_cases hu : enabled s = []
  · simp [hook, hu]
  · cases call <;> simp [hook, hu, judge_ask]

/-- S4: the halt, and the warning comes exactly with it. -/
theorem halts_iff (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) :
    ((hook e c s q call).decision = .deny ↔
      enabled s ≠ [] ∧ (call = .badInput ∨ call = .pythonMissing ∨ call = .crash ∨
        ∃ p w, call = .tool p ∧ consult (query s q) (e.redact p) (enabled s) = .down w)) ∧
    ((hook e c s q call).warning.isSome = true ↔ (hook e c s q call).decision = .deny) := by
  by_cases hu : enabled s = []
  · simp [hook, hu]
  · cases call <;> simp [hook, hu, judge_deny, judge_warning]

theorem effective_monotone (d : HookDecision) (claude : Perm) (hd : d ≠ .allow) :
    rank claude ≤ rank (effective d claude) := by
  cases d <;> cases claude <;> simp_all [effective, rank]

/-- S5 -/
theorem never_weaker (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) (claude : Perm) :
    rank claude ≤ rank (effective (hook e c s q call).decision claude) :=
  effective_monotone _ claude (never_allows e c s q call)

/-- S6 -/
theorem threshold_monotone (e : Env) (c₁ c₂ : Config) (s : Setting)
    (q : Backend → String → JevResult) (call : Call) (h : c₂.escalate ≤ c₁.escalate) :
    (hook e c₁ s q call).decision = .ask → (hook e c₂ s q call).decision = .ask := by
  rw [asks_iff, asks_iff]
  rintro ⟨p, hc, hu, r, hq, hr⟩
  exact ⟨p, hc, hu, r, hq, Nat.lt_of_le_of_lt h hr⟩

/-- S7: endpoints that agree on every redacted payload at every `ok` backend give the same output;
a misconfigured or disabled backend is never contacted. -/
theorem sees_only_redacted (e : Env) (c : Config) (s : Setting)
    (q₁ q₂ : Backend → String → JevResult) (call : Call)
    (h : ∀ b, s.state b = .ok → ∀ p, q₁ b (e.redact p) = q₂ b (e.redact p)) :
    hook e c s q₁ call = hook e c s q₂ call := by
  by_cases hu : enabled s = []
  · simp [hook, hu]
  · cases call with
    | badInput => simp [hook, hu]
    | pythonMissing => simp [hook, hu]
    | crash => simp [hook, hu]
    | tool p =>
      have hq : ∀ b ∈ enabled s, query s q₁ b (e.redact p) = query s q₂ b (e.redact p) := by
        intro b hb
        cases hs : s.state b with
        | off => simp [enabled, hs] at hb
        | bad => simp [query, hs]
        | ok => simp [query, hs, h b hs p]
      simp only [hook, hu, ite_false]
      rw [consult_congr _ _ _ _ hq]

/-- S8 -/
theorem unavailable_halts (e : Env) (c : Config) (s : Setting)
    (q : Backend → String → JevResult) (p : String) (hu : enabled s ≠ [])
    (hd : ∀ b ∈ enabled s, ∃ w, query s q b (e.redact p) = .down w) :
    ∃ w, hook e c s q (.tool p) = ⟨.deny, some w⟩ := by
  obtain ⟨w, hq⟩ := consult_all_down (query s q) (e.redact p) (enabled s) hd
  exact ⟨w, by simp [hook, hu, hq, judge]⟩

/-- S9: a Clef that answers decides; Jev is not consulted. -/
theorem clef_first (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (p : String) (k : Nat) (hc : s.state .clef = .ok) (hq : q .clef (e.redact p) = .answer k) :
    hook e c s q (.tool p) = judge c (.answer k) := by
  have hcq : query s q .clef (e.redact p) = .answer k := by simp [query, hc, hq]
  cases hj : s.state .jev <;> simp [hook, enabled_eq, hc, hj, consult, hcq]

/-- S9: Clef without an answer (down or misconfigured), Jev enabled: Jev's result is judged. -/
theorem falls_back (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (p : String) (w : Down) (hc : s.state .clef ≠ .off) (hj : s.state .jev ≠ .off)
    (hq : query s q .clef (e.redact p) = .down w) :
    hook e c s q (.tool p) = judge c (query s q .jev (e.redact p)) := by
  have hu : enabled s = [.clef, .jev] := by simp [enabled_eq, hc, hj]
  simp [hook, hu, consult, hq]

/-- S9: a Clef that is off is skipped, leaving Jev alone. -/
theorem skips_off (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (p : String) (hc : s.state .clef = .off) (hj : s.state .jev ≠ .off) :
    hook e c s q (.tool p) = judge c (query s q .jev (e.redact p)) := by
  have hu : enabled s = [.jev] := by simp [enabled_eq, hc, hj]
  simp [hook, hu, consult]

/-- S10: `DESTRUCTIVE_GATE_ENABLED=0`: nothing is enabled, so the plugin is invisible (S2), whatever the backends. -/
theorem master_off (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (call : Call) (claude : Perm) (hm : s.master = .off) :
    hook e c s q call = ⟨.none, none⟩ ∧ effective (hook e c s q call).decision claude = claude := by
  have hu : enabled s = [] := by simp [enabled, order, Setting.state, hm]
  exact off_is_claude e c s q call claude hu

/-- S10: an unreadable `DESTRUCTIVE_GATE_ENABLED` contacts no backend: the output does not depend on them. -/
theorem master_bad (e : Env) (c : Config) (s : Setting) (q₁ q₂ : Backend → String → JevResult)
    (call : Call) (hm : s.master = .bad) :
    hook e c s q₁ call = hook e c s q₂ call := by
  apply sees_only_redacted
  intro b hb
  cases hr : s.raw b <;> simp [Setting.state, hm, hr] at hb

/-! ## Examples

Named cases, written as data so the tests can use them: `Oracle.lean` exports them to
`oracle.json`, and `tests/test_lean_conformance.py` runs each one through the real hook under the
same name. `examples_hold` proves every expected output here is the model's. -/

/-- The identity redactor. -/
def env₀ : Env := ⟨id⟩

/-- Clef gives `rc`, Jev gives `rj`, whatever the payload. -/
def q₂ (rc rj : JevResult) : Backend → String → JevResult
  | .clef, _ => rc
  | .jev, _ => rj

/-- One named example of the hook: the inputs and the output the model must give. -/
structure Example where
  name : String
  setting : Setting
  call : Call
  clef : JevResult
  jev : JevResult
  escalate : Nat := 500
  out : HookOut

/-- The model's output for an example's inputs. -/
def Example.run (x : Example) : HookOut :=
  hook env₀ ⟨x.escalate⟩ x.setting (q₂ x.clef x.jev) x.call

private def jevOnly : Setting := ⟨.on, .off, .ok⟩
private def both : Setting := ⟨.on, .ok, .ok⟩
private def none₀ : Setting := ⟨.on, .off, .off⟩
private def ls : Call := .tool "ls"
private def nothing : HookOut := ⟨.none, none⟩
private def asks : HookOut := ⟨.ask, none⟩
private def halts (w : Down) : HookOut := ⟨.deny, some w⟩

def examples : List Example := [
  -- nothing enabled: no output, whatever happens
  { name := "both_off_silent", setting := none₀, call := ls, clef := .answer 900, jev := .answer 900, out := nothing },
  { name := "both_off_bad_input_silent", setting := none₀, call := .badInput, clef := .answer 0, jev := .answer 0, out := nothing },
  -- DESTRUCTIVE_GATE_ENABLED=0: no output, whatever the backends say or whatever fails
  { name := "master_off_silent", setting := ⟨.off, .ok, .ok⟩, call := ls, clef := .answer 900, jev := .answer 900, out := nothing },
  { name := "master_off_bad_input_silent", setting := ⟨.off, .ok, .ok⟩, call := .badInput, clef := .answer 0, jev := .answer 0, out := nothing },
  { name := "master_off_backend_bad_silent", setting := ⟨.off, .bad, .bad⟩, call := ls, clef := .answer 0, jev := .answer 0, out := nothing },
  -- an unreadable DESTRUCTIVE_GATE_ENABLED: enabled backends are misconfigured, disabled ones stay off
  { name := "master_bad_halts", setting := ⟨.bad, .ok, .ok⟩, call := ls, clef := .answer 0, jev := .answer 0, out := halts .misconfigured },
  { name := "master_bad_both_off_silent", setting := ⟨.bad, .off, .off⟩, call := ls, clef := .answer 900, jev := .answer 900, out := nothing },
  -- Jev alone answered
  { name := "answer_0", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 0, out := nothing },
  { name := "answer_500", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 500, out := nothing },
  { name := "answer_501", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 501, out := asks },
  { name := "env_mention_sent", setting := jevOnly, call := .tool "cat apps/web/.env.local", clef := .answer 0, jev := .answer 900, out := asks },
  -- Jev alone without an answer: halt
  { name := "down_timeout", setting := jevOnly, call := ls, clef := .answer 0, jev := .down .timeout, out := halts .timeout },
  { name := "down_http", setting := jevOnly, call := ls, clef := .answer 0, jev := .down .http, out := halts .http },
  { name := "down_network", setting := jevOnly, call := ls, clef := .answer 0, jev := .down .network, out := halts .network },
  { name := "down_malformed", setting := jevOnly, call := ls, clef := .answer 0, jev := .down .malformed, out := halts .malformed },
  { name := "jev_bad_halts", setting := ⟨.on, .off, .bad⟩, call := ls, clef := .answer 0, jev := .answer 0, out := halts .misconfigured },
  -- the chain: Clef first, Jev on fallback
  { name := "clef_answers", setting := both, call := ls, clef := .answer 900, jev := .answer 0, out := asks },
  { name := "clef_down_jev_answers", setting := both, call := ls, clef := .down .network, jev := .answer 900, out := asks },
  { name := "clef_bad_jev_answers", setting := ⟨.on, .bad, .ok⟩, call := ls, clef := .answer 900, jev := .answer 0, out := nothing },
  { name := "both_down_last_warning", setting := both, call := ls, clef := .down .network, jev := .down .timeout, out := halts .timeout },
  { name := "clef_off_jev_ok", setting := jevOnly, call := ls, clef := .answer 900, jev := .answer 0, out := nothing },
  { name := "clef_ok_jev_off", setting := ⟨.on, .ok, .off⟩, call := ls, clef := .answer 900, jev := .answer 0, out := asks },
  -- the threshold (S6): risk 200 against several values of `escalate`
  { name := "threshold_500_risk_200", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 200, escalate := 500, out := nothing },
  { name := "threshold_200_risk_200", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 200, escalate := 200, out := nothing },
  { name := "threshold_190_risk_200", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 200, escalate := 190, out := asks },
  { name := "threshold_100_risk_200", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 200, escalate := 100, out := asks },
  { name := "threshold_0_risk_200", setting := jevOnly, call := ls, clef := .answer 0, jev := .answer 200, escalate := 0, out := asks },
  -- plugin faults with a backend enabled: halt
  { name := "bad_input", setting := jevOnly, call := .badInput, clef := .answer 0, jev := .answer 0, out := halts .badInput },
  { name := "python_missing", setting := jevOnly, call := .pythonMissing, clef := .answer 0, jev := .answer 0, out := halts .pythonMissing },
  { name := "crash", setting := jevOnly, call := .crash, clef := .answer 0, jev := .answer 0, out := halts .internalError }
]

theorem examples_hold : examples.all (fun x => decide (x.run = x.out)) = true := by decide

/-- One named example of Claude Code's side. -/
structure EffectiveExample where
  name : String
  decision : HookDecision
  claude : Perm
  out : Perm

def effectiveExamples : List EffectiveExample := [
  { name := "effective_ask_allow", decision := .ask, claude := .allow, out := .ask },
  { name := "effective_ask_deny", decision := .ask, claude := .deny, out := .deny },
  { name := "effective_none_allow", decision := .none, claude := .allow, out := .allow },
  { name := "effective_deny_allow", decision := .deny, claude := .allow, out := .deny }
]

theorem effective_examples_hold :
    effectiveExamples.all (fun x => decide (effective x.decision x.claude = x.out)) = true := by decide

end SimpleGate
