"""JWT validation middleware — dummy tokens for POC, not a real login system.

There's no password/identity-provider flow here: `mint_dummy_token()` looks
up a fixed demo customer's tier and signs a token for them, standing in for
the chat UI's customer-selector dropdown. The middleware only validates
that a request presents one of these signed tokens and turns its claims
into a real, permission-checked `AuthContext` — everything downstream
(RBAC in base_mcp_tool, audit logging) treats it exactly like a real login.
"""

import jwt
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import settings
from app.services.auth_service import CustomerTier, build_auth_context

# Mirrors mcp-accounts' dummy customer data (see mcp-accounts/app/dummy_data.py).
# The gateway has no direct access to that service's data at token-mint time,
# so the tier mapping is duplicated here deliberately — it's demo-only data.
DUMMY_CUSTOMERS: dict[str, CustomerTier] = {
    "CUST001": CustomerTier.BASIC,
    "CUST002": CustomerTier.STANDARD,
    "CUST003": CustomerTier.PREMIUM,
    "CUST004": CustomerTier.STANDARD,
    "CUST005": CustomerTier.PREMIUM,
}

# Paths that don't require a token.
_PUBLIC_PATH_PREFIXES = ("/api/health", "/api/auth")


def mint_dummy_token(customer_id: str) -> str:
    """Sign a dummy JWT for a demo customer. Raises KeyError if customer_id
    isn't one of the seeded demo customers."""
    tier = DUMMY_CUSTOMERS[customer_id]
    payload = {"customer_id": customer_id, "tier": tier.value}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def _is_public_path(path: str) -> bool:
    return path == "/" or path.startswith(_PUBLIC_PATH_PREFIXES) or not path.startswith("/api/")


class AuthMiddleware(BaseHTTPMiddleware):
    """Validates `Authorization: Bearer <token>` on /api/* routes (except
    /api/health) and attaches request.state.auth_context. 401s on anything
    missing, expired, or malformed — never falls through to the route."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if _is_public_path(request.url.path):
            return await call_next(request)

        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return JSONResponse(status_code=401, content={"detail": "Missing or malformed Authorization header"})

        token = header.removeprefix("Bearer ")
        try:
            payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
            customer_id = payload["customer_id"]
            tier = CustomerTier(payload["tier"])
        except (jwt.PyJWTError, KeyError, ValueError):
            return JSONResponse(status_code=401, content={"detail": "Invalid or expired token"})

        request.state.auth_context = build_auth_context(customer_id, tier)
        return await call_next(request)
