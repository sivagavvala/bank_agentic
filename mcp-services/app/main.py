from fastapi import FastAPI

from app.routes import router

app = FastAPI(title="Service MCP Server")
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "mcp-services"}
