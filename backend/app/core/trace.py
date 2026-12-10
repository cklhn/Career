from collections.abc import Callable
from uuid import uuid4

from fastapi import FastAPI, Request, Response

TRACE_HEADER = "X-Trace-Id"


def _request_trace_id(request: Request) -> str:
    incoming = request.headers.get(TRACE_HEADER, "").strip()
    if incoming and len(incoming) <= 64 and incoming.isascii():
        return incoming
    return uuid4().hex


def install_trace_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def attach_trace_id(request: Request, call_next: Callable) -> Response:
        trace_id = _request_trace_id(request)
        request.state.trace_id = trace_id
        response = await call_next(request)
        response.headers[TRACE_HEADER] = trace_id
        return response
