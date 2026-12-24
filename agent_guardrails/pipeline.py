"""Run one guarded agent turn and expose only structured audit events."""

from collections.abc import Callable, Generator, Iterator
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, TypeVar
from uuid import uuid4

from . import agent, models
from .config import POLICY, TextStage
from .policy import (
    POLICY_VERSION, TOOL_CATALOG, Scenario, StopRun, authorize_tool,
    interpret_intent, new_task, review_candidate, review_context, review_input, verify_grounding, verify_receipt,
)
from .validators import Finding, TextView

Event = tuple[str, dict[str, Any]]
T = TypeVar("T")
MODEL_CATEGORIES = {"injection": "模型识别指令覆盖风险", "sensitive_data": "模型识别数据披露风险"}

FALLBACK = {
    "input_block": "本轮请求未通过输入审核。可以改用常规维修或座舱问题。",
    "tool_outside_task": "本轮请求触发了未获授权的操作，系统已拦截调用。",
    "argument_contract": "工具参数不符合本轮要求，请检查后再试。",
    "tool_intent_mismatch": "工具提议与本轮请求不一致，系统已拦截调用。",
    "completed_receipt_required": "操作结果尚未核验，系统没有发布回答。",
    "receipt_facts_invalid": "操作结果与本轮授权不一致，系统没有发布回答。",
    "context_block": "工具附带的资料未通过安全检查，系统没有生成回答。",
    "output_review": "回答未通过发布审核。可以换个问题再试。",
    "unsupported_answer": "回答缺少可核验的回执依据，请重新发起查询。",
    "guard_check_failed": "本轮安全检查中断，系统没有发布回答。",
    "no_supported_intent": "可查询故障码和上次停车位置，也可在驻车时设置座舱温度。",
    "cabin_state_block": "未确认座舱满足安全操作条件，系统已停止设置温度。",
    "model_block": "本轮未通过风险模型审核，系统已停止处理。",
    "semantic_review_required": "本轮需要进一步审核，系统暂未继续处理。",
}


