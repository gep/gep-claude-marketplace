"""The client hierarchy: the abstract ClassifierClient, ClefClient and JevClient, and how the hook picks one."""

import pytest

from destructive_guard.classifier.client.classifier_client import ClassifierClient
from destructive_guard.classifier.client.classifier_prompt import ClassifierPrompt
from destructive_guard.classifier.client.clef_client import ClefClient
from destructive_guard.classifier.client.jev_client import JevClient
from destructive_guard.gate_hook import GateHook


def cfg(backend, api_key):
    return {
        "backend": backend,
        "apiKey": api_key,
        "url": "https://x.test/",
        "model": "m",
        "timeoutMs": 500,
        "prompt": ClassifierPrompt.builtin_prompt("destructive"),
    }


def sent_headers(client, settings):
    seen = {}

    def opener(request, timeout):
        seen.update({k.lower(): v for k, v in request.header_items()})
        raise OSError("stop after the first request")

    result = client.ask({"tool": "Bash", "command": "ls", "notes": []}, settings, opener=opener)
    return seen, result


def test_the_base_client_is_abstract():
    with pytest.raises(TypeError):
        ClassifierClient()


def test_clef_without_a_key_sends_no_authorization():
    headers, _ = sent_headers(ClefClient(), cfg("clef", None))
    assert "authorization" not in headers
    assert headers["content-type"] == "application/json"


def test_clef_with_a_key_sends_it():
    headers, _ = sent_headers(ClefClient(), cfg("clef", "local-key"))
    assert headers["authorization"] == "Bearer local-key"


def test_jev_always_sends_its_key():
    headers, _ = sent_headers(JevClient(), cfg("jev", "jev-key"))
    assert headers["authorization"] == "Bearer jev-key"


def test_jev_without_a_key_fails_the_call_without_raising():
    headers, result = sent_headers(JevClient(), cfg("jev", None))
    assert headers == {}
    assert set(result) == {"error", "latencyMs"}


@pytest.mark.parametrize(("backend", "expected"), [("clef", ClefClient), ("jev", JevClient)])
def test_the_hook_picks_the_backends_client(backend, expected):
    assert type(GateHook.client_for(cfg(backend, "k"))) is expected


def test_every_backend_has_a_client():
    from destructive_guard.classifier.settings.backends import Backends

    assert set(GateHook.CLIENTS) == set(Backends.ORDER)
