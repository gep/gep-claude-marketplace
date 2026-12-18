"""Calls the real Jev for the live tests (marker `live_jev`). Never used by the default run."""

import os
from collections.abc import Mapping
from typing import Any, ClassVar

from destructive_guard.classifier.classifier_judge import ClassifierJudge
from destructive_guard.classifier.client.classifier_client import ClassifierClient
from destructive_guard.classifier.client.classifier_request import ClassifierRequest
from destructive_guard.classifier.settings.jev_config import JevConfig


class LiveJev:
    """The only place that knows how a decision is made (L1: build_state + ask_jev + ClassifierJudge.judge)."""

    DEFAULT_MAX_REQUESTS = 80
    requests = 0
    # Rows for the end-of-session report: {"section": str, "cells": list[str]}.
    rows: ClassVar[list[dict[str, Any]]] = []

    @classmethod
    def max_requests(cls) -> int:
        try:
            return int(os.environ.get("LIVE_JEV_MAX_REQUESTS", "") or cls.DEFAULT_MAX_REQUESTS)
        except ValueError:
            return cls.DEFAULT_MAX_REQUESTS

    @classmethod
    def count_request(cls) -> None:
        cls.requests += 1
        if cls.requests > cls.max_requests():
            raise AssertionError(f"more than LIVE_JEV_MAX_REQUESTS={cls.max_requests()} live requests in one run")

    @staticmethod
    def config(env: Mapping[str, str]) -> dict:
        return JevConfig.read(env)

    @classmethod
    def raw(cls, call: Mapping[str, Any], env: Mapping[str, str]) -> tuple[dict, dict, dict]:
        """(cfg, state, result): the client's {probabilities, usage, latencyMs} or {error, latencyMs}."""
        cfg = cls.config(env)
        state = ClassifierRequest.build_state(call)
        cls.count_request()
        return cfg, state, ClassifierClient().ask_jev(state, cfg)

    @classmethod
    def decide(cls, call: Mapping[str, Any], env: Mapping[str, str]) -> dict:
        """{decision: "ask" | "none" | None (error), risk, top, probabilities, latencyMs, error}."""
        cfg, _state, result = cls.raw(call, env)
        probabilities = result.get("probabilities")
        if not probabilities:
            return {
                "decision": None,
                "risk": None,
                "top": None,
                "probabilities": None,
                "latencyMs": result["latencyMs"],
                "error": result.get("error"),
            }
        prompt = ClassifierRequest._prompt_of(cfg)
        out = ClassifierJudge.judge(result, cfg)
        return {
            "decision": out.decision,
            "risk": ClassifierJudge.risk(probabilities, prompt),
            "top": max(probabilities, key=lambda c: probabilities[c]),
            "probabilities": probabilities,
            "latencyMs": result["latencyMs"],
            "error": None,
        }

    @classmethod
    def report(cls, section: str, *cells: Any) -> None:
        cls.rows.append({"section": section, "cells": [str(c) for c in cells]})

    @classmethod
    def markdown(cls) -> str:
        out: list[str] = []
        sections: dict[str, list[list[str]]] = {}
        for row in cls.rows:
            sections.setdefault(row["section"], []).append(row["cells"])
        for name, rows in sections.items():
            width = max(len(r) for r in rows)
            header = rows[0] if name.startswith("corpus") else None
            out.append(f"### {name}\n")
            if header is not None:
                rows = rows[1:]
                out.append("| " + " | ".join(header) + " |")
                out.append("|" + " --- |" * len(header))
            else:
                out.append("| " + " | ".join(["value"] * width) + " |")
                out.append("|" + " --- |" * width)
            out.extend("| " + " | ".join(r) + " |" for r in rows)
            out.append("")
        return "\n".join(out)
