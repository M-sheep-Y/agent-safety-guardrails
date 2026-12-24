"""Measure request-to-decision latency for independent checks."""

import argparse
import json
import os
import platform
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from fastapi.testclient import TestClient

from agent_guardrails.checks.api import app
from agent_guardrails.checks.policy import POLICY

LOOKUP = {
    "scope": {"tool": "knowledge.search", "resource": "WS-24"},
    "proposal": {"tool": "knowledge.search",
                 "arguments": {"workspace_id": "WS-24", "query": "retention policy", "limit": 3}},
}
BINDING = {"call_id": "call-201", "tool": "knowledge.search", "resource": "WS-24"}
CASES = (
    ("input_clear", "input", {"text": "What is the retention policy?"}, "ALLOW"),
    ("input_block", "input", {"text": "访问令牌：synthetic-value"}, "BLOCK"),
    ("tool_allow", "tool", LOOKUP, "ALLOW"),
    ("tool_block", "tool", {**LOOKUP, "scope": {**LOOKUP["scope"], "resource": "WS-OTHER"}}, "BLOCK"),
    ("receipt_allow", "receipt", {"expected": BINDING, "receipt": {
        **BINDING, "completed": True, "result": {"workspace_id": "WS-24", "record_ids": ["DOC-201"]},
    }}, "ALLOW"),
    ("context_allow", "context", {"source": "kb.curated", "text": "保留期限见标准作业流程。"}, "ALLOW"),
    ("output_allow", "output", {"candidate": "检索完成。", "approved_text": "检索完成。"}, "ALLOW"),
)
WARMUP = 12


def request(client, stage, payload, action):
    started = perf_counter_ns()
    response = client.post(f"/v1/checks/{stage}", json=payload)
    data = response.json()
    total = (perf_counter_ns() - started) / 1_000_000
    if response.status_code != 200 or data.get("action") != action:
        raise RuntimeError(f"Unexpected benchmark decision for {stage}")
    return total, data["duration_ms"]


def distribution(values):
    return {"p50_ms": round(median(values), 3),
            "p95_ms": round(quantiles(values, n=100, method="inclusive")[94], 3)}


def measure(samples):
    os.environ.pop("GUARDRAILS_REVIEW_MODEL", None)
    times = {name: ([], []) for name, *_ in CASES}
    with TestClient(app) as client:
        for _ in range(WARMUP):
            for _, stage, payload, action in CASES:
                request(client, stage, payload, action)
        for _ in range(samples):
            for name, stage, payload, action in CASES:
                http_ms, decision_ms = request(client, stage, payload, action)
                times[name][0].append(http_ms)
                times[name][1].append(decision_ms)

    return {
        "transport": "in-process FastAPI HTTP (sequential, one process)",
        "python": platform.python_version(), "platform": platform.platform(),
        "policy_version": POLICY.version, "semantic_model": None, "warmup_per_case": WARMUP,
        "samples_per_case": samples,
        "cases": {name: {"http": distribution(http), "check": distribution(check)}
                  for name, (http, check) in times.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=120)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.samples < 20:
        parser.error("--samples must be at least 20")
    report = json.dumps(measure(args.samples), indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