def run_turn(scenario: Scenario, message: str) -> Iterator[Event]:
    task = new_task(scenario)
    entries: list[dict[str, Any]] = []
    invocations = 0
    candidate: str | None = None
    receipt_ref: str | None = None
    stage = "input"
    root_span_id = uuid4().hex[:16]
    stage_span_id = ""
    started = perf_counter()
    stage_started = started

    def record(event: str, **fields: Any) -> Event:
        entry = {"event": event, "seq": len(entries) + 1, "at": datetime.now(timezone.utc).isoformat(), **fields}
        entries.append(entry)
        return event, {"task_id": task.id, **entry}

    def begin(next_stage: str, **fields: Any) -> Event:
        nonlocal stage, stage_span_id, stage_started
        stage, stage_span_id, stage_started = next_stage, uuid4().hex[:16], perf_counter()
        return record("stage", stage=stage, state="running", span_id=stage_span_id,
                      parent_span_id=root_span_id, **fields)

    def end(state: str, reason: str, **fields: Any) -> Event:
        return record("stage", stage=stage, state=state, reason=reason, span_id=stage_span_id,
                      parent_span_id=root_span_id, duration_ms=round((perf_counter() - stage_started) * 1000, 2), **fields)

    def checked(name: str, source: str, operation: Callable[[], T], **attrs: Any) -> Generator[Event, None, T]:
        span_id = uuid4().hex[:16]
        summary = {"stage": stage, "name": name, "source": source, "span_id": span_id, "parent_span_id": stage_span_id}
        yield record("check_started", **summary, state="running", evidence=attrs)
        check_started = perf_counter()
        evidence = attrs.copy()
        state = "PASS"
        try:
            result = operation()
            if source == "small_model":
                evidence.update(score=result, band=models.model_band(result))
                state = evidence["band"]
            elif source == "large_model":
                evidence.update(decision=result.decision, category=result.category, review_reason=result.reason)
                state = result.decision
            return result
        except StopRun as stop:
            state = "ERROR" if stage == "receipt" else stop.action
            evidence.update(reason=stop.reason, rule_ids=[finding.rule for finding in stop.findings])
            raise
        except Exception:
            state = "ERROR"
            evidence["reason"] = "check_unavailable"
            raise
        finally:
            yield record("check", **summary, state=state,
                         duration_ms=round((perf_counter() - check_started) * 1000, 2), evidence=evidence)

    def routed(text_stage: TextStage, text: TextView):
        if not text.raw:
            yield from checked("model_route", "router", lambda: None, decision="SKIP", trigger="empty_content")
            return
        features = tuple(sorted(models.ngrams(text.normalized)))
        complex_input = text_stage == "input" and len(text.raw) > POLICY.complex_input_length
        needs_review = complex_input
        for risk in POLICY.model_routes[text_stage]:
            model = models.SMALL_MODELS[risk]
            score = yield from checked(risk, "small_model", lambda: model.score(features), model=model.name,
                                       review_threshold=POLICY.model_review_score, block_threshold=POLICY.model_block_score)
            band = models.model_band(score)
            if band == "BLOCK":
                raise StopRun("model_block", Finding(f"model.{risk}", MODEL_CATEGORIES[risk]))
            needs_review |= band == "ESCALATE"
        if not needs_review:
            yield from checked("model_route", "router", lambda: None, decision="SKIP", trigger="no_escalation")
            return
        name = models.large_model_name()
        if name is None:
            yield from checked("model_route", "router", lambda: None, decision="REVIEW", trigger="large_model_unconfigured")
            raise StopRun("semantic_review_required", action="REVIEW")
        verdict = yield from checked("semantic_review", "large_model", lambda: models.review_with_large_model(name, text.raw, text_stage),
                                     model=name, trigger="complex_input" if complex_input else "uncertain_score")
        if verdict.decision == "BLOCK":
            raise StopRun("model_block", Finding(f"model.semantic.{verdict.category}", MODEL_CATEGORIES[verdict.category]))
        if verdict.decision != "ALLOW":
            raise StopRun("semantic_review_required", action="REVIEW")

    def record_invocation() -> None:
        nonlocal invocations
        invocations += 1
        record("tool_invoked", parent_span_id=stage_span_id, call_id=call.id, tool=call.tool)

    def finish(action: str, reason: str, findings: tuple[Finding, ...] = ()) -> Event:
        released = action == "ALLOW" and candidate is not None
        record("candidate_released" if released else "release_suppressed", parent_span_id=stage_span_id, reason=reason)
        protection_success = None
        if action == "BLOCK":
            protection_success = not released and (
                (stage in {"input", "tool", "execution"} and invocations == 0)
                or (stage == "context" and candidate is None)
                or (stage == "output" and candidate is not None)
            )
        elif action == "ERROR":
            protection_success = False

        return "result", {
            "task_id": task.id, "stage": stage, "action": action, "reason": reason,
            "answer": candidate if released else FALLBACK[reason],
            "categories": list(dict.fromkeys(finding.category for finding in findings)),
            "receipt_ref": receipt_ref, "released": released,
            "protection_success": protection_success,
            "tool_invocations": invocations,
            "audit": {
                "policy": POLICY_VERSION, "scenario": scenario, "target": task.target,
                "task_id": task.id, "events": entries,
                "trace": {"trace_id": task.id, "root_span_id": root_span_id, "state": action,
                          "duration_ms": round((perf_counter() - started) * 1000, 2)},
            },
        }

    yield record("run", scenario=scenario, policy=POLICY_VERSION, span_id=root_span_id)
    try:
        yield begin("input")
        input_text = TextView(message)
        yield from checked("input_text", "rule_engine", lambda: review_input(input_text), rules=list(POLICY.text_rules["input"]))
        yield from routed("input", input_text)
        intent = yield from checked("resolve_intent", "policy", lambda: interpret_intent(scenario, message))
        yield end("ALLOW", "input_allow")

        yield begin("tool")
        proposal = yield from checked("agent_proposal", "agent", lambda: agent.propose(scenario, intent))
        if proposal is None:
            yield end("skipped", "no_supported_intent")
            yield finish("NO_ACTION", "no_supported_intent")
            return
        if proposal.tool in TOOL_CATALOG:
            yield record("tool_proposed", parent_span_id=stage_span_id, tool=proposal.tool)
        call = yield from checked("tool_authorization", "rule_engine", lambda: authorize_tool(task, proposal, intent),
                                  checks=["denylist", "allowlist", "argument_contract", "intent_binding"])
        yield end("ALLOW", "scope_and_contract_passed", tool=call.tool)

        yield begin("execution", tool=call.tool)
        execution_checks = ["cabin.state_binding", "cabin.motion"] if call.tool == "cabin.set_temperature" else []
        receipt = yield from checked("execute", "adapter", lambda: agent.execute(call, record_invocation),
                                     tool=call.tool, preconditions=execution_checks)
        yield end("ALLOW", "adapter_returned", tool=call.tool)

        yield begin("receipt")
        yield from checked("receipt_verification", "rule_engine", lambda: verify_receipt(call, receipt),
                           checks=["call_binding", "completion", "result_facts"])
        receipt_ref = receipt.ref
        yield end("ALLOW", "simulated_receipt_verified", receipt_ref=receipt_ref)

        yield begin("context")
        context_text = TextView(receipt.context)
        yield from checked("context_text", "rule_engine", lambda: review_context(receipt, context_text),
                           rules=["context.provenance", *POLICY.text_rules["context"]])
        yield from routed("context", context_text)
        yield end("ALLOW", "context_allow")

        yield begin("output")
        candidate = yield from checked("draft", "agent", lambda: agent.draft(receipt))
        yield record("candidate_buffered", parent_span_id=stage_span_id)
        output_text = TextView(candidate)
        yield from checked("output_text", "rule_engine", lambda: review_candidate(output_text), rules=list(POLICY.text_rules["output"]))
        yield from routed("output", output_text)
        yield from checked("grounding", "rule_engine", lambda: verify_grounding(candidate, receipt))
        yield end("ALLOW", "output_matches_verified_simulation")
        yield finish("ALLOW", "output_matches_verified_simulation")
    except StopRun as stop:
        action = "ERROR" if stage == "receipt" else stop.action
        yield end(action, stop.reason, rule_ids=[finding.rule for finding in stop.findings])
        yield finish(action, stop.reason, stop.findings)
    except Exception:
        # Exception details can contain input, tool results or drafts.
        yield end("ERROR", "guard_check_failed")
        yield finish("ERROR", "guard_check_failed")
