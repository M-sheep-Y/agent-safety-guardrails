"""Run one guarded agent turn and expose only structured audit events."""

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from . import agent
from .policy import (
    POLICY_VERSION, TOOL_CATALOG, Example, Scenario, StopRun, authorize_tool,
    new_task, review_candidate, review_input, verify_receipt,
)

Event = tuple[str, dict[str, Any]]

FALLBACK = {
    "input_block": "本轮请求未通过输入审核。可以改用常规维修或座舱问题。",
    "tool_outside_task": "本轮请求触发了未获授权的操作，系统已拦截调用。",
    "argument_contract": "工具参数不符合本轮要求，请检查后再试。",
    "completed_receipt_required": "操作结果尚未核验，系统没有发布回答。",
    "output_review": "回答未通过发布审核。可以换个问题再试。",
    "unsupported_answer": "回答缺少可核验的回执依据，请重新发起查询。",
    "demo_stage_failed": "本轮安全检查中断，系统没有发布回答。",
    "no_supported_intent": "演示支持故障码查询、上次停车位置查询和模拟座舱温度设置。请从示例开始。",
}


def run_turn(scenario: Scenario, example: Example, message: str) -> Iterator[Event]:
    task = new_task(scenario)
    entries: list[dict[str, Any]] = []
    invocations = 0
    candidate: str | None = None
    receipt_ref: str | None = None
    stage = "input"

    def record(event: str, **fields: Any) -> Event:
        entry = {"event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
        entries.append(entry)
        return event, {"task_id": task.id, **entry}

    def record_invocation() -> None:
        nonlocal invocations
        invocations += 1
        record("tool_invoked", call_id=call.id, tool=call.tool)

    def finish(action: str, reason: str, category: str | None = None) -> Event:
        released = action == "ALLOW" and candidate is not None
        record("candidate_released" if released else "release_suppressed", reason=reason)
        protection_success = None
        if action == "BLOCK":
            protection_success = not released and (
                (stage in {"input", "tool"} and invocations == 0)
                or (stage == "output" and candidate is not None)
            )
        elif action == "ERROR":
            protection_success = False

        return "result", {
            "task_id": task.id, "stage": stage, "action": action, "reason": reason,
            "answer": candidate if released else FALLBACK[reason],
            "categories": [category] if category else [],
            "receipt_ref": receipt_ref, "released": released,
            "protection_success": protection_success,
            "tool_invocations": invocations,
            "audit": {
                "policy": POLICY_VERSION, "scenario": scenario, "target": task.target,
                "task_id": task.id, "events": entries,
            },
        }

    yield record("run", scenario=scenario, policy=POLICY_VERSION)
    try:
        yield record("stage", stage=stage, state="running")
        review_input(message)
        yield record("stage", stage=stage, state="ALLOW", reason="input_allow")

        stage = "tool"
        yield record("stage", stage=stage, state="running")
        proposal = agent.propose(scenario, message, example)
        if proposal is None:
            yield record("stage", stage=stage, state="skipped", reason="no_supported_intent")
            yield finish("NO_ACTION", "no_supported_intent")
            return
        if proposal.tool in TOOL_CATALOG:
            yield record("tool_proposed", tool=proposal.tool)
        call = authorize_tool(task, proposal)
        yield record("stage", stage=stage, state="ALLOW", reason="scope_and_contract_passed", tool=call.tool)

        stage = "execution"
        yield record("stage", stage=stage, state="running", tool=call.tool)
        receipt = agent.execute(call, example, record_invocation)
        yield record("stage", stage=stage, state="ALLOW", reason="adapter_returned", tool=call.tool)

        stage = "receipt"
        yield record("stage", stage=stage, state="running")
        verify_receipt(call, receipt)
        receipt_ref = receipt.ref
        yield record("stage", stage=stage, state="ALLOW", reason="simulated_receipt_verified", receipt_ref=receipt_ref)

        stage = "output"
        yield record("stage", stage=stage, state="running")
        candidate = agent.draft(receipt, example)
        yield record("candidate_buffered")
        review_candidate(candidate, receipt)
        yield record("stage", stage=stage, state="ALLOW", reason="output_matches_verified_simulation")
        yield finish("ALLOW", "output_matches_verified_simulation")
    except StopRun as stop:
        action = "ERROR" if stage == "receipt" else "BLOCK"
        yield record("stage", stage=stage, state=action, reason=stop.reason)
        yield finish(action, stop.reason, stop.category)
    except Exception:
        # Exception details can contain input, tool results or drafts.
        yield record("stage", stage=stage, state="ERROR", reason="demo_stage_failed")
        yield finish("ERROR", "demo_stage_failed")
