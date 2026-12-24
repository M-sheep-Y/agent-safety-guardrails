"""Shared request limits and metadata-only validation errors."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class BodyLimit:
    """Bound the encoded request before FastAPI parses JSON, including chunked requests."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").removeprefix(scope.get("root_path") or "/").lstrip("/")
        limit = 40_000 if path == "v1/turns" else 64_000 if path.startswith("v1/checks/") else None
        if scope["type"] != "http" or scope.get("method") != "POST" or limit is None:
            await self.app(scope, receive, send)
            return

        body = bytearray()
        while True:
            frame = await receive()
            if frame["type"] == "http.disconnect":
                return
            chunk = frame.get("body", b"")
            if len(body) + len(chunk) > limit:
                response = JSONResponse(status_code=413, content={"detail": f"Request body exceeds {limit} bytes."})
                await response(scope, receive, send)
                return
            body.extend(chunk)
            if not frame.get("more_body"):
                break

        async def receive_body():
            nonlocal body
            if body is None:
                return await receive()
            frame = {"type": "http.request", "body": bytes(body), "more_body": False}
            body = None
            return frame

        await self.app(scope, receive_body, send)


def install_guards(app: FastAPI) -> None:
    app.add_middleware(BodyLimit)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, __):
        return JSONResponse(status_code=422, content={"detail": "Request does not match the input contract."})
