"""Load a versioned policy bundle from an operator-controlled local file."""

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .text_policy import TextPolicy

class ToolLists(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    allow: frozenset[str]
    deny: frozenset[str]


class PolicyBundle(TextPolicy):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,48}$")
    tool_lists: dict[Literal["repair", "cabin"], ToolLists]
    context_sources: dict[str, frozenset[str]]
    cabin_state_max_age_s: float = Field(gt=0, le=30)

    @model_validator(mode="after")
    def verify_bundle(self):
        if set(self.tool_lists) != {"repair", "cabin"}:
            raise ValueError("both tool profiles are required")
        return self


POLICY = PolicyBundle.model_validate_json(
    Path(os.environ.get("GUARDRAILS_POLICY_PATH") or Path(__file__).with_name("default-policy.json")).read_bytes()
)
