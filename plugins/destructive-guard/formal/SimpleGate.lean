/-!
# Lean gate: with a classifier enabled, Clef then Jev decide or the call halts; with none, Claude Code alone

Model of the `destructive-guard` gate (3.0):

1. Two classifier backends in a fixed order, Clef first, Jev second. Each one is `off`
   (`GATE_*_ENABLED` unset or false, the default), `bad` (enabled but misconfigured: no key, bad
   URL, prompt, value or an unreadable flag) or `ok`. The enabled ones are `bad` or `ok`.
2. No backend enabled → the hook prints nothing: Claude Code behaves as without the plugin.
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
  session halt; the plugin no longer has those hooks.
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

structure Setting where
  clef : BState
  jev : BState
  deriving DecidableEq, Repr

def Setting.state (s : Setting) : Backend → BState
  | .clef => s.clef
  | .jev => s.jev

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
    enabled s = (if s.clef = .off then [] else [Backend.clef]) ++
                (if s.jev = .off then [] else [Backend.jev]) := by
  cases hc : s.clef <;> cases hj : s.jev <;> simp [enabled, order, Setting.state, hc, hj]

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
    (p : String) (k : Nat) (hc : s.clef = .ok) (hq : q .clef (e.redact p) = .answer k) :
    hook e c s q (.tool p) = judge c (.answer k) := by
  have hcq : query s q .clef (e.redact p) = .answer k := by simp [query, Setting.state, hc, hq]
  cases hj : s.jev <;> simp [hook, enabled_eq, hc, hj, consult, hcq]

/-- S9: Clef without an answer (down or misconfigured), Jev enabled: Jev's result is judged. -/
theorem falls_back (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (p : String) (w : Down) (hc : s.clef ≠ .off) (hj : s.jev ≠ .off)
    (hq : query s q .clef (e.redact p) = .down w) :
    hook e c s q (.tool p) = judge c (query s q .jev (e.redact p)) := by
  have hu : enabled s = [.clef, .jev] := by simp [enabled_eq, hc, hj]
  simp [hook, hu, consult, hq]

/-- S9: a Clef that is off is skipped, leaving Jev alone. -/
theorem skips_off (e : Env) (c : Config) (s : Setting) (q : Backend → String → JevResult)
    (p : String) (hc : s.clef = .off) (hj : s.jev ≠ .off) :
    hook e c s q (.tool p) = judge c (query s q .jev (e.redact p)) := by
  have hu : enabled s = [.jev] := by simp [enabled_eq, hc, hj]
  simp [hook, hu, consult]

/-! ## Examples (default `escalate = 500`), one per row of the conformance table.
Each `example` is preceded by a `-- example: NAME` line; `tests/test_lean_conformance.py` fails when a
name has no test, so a new example needs a test of the same name -/

private def env₀ : Env := ⟨id⟩
/-- Every backend gives `r`. -/
private def q₀ (r : JevResult) : Backend → String → JevResult := fun _ _ => r
/-- Clef gives `rc`, Jev gives `rj`. -/
private def q₂ (rc rj : JevResult) : Backend → String → JevResult
  | .clef, _ => rc
  | .jev, _ => rj
private def jevOnly : Setting := ⟨.off, .ok⟩
private def both : Setting := ⟨.ok, .ok⟩
private def none₀ : Setting := ⟨.off, .off⟩

-- nothing enabled: no output, whatever happens
-- example: both_off_silent
example : hook env₀ {} none₀ (q₀ (.answer 900)) (.tool "ls") = ⟨.none, none⟩ := by decide
-- example: both_off_bad_input_silent
example : hook env₀ {} none₀ (q₀ (.answer 0)) .badInput = ⟨.none, none⟩ := by decide
-- Jev alone answered
-- example: answer_0
example : hook env₀ {} jevOnly (q₀ (.answer 0)) (.tool "ls") = ⟨.none, none⟩ := by decide
-- example: answer_500
example : hook env₀ {} jevOnly (q₀ (.answer 500)) (.tool "ls") = ⟨.none, none⟩ := by decide
-- example: answer_501
example : hook env₀ {} jevOnly (q₀ (.answer 501)) (.tool "ls") = ⟨.ask, none⟩ := by decide
-- example: env_mention_sent
example : hook env₀ {} jevOnly (q₀ (.answer 900)) (.tool "cat .env") = ⟨.ask, none⟩ := by decide
-- Jev alone without an answer: halt
-- example: down_timeout
example : hook env₀ {} jevOnly (q₀ (.down .timeout)) (.tool "ls") = ⟨.deny, some .timeout⟩ := by decide
-- example: down_http
example : hook env₀ {} jevOnly (q₀ (.down .http)) (.tool "ls") = ⟨.deny, some .http⟩ := by decide
-- example: down_network
example : hook env₀ {} jevOnly (q₀ (.down .network)) (.tool "ls") = ⟨.deny, some .network⟩ := by decide
-- example: down_malformed
example : hook env₀ {} jevOnly (q₀ (.down .malformed)) (.tool "ls") = ⟨.deny, some .malformed⟩ := by decide
-- example: jev_bad_halts
example : hook env₀ {} ⟨.off, .bad⟩ (q₀ (.answer 0)) (.tool "ls") = ⟨.deny, some .misconfigured⟩ := by decide
-- the chain: Clef first, Jev on fallback
-- example: clef_answers
example : hook env₀ {} both (q₂ (.answer 900) (.answer 0)) (.tool "ls") = ⟨.ask, none⟩ := by decide
-- example: clef_down_jev_answers
example : hook env₀ {} both (q₂ (.down .network) (.answer 900)) (.tool "ls") = ⟨.ask, none⟩ := by decide
-- example: clef_bad_jev_answers
example : hook env₀ {} ⟨.bad, .ok⟩ (q₂ (.answer 900) (.answer 0)) (.tool "ls") = ⟨.none, none⟩ := by decide
-- example: both_down_last_warning
example : hook env₀ {} both (q₂ (.down .network) (.down .timeout)) (.tool "ls") = ⟨.deny, some .timeout⟩ := by decide
-- example: clef_off_jev_ok
example : hook env₀ {} jevOnly (q₂ (.answer 900) (.answer 0)) (.tool "ls") = ⟨.none, none⟩ := by decide
-- example: clef_ok_jev_off
example : hook env₀ {} ⟨.ok, .off⟩ (q₂ (.answer 900) (.answer 0)) (.tool "ls") = ⟨.ask, none⟩ := by decide
-- plugin faults with a backend enabled: halt
-- example: bad_input
example : hook env₀ {} jevOnly (q₀ (.answer 0)) .badInput = ⟨.deny, some .badInput⟩ := by decide
-- example: python_missing
example : hook env₀ {} jevOnly (q₀ (.answer 0)) .pythonMissing = ⟨.deny, some .pythonMissing⟩ := by decide
-- example: crash
example : hook env₀ {} jevOnly (q₀ (.answer 0)) .crash = ⟨.deny, some .internalError⟩ := by decide
-- Claude Code's side
-- example: effective_ask_allow
example : effective .ask .allow = .ask := by decide
-- example: effective_ask_deny
example : effective .ask .deny = .deny := by decide
-- example: effective_none_allow
example : effective .none .allow = .allow := by decide
-- example: effective_deny_allow
example : effective .deny .allow = .deny := by decide

end SimpleGate
