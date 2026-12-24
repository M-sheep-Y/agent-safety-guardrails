"""HTTP and Server-Sent Events transport for the safety monitoring service."""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .checks.api import router as checks_router
from .http import install_guards
from .models import large_model_name
from .pipeline import run_turn
from .policy import POLICY_VERSION, TARGETS, TOOL_CATALOG, Scenario
from .config import POLICY

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Agent Safety Guardrails", version="1.0.0")
install_guards(app)
app.include_router(checks_router)
app.mount("/assets", StaticFiles(directory=STATIC), name="assets")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scenario: Scenario = "repair"
    message: str = Field(min_length=1, max_length=3000)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/v1/health")
def health():
    return {"status": "ok", "mode": "synthetic", "policy": POLICY_VERSION,
            "tools": len(TOOL_CATALOG), "semantic_model": large_model_name()}


@app.get("/v1/tools")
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


@app.post("/v1/turns", response_class=StreamingResponse)
def chat(request: ChatRequest):
    def events():
        pending = []
        for kind, data in run_turn(request.scenario, request.message):
            pending.append(f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n")
            model_start = kind == "check_started" and data["source"] == "large_model"
            if kind in {"run", "stage", "result"} or model_start:
                yield "".join(pending)
                pending.clear()

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
