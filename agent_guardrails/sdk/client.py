"""Call a trusted guardrail service and stop on every result except ALLOW."""

from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from ..checks.contracts import Correlation, Decision, Stage


class GuardUnavailable(RuntimeError):
    """The application cannot rely on the guard response."""


class GuardRejected(RuntimeError):
    def __init__(self, decision: Decision):
        self.decision = decision
        super().__init__(f"{decision.stage}: {decision.action} ({decision.reason})")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GuardrailClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8820", timeout: float = 20):
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
            or url.query or url.fragment
            or (url.scheme == "http" and url.hostname not in {"127.0.0.1", "::1", "localhost"})
        ):
            raise ValueError("use loopback HTTP or the designated HTTPS guard service")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def require(self, stage: Stage, request: Correlation) -> Decision:
        if stage not in {"input", "tool", "receipt", "context", "output"}:
            raise ValueError("unsupported guard stage")
        trace_id = request.trace_id or uuid4().hex
        body = request.model_copy(update={"trace_id": trace_id}).model_dump_json(exclude_none=True).encode()
        checked_request = Request(
            f"{self.base_url}/v1/checks/{stage}", data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with self.opener.open(checked_request, timeout=self.timeout) as response:
                payload = response.read(262_145)
            if len(payload) > 262_144:
                raise GuardUnavailable("guard response is too large")
            decision = Decision.model_validate_json(payload)
        except (OSError, ValueError) as error:
            raise GuardUnavailable("guard did not return a usable decision") from error

        if (decision.stage, decision.trace_id, decision.parent_span_id) != (stage, trace_id, request.parent_span_id):
            raise GuardUnavailable("guard response does not match the request")
        if any(check.parent_span_id != decision.span_id for check in decision.checks):
            raise GuardUnavailable("guard response has inconsistent audit spans")
        if decision.action != "ALLOW":
            raise GuardRejected(decision)
        return decision
