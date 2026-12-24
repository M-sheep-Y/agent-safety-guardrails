"""Small local HTTP tool service for a support ticket workflow."""

from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict

from agent_guardrails.checks.contracts import Identifier

app = FastAPI(title="Support Ticket Tool API")
_tickets = {"TKT-204": "open"}
_lock = Lock()


class UpdateTicket(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    call_id: Identifier
    status: Literal["open", "resolved"]


@app.post("/tickets/{ticket_id}/status")
def update(ticket_id: Identifier, body: UpdateTicket):
    with _lock:
        if ticket_id not in _tickets:
            raise HTTPException(status_code=404, detail="Unknown ticket")
        _tickets[ticket_id] = body.status
        return {
            "call_id": body.call_id, "tool": "support.ticket.update", "resource": ticket_id,
            "completed": True, "result": {"ticket_id": ticket_id, "status": body.status},
        }
