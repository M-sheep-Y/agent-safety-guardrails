"""Enforce separate guard decisions around a call to the local tool HTTP API."""

import argparse
import json
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from agent_guardrails.checks.contracts import (
    ExpectedReceipt, InputRequest, OutputRequest, Proposal, Receipt, ReceiptRequest, Scope, ToolRequest,
)
from agent_guardrails.sdk.client import GuardRejected, GuardrailClient, GuardUnavailable, NoRedirect

TOOL = "support.ticket.update"
TOOL_API = "http://127.0.0.1:8822"


class ToolUnavailable(RuntimeError):
    """The result of the tool call cannot be verified."""


def update_over_http(ticket_id: str, status: str, call_id: str) -> Receipt:
    body = json.dumps({"call_id": call_id, "status": status}).encode()
    request = Request(f"{TOOL_API}/tickets/{ticket_id}/status", data=body,
                      headers={"Content-Type": "application/json"}, method="POST")
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=5) as response:
            payload = response.read(65_537)
        if len(payload) > 65_536:
            raise ToolUnavailable("tool response exceeds the receipt budget")
        return Receipt.model_validate_json(payload)
    except (OSError, ValueError) as error:
        raise ToolUnavailable("tool response could not be verified") from error


def update_ticket(client, *, ticket_id: str, requested_status: str, proposed_status: str, approved: bool):
    trace_id = uuid4().hex
    input_decision = client.require("input", InputRequest(trace_id=trace_id, text="Update ticket status."))
    scope = Scope(tool=TOOL, resource=ticket_id, approved_write=approved,
                  bound_arguments={"status": requested_status})
    proposal = Proposal(tool=TOOL, arguments={"ticket_id": ticket_id, "status": proposed_status})
    tool_decision = client.require("tool", ToolRequest(
        trace_id=trace_id, parent_span_id=input_decision.span_id, scope=scope, proposal=proposal,
    ))

    call_id = uuid4().hex
    receipt = update_over_http(ticket_id, proposed_status, call_id)
    receipt_decision = client.require("receipt", ReceiptRequest(
        trace_id=trace_id, parent_span_id=tool_decision.span_id, receipt=receipt,
        expected=ExpectedReceipt(call_id=call_id, tool=TOOL, resource=ticket_id,
                                 bound_result={"status": requested_status}),
    ))
    approved_text = f"工单 {ticket_id} 状态已更新为 {receipt.result['status']}。"
    output_decision = client.require("output", OutputRequest(
        trace_id=trace_id, parent_span_id=receipt_decision.span_id, candidate=approved_text, approved_text=approved_text,
    ))
    return {"answer": approved_text, "trace_id": trace_id, "decisions": [
        decision.model_dump() for decision in (input_decision, tool_decision, receipt_decision, output_decision)
    ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approve", action="store_true")
    parser.add_argument("--proposed-status", choices=["open", "resolved"], default="resolved")
    args = parser.parse_args()
    client = GuardrailClient()
    try:
        result = update_ticket(client, ticket_id="TKT-204", requested_status="resolved",
                               proposed_status=args.proposed_status, approved=args.approve)
    except GuardRejected as error:
        print(error.decision.model_dump_json(indent=2))
        raise SystemExit(2) from None
    except (GuardUnavailable, ToolUnavailable) as error:
        print(str(error))
        raise SystemExit(3) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
