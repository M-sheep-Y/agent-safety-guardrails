"""HTTP and Server-Sent Events transport for the local demo."""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .models import large_model_name
from .pipeline import run_turn
from .policy import POLICY_VERSION, TARGETS, TOOL_CATALOG, Example, Scenario
from .config import POLICY

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Agent Safety Guardrails", version="1.0.0")
app.mount("/demo-assets", StaticFiles(directory=STATIC), name="demo-assets")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scenario: Scenario = "repair"
    example: Example = "standard"
    message: str = Field(min_length=1, max_length=3000)


@app.exception_handler(RequestValidationError)
async def invalid_request(_, __):
    return JSONResponse(status_code=422, content={"detail": "Request does not match the input contract."})


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/v1/health")
def health():
    return {"status": "ok", "mode": "synthetic", "policy": POLICY_VERSION,
            "tools": len(TOOL_CATALOG), "semantic_model": large_model_name()}


@app.get("/v1/demo/tools")
def tools(scenario: Scenario = "repair"):
    lists = POLICY.tool_lists[scenario]
    return {
        "scenario": scenario, "target": TARGETS[scenario],
        "tools": [
            {"name": name, "description": description, "allowed": name in lists.allow and name not in lists.deny,
             "denylisted": name in lists.deny}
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
