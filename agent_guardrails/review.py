"""Shared text checks and staged risk model routing."""

from typing import Literal

from . import models
from .text_policy import TextPolicy, TextStage
from .validators import VALIDATORS, Finding, TextView, inspect_text

MODEL_CATEGORIES = {"injection": "模型识别指令覆盖风险", "sensitive_data": "模型识别数据披露风险"}


class StopRun(Exception):
    def __init__(self, reason: str, *findings: Finding, action: Literal["BLOCK", "REVIEW"] = "BLOCK"):
        super().__init__(reason)
        self.reason = reason
        self.findings = findings
        self.action = action


def check_text(policy: TextPolicy, stage: TextStage, text: TextView, failure_reason: str) -> None:
    findings = inspect_text(text, tuple(VALIDATORS[rule] for rule in policy.text_rules[stage]))
    if findings:
        raise StopRun(failure_reason, *findings)


def route_text(policy: TextPolicy, text_stage: TextStage, text: TextView, checked, *, semantic_enabled: bool = True):
    if not text.raw:
        yield from checked("model_route", "router", lambda: None, decision="SKIP", trigger="empty_content")
        return
    routes = policy.model_routes[text_stage]
    features = tuple(sorted(models.ngrams(text.normalized))) if routes else ()
    complex_input = bool(routes) and text_stage == "input" and len(text.raw) > policy.complex_input_length
    needs_review = complex_input
    for risk in routes:
        model = models.SMALL_MODELS[risk]
        score = yield from checked(risk, "small_model", lambda: model.score(features), model=model.name,
                                   review_threshold=policy.model_review_score, block_threshold=policy.model_block_score)
        band = models.model_band(score, policy)
        if band == "BLOCK":
            raise StopRun("model_block", Finding(f"model.{risk}", MODEL_CATEGORIES[risk]))
        needs_review |= band == "ESCALATE"
    if not needs_review:
        yield from checked("model_route", "router", lambda: None, decision="SKIP", trigger="no_escalation")
        return
    if not semantic_enabled:
        yield from checked("model_route", "router", lambda: None, decision="REVIEW", trigger="semantic_disabled_by_policy")
        raise StopRun("semantic_review_required", action="REVIEW")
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
