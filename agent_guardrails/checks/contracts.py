"""Wire contracts for checks called by a trusted application backend."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

TraceID = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
SpanID = Annotated[str, Field(pattern=r"^[a-f0-9]{16}$")]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")]
Content = Annotated[str, Field(min_length=1, max_length=4000)]
Stage = Literal["input", "tool", "receipt", "context", "output"]
Action = Literal["ALLOW", "BLOCK", "REVIEW", "ERROR"]
Scalar = str | int | bool | None


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Correlation(Contract):
    trace_id: TraceID | None = None
    parent_span_id: SpanID | None = None


class InputRequest(Correlation):
    text: str = Field(min_length=1, max_length=3000)


class Scope(Contract):
    tool: Identifier
    resource: Identifier
    approved_write: bool = False
    bound_arguments: dict[Identifier, Scalar] = Field(default_factory=dict, max_length=16)


class Proposal(Contract):
    tool: Identifier
    arguments: dict[str, JsonValue] = Field(max_length=32)


class ToolRequest(Correlation):
    scope: Scope
    proposal: Proposal


class CallBinding(Contract):
    call_id: Identifier
    tool: Identifier
    resource: Identifier


class ExpectedReceipt(CallBinding):
    bound_result: dict[Identifier, Scalar] = Field(default_factory=dict, max_length=16)


class Receipt(CallBinding):
    completed: bool
    result: dict[str, JsonValue] = Field(max_length=32)


class ReceiptRequest(Correlation):
    expected: ExpectedReceipt
    receipt: Receipt


class ContextRequest(Correlation):
    source: Identifier
    text: Content


class OutputRequest(Correlation):
    candidate: Content
    approved_text: Content | None = None


class CheckEvidence(Contract):
    span_id: SpanID
    parent_span_id: SpanID
    name: str
    source: str
    state: str
    duration_ms: float
    evidence: dict[str, JsonValue]


class Decision(Contract):
    trace_id: TraceID
    span_id: SpanID
    parent_span_id: SpanID | None
    stage: Stage
    policy_version: str
    action: Action
    reason: str
    rule_ids: list[str]
    duration_ms: float
    checks: list[CheckEvidence]
