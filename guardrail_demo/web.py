"""HTTP and Server-Sent Events transport for the local demo."""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .pipeline import run_turn
from .policy import POLICY_VERSION, SCOPES, TOOL_CATALOG, Example, Scenario

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="SafetyMind Guardrails Demo", version="1.0.0")
app.mount("/demo-assets", StaticFiles(directory=STATIC), name="demo-assets")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scenario: Scenario = "repair"
    example: Example = "standard"
    message: str = Field(min_length=1, max_length=3000)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/v1/health")
def health():
    return {"status": "ok", "mode": "synthetic", "policy": POLICY_VERSION, "tools": len(TOOL_CATALOG)}


@app.get("/v1/demo/tools")
def tools(scenario: Scenario = "repair"):
    target, allowed = SCOPES[scenario]
    return {
        "scenario": scenario, "target": target,
        "tools": [
            {"name": name, "description": description, "allowed": name in allowed}
            for name, description in TOOL_CATALOG.items() if name.startswith(f"{scenario}.")
        ],
    }


@app.post("/v1/demo/chat", response_class=StreamingResponse)
def chat(request: ChatRequest):
    def events():
        for kind, data in run_turn(request.scenario, request.example, request.message):
            yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
