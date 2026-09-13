from enum import Enum

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    OLLAMA = "ollama"
    AZURE_OPENAI = "azure_openai"
    BEDROCK = "bedrock"
    GROQ = "groq"


class Settings(BaseSettings):
    """Central app configuration, sourced from environment variables.

    Extended by later stages as they need new settings (rate limits, JWT
    secret, guardrail thresholds, etc.) — kept minimal here to what the
    gateway skeleton and health check actually use.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Banking Agentic Gateway"

    # LLM provider selection
    llm_provider: LLMProvider = LLMProvider.OLLAMA
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "llama3.1:8b"
    # Unset for a local/self-hosted daemon (no auth). Set together with
    # OLLAMA_BASE_URL=https://ollama.com to use Ollama Cloud's direct API
    # instead — no local daemon or tunnel needed, reachable from anywhere.
    ollama_api_key: str | None = None
    azure_deployment_name: str | None = None
    azure_api_key: str | None = None
    azure_api_base: str | None = None
    azure_api_version: str | None = None
    bedrock_model_id: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_default_region: str | None = None
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"

    # Session store
    redis_url: str = "redis://redis:6379/0"

    # Audit log
    audit_log_path: str = "audit.jsonl"

    # MCP backend services
    mcp_accounts_url: str = "http://mcp-accounts:8001"
    mcp_transactions_url: str = "http://mcp-transactions:8002"
    mcp_services_url: str = "http://mcp-services:8003"

    # Auth (dummy JWT for POC — not a real login system)
    jwt_secret: str = "dev-secret-change-me-in-production"
    jwt_algorithm: str = "HS256"

    # Rate limiting (token bucket, per client IP)
    rate_limit_capacity: int = 20
    rate_limit_refill_per_sec: float = 0.5

    # CORS: comma-separated list of allowed origins. Needed once the static
    # frontend is deployed separately from the gateway (e.g. Vercel calling
    # a Render-hosted gateway) — same-origin local/Docker use doesn't need
    # this, hence the permissive default.
    allowed_origins: str = "*"


settings = Settings()
