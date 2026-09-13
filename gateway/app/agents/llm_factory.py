"""Pluggable LLM construction for CrewAI agents.

IMPORTANT: CrewAI's `LLM.__new__()` is a factory that silently swaps in
provider-specific subclasses. Subclassing `LLM` yourself breaks unless you
override `__new__` to call `object.__new__(cls)` directly — so this module
never subclasses `LLM`. It only ever constructs `crewai.LLM` directly with
litellm-style `"<provider>/<model>"` strings, per provider.
"""

from crewai import LLM

from app.config import LLMProvider, settings


def create_llm(provider: LLMProvider | None = None) -> LLM:
    """Build a CrewAI LLM for the given provider.

    Priority: explicit `provider` arg -> `settings.llm_provider` (env
    LLM_PROVIDER) -> LLMProvider.OLLAMA.
    """
    resolved = provider or settings.llm_provider

    if resolved == LLMProvider.OLLAMA:
        return LLM(
            model=f"ollama/{settings.ollama_model}",
            base_url=settings.ollama_base_url,
        )

    if resolved == LLMProvider.AZURE_OPENAI:
        if not settings.azure_deployment_name or not settings.azure_api_base:
            raise ValueError(
                "AZURE_DEPLOYMENT_NAME and AZURE_API_BASE must be set to use the azure_openai provider"
            )
        return LLM(
            model=f"azure/{settings.azure_deployment_name}",
            api_key=settings.azure_api_key,
            api_base=settings.azure_api_base,
            api_version=settings.azure_api_version,
        )

    if resolved == LLMProvider.BEDROCK:
        if not settings.bedrock_model_id:
            raise ValueError("BEDROCK_MODEL_ID must be set to use the bedrock provider")
        return LLM(
            model=f"bedrock/{settings.bedrock_model_id}",
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            aws_region_name=settings.aws_default_region,
        )

    if resolved == LLMProvider.GROQ:
        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY must be set to use the groq provider")
        return LLM(
            model=f"groq/{settings.groq_model}",
            api_key=settings.groq_api_key,
        )

    raise ValueError(f"Unknown LLM provider: {resolved}")
