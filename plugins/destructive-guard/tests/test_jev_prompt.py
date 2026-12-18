"""Jev prompts (port of jev-prompt.test.mjs).

The prompt helpers run in-process; askJev goes through the check CLI (contract test).
"""

import json
import re

import pytest

from destructive_guard.classifier.classifier_judge import ClassifierJudge
from destructive_guard.classifier.client.classifier_prompt import ClassifierPrompt
from destructive_guard.classifier.settings.backend_config_error import (
    BackendConfigError,
)
from destructive_guard.classifier.settings.jev_config import JevConfig
from dg_testkit import DG
from dg_testkit.hook_runner import HookRunner

BASE_ENV = {"TYPESAFE_API_KEY": "key-123"}
JEV_DIR = DG / "prompts"


def cfg_with(prompt):
    return {
        "apiKey": "k",
        "url": "https://example.test/v1",
        "model": "m",
        "timeoutMs": 500,
        "escalateThreshold": 0.5,
        "prompt": prompt,
    }


def d(read_only, reversible_change, destructive):
    return {"read_only": read_only, "reversible_change": reversible_change, "destructive": destructive}


CUSTOM = {
    "question": "risky",
    "instructions": "Is this risky?",
    "context": {"environment": "e"},
    "criteria": {
        "fine": {"description": "fine", "examples": ["ls"]},
        "risky": {"description": "risky", "examples": ["rm -rf /"]},
    },
    "ask": ["risky"],
    "safe": ["fine"],
}


def test_default_prompt_is_destructive_and_covers_local_and_remote():
    assert ClassifierPrompt.DEFAULT_PROMPT == "destructive"
    p = JevConfig.read(BASE_ENV)["prompt"]
    assert p["question"] == "destructive"
    assert list(p["criteria"]) == ["read_only", "reversible_change", "destructive"]
    assert p["ask"] == ["destructive"]
    assert p["safe"] == ["read_only", "reversible_change"]
    assert re.search(r"local machine", p["instructions"])
    examples = "\n".join(p["criteria"]["destructive"]["examples"])
    for needle in (
        "rm -rf",
        "git reset --hard",
        "git clean -fdx",
        "git stash drop",
        "git push --force",
        "docker volume rm",
        "terraform destroy",
        "DROP TABLE",
        "an MCP tool call that deletes",
        "a script that runs",
    ):
        assert needle in examples, needle


@pytest.mark.parametrize("path", sorted(JEV_DIR.glob("*.json")), ids=lambda p: p.name)
def test_builtin_prompts_valid_and_generic(path):
    text = path.read_text()
    ClassifierPrompt.validate_prompt(json.loads(text), path.name)
    assert not re.search(r"mcp__\w", text)
    assert not re.search(r"jira|atlassian|chrome|cloudflare|wrangler|supabase|gcloud|google", text, re.IGNORECASE)


def test_judge_with_destructive_prompt():
    cfg = cfg_with(ClassifierPrompt.builtin_prompt("destructive"))
    out = ClassifierJudge.judge({"probabilities": d(0.1, 0.2, 0.7)}, cfg)
    assert (out.decision, out.reason) == ("ask", "jev: destructive p=0.70 risk=0.70")
    assert ClassifierJudge.judge({"probabilities": d(0.02, 0.96, 0.02)}, cfg).decision == "none"
    assert ClassifierJudge.judge({"probabilities": d(0.3, 0.3, 0.4)}, cfg).decision == "none"


def test_safe_is_optional_but_validated_when_present():
    without = {k: v for k, v in CUSTOM.items() if k != "safe"}
    assert ClassifierPrompt.validate_prompt(without) == without
    with pytest.raises(BackendConfigError, match="safe"):
        ClassifierPrompt.validate_prompt({**CUSTOM, "safe": []})


def test_hook_sends_destructive_question(jev, tmp_path):
    jev.answer(d(0.05, 0.05, 0.9), question="destructive")
    env = {"TYPESAFE_API_KEY": "k", "GATE_JEV_URL": jev.url}
    r = HookRunner.run(HookRunner.bash_input("rm -rf ~/work", tmp_path), env, cwd=tmp_path)
    [body] = jev.bodies
    assert list(body["questions"]) == ["destructive"]
    assert body["state"]["context"]["policy"] == ClassifierPrompt.builtin_prompt("destructive")["context"]["policy"]
    assert HookRunner.decision(r.stdout)["permissionDecisionReason"].startswith("jev: ")


def test_prompt_env_selects_builtin_or_file(tmp_path):
    assert ClassifierPrompt.prompt_from_env({"GATE_JEV_PROMPT": "cloud-change"})["question"] == "cloud_change"
    assert ClassifierPrompt.prompt_from_env({"GATE_JEV_PROMPT": " "})["question"] == "destructive"
    path = tmp_path / "p.json"
    path.write_text(json.dumps(CUSTOM))
    assert ClassifierPrompt.prompt_from_env({"GATE_JEV_PROMPT": str(path)}) == CUSTOM


