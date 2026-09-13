from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.middleware.auth import AuthMiddleware
from app.middleware.correlation import CorrelationIdMiddleware
from app.middleware.rate_limiter import RateLimiterMiddleware
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.health import router as health_router
from app.routes.sessions import router as sessions_router
from app.services.audit_logger import get_audit_logger
from app.services.cost_tracker import get_cost_tracker
from app.services.session_store import get_session_store


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Constructed once per process (not per request) so their redis.asyncio
    # clients live in this event loop for the app's whole lifetime — see
    # audit_logger.py's docstring on why a fresh client per call is only
    # correct for the ephemeral-loop sync path, not here.
    app.state.session_store = get_session_store()
    app.state.audit_logger = get_audit_logger()
    app.state.cost_tracker = get_cost_tracker()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Middleware added last runs first (outermost) in Starlette's stack, so this
# order gives: CORS handled -> correlation ID assigned -> rate limit checked
# -> auth validated -> route handler. CORS must be outermost: a cross-origin
# browser preflight (OPTIONS) request carries no auth header, so if it hit
# AuthMiddleware first it would get rejected with 401 before CORSMiddleware
# ever got a chance to answer it. Every response (including 401s and 429s)
# still carries the correlation ID since that middleware wraps everything
# inside CORS.
app.add_middleware(AuthMiddleware)
app.add_middleware(RateLimiterMiddleware)
app.add_middleware(CorrelationIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.allowed_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(sessions_router)
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
