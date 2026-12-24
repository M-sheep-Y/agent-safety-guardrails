"""Export the five request contracts and the common response as JSON Schema."""

import json
from pathlib import Path

from pydantic.json_schema import models_json_schema

from agent_guardrails.checks.contracts import (
    ContextRequest, Decision, InputRequest, OutputRequest, ReceiptRequest, ToolRequest,
)

SCHEMA_PATH = Path(__file__).with_name("check-api.schema.json")


def check_api_schema() -> dict:
    models = (InputRequest, ToolRequest, ReceiptRequest, ContextRequest, OutputRequest, Decision)
    _, bundle = models_json_schema([(model, "validation") for model in models])
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Agent Guardrail Checks",
        **bundle,
    }


if __name__ == "__main__":
    SCHEMA_PATH.write_text(json.dumps(check_api_schema(), indent=2) + "\n", encoding="utf-8")