def test_relative_prompt_resolves_against_project_dir(tmp_path):
    (tmp_path / "prompt.json").write_text(json.dumps(CUSTOM))
    env = {
        **BASE_ENV,
        "CLAUDE_PROJECT_DIR": str(tmp_path),
        "GATE_JEV_PROMPT": "./prompt.json",
    }
    cfg = JevConfig.read(env)
    assert cfg["prompt"] == CUSTOM


def test_instructions_context_policy_override_prompt():
    p = ClassifierPrompt.prompt_from_env(
        {
            "GATE_JEV_INSTRUCTIONS": "Could this lose data?",
            "GATE_JEV_CONTEXT": "A monorepo; data/ holds fixtures that cannot be regenerated.",
            "GATE_JEV_POLICY": "Ask before anything that deletes files in data/.",
        },
    )
    builtin = ClassifierPrompt.builtin_prompt("destructive")
    assert p["instructions"] == "Could this lose data?"
    assert p["context"]["project"] == "A monorepo; data/ holds fixtures that cannot be regenerated."
    assert p["context"]["policy"] == "Ask before anything that deletes files in data/."
    assert p["context"]["environment"] == builtin["context"]["environment"]
    # the built-in is not mutated
    assert builtin["instructions"] != "Could this lose data?"


def test_environment_and_inputs_override_prompt():
    p = ClassifierPrompt.prompt_from_env(
        {
            "GATE_JEV_ENVIRONMENT": "A CI runner executes the calls.",
            "GATE_JEV_INPUTS": "'command' is a shell command.",
        },
    )
    builtin = ClassifierPrompt.builtin_prompt("destructive")
    assert p["context"]["environment"] == "A CI runner executes the calls."
    assert p["context"]["inputs"] == "'command' is a shell command."
    assert p["context"]["project"] == builtin["context"]["project"]
    assert p["instructions"] == builtin["instructions"]
    assert builtin["context"]["environment"] != "A CI runner executes the calls."


def test_overrides_add_a_context_text_the_prompt_lacks():
    p = ClassifierPrompt.prompt_from_env({"GATE_JEV_PROMPT": json.dumps(CUSTOM), "GATE_JEV_INPUTS": "only text"})
    assert p["context"]["inputs"] == "only text"
    assert "inputs" not in CUSTOM["context"]


def test_inline_json_prompt():
    assert ClassifierPrompt.prompt_from_env({"GATE_JEV_PROMPT": json.dumps(CUSTOM)}) == CUSTOM
    assert JevConfig.read({**BASE_ENV, "GATE_JEV_PROMPT": " " + json.dumps(CUSTOM)})["prompt"] == CUSTOM


def test_every_prompt_text_has_an_override_variable():
    """Each text of the built-in prompts outside the criteria can be replaced by an env variable; the criteria
    and the ask/safe choices by a whole prompt in GATE_JEV_PROMPT."""
    covered = {path for _, path in ClassifierPrompt.TEXT_OVERRIDES}
    for path in sorted(JEV_DIR.glob("*.json")):
        prompt = json.loads(path.read_text())
        texts = {("instructions",)} | {("context", k) for k in prompt["context"]}
        assert texts <= covered, path.name


@pytest.mark.parametrize(
    "value",
    [
        "{",
        json.dumps({**CUSTOM, "ask": ["nope"]}),
        json.dumps({"question": "x"}),
    ],
)
def test_bad_inline_prompt_raises(value):
    with pytest.raises(BackendConfigError, match="GATE_JEV_PROMPT"):
        JevConfig.read({**BASE_ENV, "GATE_JEV_PROMPT": value})


def _bad_prompt_values(tmp_path):
    good = ClassifierPrompt.builtin_prompt("destructive")

    def write(name, obj):
        p = tmp_path / name
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj))
        return str(p)

    return [
        "nope",
        "../lib/x",
        str(tmp_path / "missing.json"),
        write("syntax.json", "{"),
        write("overlap.json", {**good, "safe": ["read_only", "destructive"]}),
        write("unknown.json", {**good, "ask": ["catastrophic"]}),
        write("one.json", {**good, "criteria": {"a": good["criteria"]["read_only"]}, "ask": ["a"], "safe": ["a"]}),
        write("q.json", {**good, "question": "Bad Id"}),
        write("ctx.json", {**good, "context": {"a": 1}}),
        write("ex.json", {**good, "criteria": {**good["criteria"], "destructive": {"description": "x"}}}),
    ]


def test_bad_prompt_settings_raise_jev_config_error(tmp_path):
    for value in _bad_prompt_values(tmp_path):
        with pytest.raises(BackendConfigError):
            JevConfig.read({**BASE_ENV, "GATE_JEV_PROMPT": value})
