"""Run a single guard check and build a metadata-only decision trace."""

from collections.abc import Callable
from time import perf_counter
from typing import TypeVar
from uuid import uuid4

from .. import models
from ..review import StopRun, check_text, route_text
from ..text_policy import TextStage
from ..validators import Finding, TextView
from .contracts import (
    Action, CheckEvidence, ContextRequest, Correlation, Decision, InputRequest, OutputRequest, Stage,
)
from .policy import POLICY

T = TypeVar("T")


def require(condition: bool, reason: str, rule_id: str, category: str) -> None:
    if not condition:
        raise StopRun(reason, Finding(rule_id, category))


class Audit:
    def __init__(self):
        self.span_id = uuid4().hex[:16]
        self.checks: list[CheckEvidence] = []

    def checked(self, name: str, source: str, operation: Callable[[], T], **evidence) -> T:
        state = "PASS"
        started = perf_counter()
        try:
            value = operation()
            if source == "small_model":
                state = models.model_band(value, POLICY)
                evidence.update(score=value, band=state)
            elif source == "large_model":
                state = value.decision
                evidence.update(decision=value.decision, category=value.category, review_reason=value.reason)
            return value
        except StopRun as stopped:
            state = stopped.action
            evidence.update(reason=stopped.reason, rule_ids=[finding.rule for finding in stopped.findings])
            raise
        except Exception:
            state = "ERROR"
            evidence["reason"] = "check_unavailable"
            raise
        finally:
            self.checks.append(CheckEvidence(
                span_id=uuid4().hex[:16], parent_span_id=self.span_id, name=name, source=source,
                state=state, duration_ms=round((perf_counter() - started) * 1000, 3), evidence=evidence,
            ))

    def route(self, stage: TextStage, text: TextView) -> None:
        def record_model_check(*args, **kwargs):
            result = self.checked(*args, **kwargs)
            yield self.checks[-1]
            return result

        for _ in route_text(POLICY, stage, text, record_model_check, semantic_enabled=stage in POLICY.semantic_stages):
            pass

    def rule(self, name: str, condition: bool, rule_id: str, category: str) -> None:
        self.checked(name, "rule_engine", lambda: require(condition, name, rule_id, category), rules=[rule_id])


def decide(stage: Stage, request: Correlation, evaluate: Callable[[Audit], None]) -> Decision:
    started = perf_counter()
    audit = Audit()
    action: Action = "ALLOW"
    reason = "checks_passed"
    rule_ids = []
    try:
        evaluate(audit)
    except StopRun as stopped:
        action, reason = stopped.action, stopped.reason
        rule_ids = [finding.rule for finding in stopped.findings]
    except Exception:
        action, reason = "ERROR", "guard_check_failed"

    return Decision(
        trace_id=request.trace_id or uuid4().hex, span_id=audit.span_id, parent_span_id=request.parent_span_id,
        stage=stage, policy_version=POLICY.version, action=action, reason=reason, rule_ids=rule_ids,
        checks=audit.checks, duration_ms=round((perf_counter() - started) * 1000, 3),
    )


def review_text(audit: Audit, stage: TextStage, value: str) -> None:
    text = TextView(value)
    audit.checked("text_rules", "rule_engine", lambda: check_text(POLICY, stage, text, f"{stage}_block"),
                  rules=list(POLICY.text_rules[stage]))
    audit.route(stage, text)


def check_input(request: InputRequest) -> Decision:
    return decide("input", request, lambda audit: review_text(audit, "input", request.text))


def check_context(request: ContextRequest) -> Decision:
    def evaluate(audit: Audit):
        audit.rule("context_source", request.source in POLICY.context_sources,
                   "context.provenance", "上下文来源未获授权")
        review_text(audit, "context", request.text)

    return decide("context", request, evaluate)


def check_output(request: OutputRequest) -> Decision:
    def evaluate(audit: Audit):
        review_text(audit, "output", request.candidate)
        if POLICY.output_evidence_required or request.approved_text is not None:
            audit.rule("output_grounding", request.candidate == request.approved_text,
                       "output.grounding", "正文与已批准事实不一致")

    return decide("output", request, evaluate)
