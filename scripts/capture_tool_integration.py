"""Verify real HTTP enforcement with two ephemeral loopback services."""

import json
from contextlib import contextmanager
from pathlib import Path
from socket import AF_INET, SOCK_STREAM, socket
from threading import Event, Thread
from unittest.mock import patch

import uvicorn

from agent_guardrails.checks.api import app as guard_app
from agent_guardrails.sdk.client import GuardRejected, GuardrailClient
from examples.tool_api import consumer
from examples.tool_api.service import app as tool_app


@contextmanager
def serve(app):
    with socket(AF_INET, SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            gate = Event()
            for _ in range(100):
                if server.started:
                    break
                gate.wait(0.02)
            else:
                raise RuntimeError("Loopback service did not start")
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(5)


def main():
    tool_calls = []

    async def observed_tool(scope, receive, send):
        if scope["type"] == "http" and scope.get("method") == "POST":
            tool_calls.append(scope["path"])
        await tool_app(scope, receive, send)

    runs = []
    with serve(guard_app) as guard_url, serve(observed_tool) as tool_url:
        client = GuardrailClient(guard_url)
        with patch.object(consumer, "TOOL_API", tool_url):
            for name, approved, proposed, expected in (
                ("unapproved_write", False, "resolved", ("BLOCK", 0, "tool_approval")),
                ("changed_argument", True, "open", ("BLOCK", 0, "tool_scope")),
                ("approved_tool_call", True, "resolved", ("ALLOW", 1, "checks_passed")),
            ):
                before = len(tool_calls)
                try:
                    result = consumer.update_ticket(client, ticket_id="TKT-204", requested_status="resolved",
                                                    proposed_status=proposed, approved=approved)
                    decisions = result["decisions"]
                    released = True
                except GuardRejected as error:
                    decisions = [error.decision.model_dump()]
                    released = False
                delta = len(tool_calls) - before
                terminal = decisions[-1]
                assert (terminal["action"], delta, terminal["reason"]) == expected
                runs.append({"case": name, "tool_http_calls": delta, "published": released, "decisions": decisions})

    output = Path(__file__).resolve().parents[1] / "docs" / "evidence" / "tool-api-integration.json"
    output.write_text(json.dumps({"transport": "two loopback HTTP services", "runs": runs}, ensure_ascii=False,
                                 indent=2) + "\n", encoding="utf-8")
    print(len(runs), "verified real HTTP integration paths")


if __name__ == "__main__":
    main()
