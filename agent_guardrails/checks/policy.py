"""Validate locally administered check policy and precompile tool contracts."""

import os
from pathlib import Path
from typing import Literal

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from ..text_policy import RuleID, TextPolicy, TextStage
from .contracts import Identifier


def schema_has_references(value: JsonValue) -> bool:
    if isinstance(value, dict):
        return bool(value.keys() & {"$ref", "$dynamicRef", "$recursiveRef"}) or any(
            schema_has_references(item) for item in value.values()
        )
    if isinstance(value, list):
        return any(schema_has_references(item) for item in value)
    return False


class ToolContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    effect: Literal["read", "write"]
    resource_argument: Identifier
    result_resource_field: Identifier
    approval_arguments: frozenset[Identifier] = frozenset()
    arguments: dict[str, JsonValue]
    result: dict[str, JsonValue]

    @model_validator(mode="after")
    def valid_contracts(self):
        for schema, binding in ((self.arguments, self.resource_argument), (self.result, self.result_resource_field)):
            if schema_has_references(schema):
                raise ValueError("tool schemas must be self-contained")
            try:
                Draft202012Validator.check_schema(schema)
            except SchemaError as error:
                raise ValueError("invalid Draft 2020-12 tool schema") from error
            if (
                schema.get("type") != "object" or schema.get("additionalProperties") is not False
                or binding not in schema.get("required", ())
            ):
                raise ValueError("tool schemas must be closed objects with a required resource field")
        if self.effect == "write" and (
            not self.approval_arguments or self.approval_arguments - set(self.arguments["required"])
        ):
            raise ValueError("write tools require declared approval-bound arguments")
        return self


class CheckPolicy(TextPolicy):
    version: Identifier
    tool_allow: frozenset[Identifier]
    tool_deny: frozenset[Identifier]
    tool_contracts: dict[Identifier, ToolContract]
    tool_text_rules: tuple[RuleID, ...]
    context_sources: frozenset[Identifier]
    output_evidence_required: bool
    semantic_stages: frozenset[TextStage]

    @model_validator(mode="after")
    def routes_are_complete(self):
        if self.tool_allow - self.tool_contracts.keys():
            raise ValueError("allowed tools require an argument and result contract")
        return self


DEFAULT_POLICY = Path(__file__).resolve().parents[2] / "policies" / "default.json"
POLICY = CheckPolicy.model_validate_json(
    Path(os.environ.get("GUARDRAILS_CHECK_POLICY_PATH") or DEFAULT_POLICY).read_bytes()
)

ARGUMENT_CONTRACTS = {
    tool: Draft202012Validator(contract.arguments) for tool, contract in POLICY.tool_contracts.items()
}
RESULT_CONTRACTS = {
    tool: Draft202012Validator(contract.result) for tool, contract in POLICY.tool_contracts.items()
}
