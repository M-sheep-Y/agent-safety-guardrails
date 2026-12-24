"""Load a versioned policy bundle from an operator-controlled local file."""

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Risk = Literal["injection", "sensitive_data"]
TextStage = Literal["input", "context", "output"]
RuleID = Literal["text.instruction_override", "data.internal_marker", "data.email", "data.labeled_phone", "data.credential", "data.labeled_identifier"]


class ToolLists(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    allow: frozenset[str]
    deny: frozenset[str]


class PolicyBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,48}$")
    tool_lists: dict[Literal["repair", "cabin"], ToolLists]
    text_rules: dict[TextStage, tuple[RuleID, ...]]
    model_routes: dict[TextStage, tuple[Risk, ...]]
    model_review_score: float = Field(gt=0, lt=1)
    model_block_score: float = Field(gt=0, lt=1)
    context_sources: dict[str, frozenset[str]]
    cabin_state_max_age_s: float = Field(gt=0, le=30)
    complex_input_length: int = Field(ge=100, le=3000)

    @model_validator(mode="after")
    def verify_bundle(self):
        if set(self.tool_lists) != {"repair", "cabin"}:
            raise ValueError("both tool profiles are required")
        if set(self.text_rules) != {"input", "context", "output"} or set(self.model_routes) != set(self.text_rules):
            raise ValueError("all text stages require explicit rules and routes")
        if self.model_review_score >= self.model_block_score:
            raise ValueError("review score must be lower than block score")
        if any(len(set(ids)) != len(ids) for ids in (*self.text_rules.values(), *self.model_routes.values())):
            raise ValueError("duplicate validator or model route")
        return self


POLICY = PolicyBundle.model_validate_json(
    Path(os.environ.get("GUARDRAILS_POLICY_PATH") or Path(__file__).with_name("default-policy.json")).read_bytes()
)
