import asyncio

import httpx
import redis.asyncio as redis
from fastapi import APIRouter

from app.config import settings

router = APIRouter()

_HTTP_TIMEOUT = httpx.Timeout(2.0)


async def _check_http(name: str, url: str) -> tuple[str, str]:
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            resp = await client.get(f"{url}/health")
            resp.raise_for_status()
        return name, "ok"
    except Exception:
        return name, "unreachable"


async def _check_redis() -> tuple[str, str]:
    try:
        client = redis.from_url(settings.redis_url, socket_connect_timeout=2.0)
        try:
            await client.ping()
            return "redis", "ok"
        finally:
            await client.aclose()
    except Exception:
        return "redis", "unreachable"


@router.get("/api/health")
async def health() -> dict[str, object]:
    results = await asyncio.gather(
        _check_redis(),
        _check_http("mcp-accounts", settings.mcp_accounts_url),
        _check_http("mcp-transactions", settings.mcp_transactions_url),
        _check_http("mcp-services", settings.mcp_services_url),
    )
    dependencies = dict(results)
    overall = "ok" if all(status == "ok" for status in dependencies.values()) else "degraded"
    return {"status": overall, "dependencies": dependencies}
