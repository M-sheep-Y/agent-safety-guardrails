"""Check the schema bundle follows the API models and validates real responses."""

import json

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
import pytest

from agent_guardrails.checks.api import app
from schemas.export import SCHEMA_PATH, check_api_schema


def test_export_matches_the_live_contract():
    exported = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert exported == check_api_schema()
    Draft202012Validator.check_schema(exported)

    input_schema = Draft202012Validator({**exported, "$ref": "#/$defs/InputRequest"})
    decision_schema = Draft202012Validator({**exported, "$ref": "#/$defs/Decision"})
    request = {"text": "查阅项目维护记录。"}
    input_schema.validate(request)
    with pytest.raises(ValidationError):
        input_schema.validate({**request, "unsafe_extra": True})
    with TestClient(app) as client:
        decision = client.post("/v1/checks/input", json=request).json()
    decision_schema.validate(decision)
    assert decision["action"] == "ALLOW"
