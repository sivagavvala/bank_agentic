import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

CORRELATION_HEADER = "X-Correlation-ID"


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Every request gets a correlation ID: reused from the incoming header
    if the caller already has one (e.g. a retried request), otherwise a
    fresh UUID. Stored on request.state so route handlers can thread it
    through to agents, tool calls, and the audit log; echoed back on the
    response so a client can log it too. This is how a request is traced
    end to end: API -> agent -> tool calls -> audit log -> response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        correlation_id = request.headers.get(CORRELATION_HEADER) or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = correlation_id
        return response
