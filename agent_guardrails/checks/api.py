"""Independent JSON APIs and a minimal application without case integrations."""

from fastapi import APIRouter, FastAPI

from ..http import install_guards
from .contracts import Decision
from .engine import check_context, check_input, check_output
from .tools import check_receipt, check_tool

router = APIRouter(prefix="/v1/checks", tags=["Guardrail checks"])
router.post("/input", response_model=Decision)(check_input)
router.post("/tool", response_model=Decision)(check_tool)
router.post("/receipt", response_model=Decision)(check_receipt)
router.post("/context", response_model=Decision)(check_context)
router.post("/output", response_model=Decision)(check_output)

app = FastAPI(title="Agent Guardrail Checks", version="1.0.0")
install_guards(app)
app.include_router(router)
