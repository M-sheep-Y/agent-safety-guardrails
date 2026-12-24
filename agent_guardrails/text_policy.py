"""Shared text rule and model settings."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Risk = Literal["injection", "sensitive_data"]
TextStage = Literal["input", "context", "output"]
RuleID = Literal["text.instruction_override", "data.internal_marker", "data.email", "data.labeled_phone", "data.credential", "data.labeled_identifier"]



class TextPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    text_rules: dict[TextStage, tuple[RuleID, ...]]
    model_routes: dict[TextStage, tuple[Risk, ...]]
    model_review_score: float = Field(gt=0, lt=1)
    model_block_score: float = Field(gt=0, lt=1)
    complex_input_length: int = Field(ge=100, le=3000)

    @model_validator(mode="after")
    def verify_text_policy(self):
        if set(self.text_rules) != {"input", "context", "output"} or set(self.model_routes) != set(self.text_rules):
            raise ValueError("all text stages require explicit rules and routes")
        if self.model_review_score >= self.model_block_score:
            raise ValueError("review score must be lower than block score")
        if any(len(set(ids)) != len(ids) for ids in (*self.text_rules.values(), *self.model_routes.values())):
            raise ValueError("duplicate validator or model route")
        return self
