"""Pluggable LLM construction for CrewAI agents.

IMPORTANT: CrewAI's `LLM.__new__()` is a factory that silently swaps in
provider-specific subclasses. Subclassing `LLM` yourself breaks unless you
override `__new__` to call `object.__new__(cls)` directly — so this module
never subclasses `LLM`. It only ever constructs `crewai.LLM` directly with
litellm-style `"<provider>/<model>"` strings, per provider.
"""

from crewai import LLM
from crewai.llms.cache import strip_cache_breakpoint

from app.config import LLMProvider, settings


def _patch_cache_breakpoint_stripping(llm: LLM) -> LLM:
    """Work around a CrewAI 1.15.21 bug (latest release at time of writing):
    the agent executor tags certain messages with an internal
    `cache_breakpoint` flag for prompt-caching (crewai/llms/cache.py), and
    that module's own docstring says each provider adapter must strip or
    translate the flag before the API call. That stripping is only
    implemented for CrewAI's Anthropic-native provider class and for
    `base_llm.py`'s `_format_messages` (used by e.g. the concrete class
    `LLM(model="ollama/...")` actually resolves to, via the `__new__`
    factory swap noted in the module docstring above) — the generic
    litellm-backed `LLM` class in `crewai/llm.py` never strips it, so it's
    forwarded as a literal message property. Ollama's API silently ignores
    unknown properties; Groq's strict OpenAI-compatible validation rejects
    the request outright ("property 'cache_breakpoint' is unsupported").

    `_format_messages_for_provider` is CrewAI's own designated per-provider
    adapter hook (see `_prepare_completion_params`) on that `crewai/llm.py`
    class specifically — patching it on this instance (not subclassing
    `LLM`, per the module docstring above) fills in the gap CrewAI's own
    design says belongs there. Other concrete classes the `__new__` swap
    can return (e.g. `OpenAICompatibleCompletion` for Ollama) don't have
    this method at all — already covered via `_format_messages` instead —
    hence the `hasattr` guard being a no-op for them. Remove this whole
    function once CrewAI strips the flag for every provider upstream.
    """
    original_format = getattr(llm, "_format_messages_for_provider", None)
    if original_format is None:
        return llm

    def _format_messages_for_provider_stripped(messages):
        for message in messages:
            strip_cache_breakpoint(message)
        return original_format(messages)

    llm._format_messages_for_provider = _format_messages_for_provider_stripped
    return llm


def create_llm(provider: LLMProvider | None = None) -> LLM:
    """Build a CrewAI LLM for the given provider.

    Priority: explicit `provider` arg -> `settings.llm_provider` (env
    LLM_PROVIDER) -> LLMProvider.OLLAMA.
    """
    resolved = provider or settings.llm_provider

    if resolved == LLMProvider.OLLAMA:
        # api_key is None for a local/self-hosted Ollama daemon (no auth) and
        # set for Ollama Cloud's direct API (OLLAMA_BASE_URL=https://ollama.com,
        # authenticated via Bearer token) — same "ollama/<model>" provider
        # either way, so this one branch covers both.
        llm = LLM(
            model=f"ollama/{settings.ollama_model}",
            base_url=settings.ollama_base_url,
            api_key=settings.ollama_api_key,
        )
        return _patch_cache_breakpoint_stripping(llm)

    if resolved == LLMProvider.AZURE_OPENAI:
        if not settings.azure_deployment_name or not settings.azure_api_base:
            raise ValueError(
                "AZURE_DEPLOYMENT_NAME and AZURE_API_BASE must be set to use the azure_openai provider"
            )
        llm = LLM(
            model=f"azure/{settings.azure_deployment_name}",
            api_key=settings.azure_api_key,
            api_base=settings.azure_api_base,
            api_version=settings.azure_api_version,
        )
        return _patch_cache_breakpoint_stripping(llm)

    if resolved == LLMProvider.BEDROCK:
        if not settings.bedrock_model_id:
            raise ValueError("BEDROCK_MODEL_ID must be set to use the bedrock provider")
        llm = LLM(
            model=f"bedrock/{settings.bedrock_model_id}",
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            aws_region_name=settings.aws_default_region,
        )
        return _patch_cache_breakpoint_stripping(llm)

    if resolved == LLMProvider.GROQ:
        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY must be set to use the groq provider")
        llm = LLM(
            model=f"groq/{settings.groq_model}",
            api_key=settings.groq_api_key,
        )
        return _patch_cache_breakpoint_stripping(llm)

    raise ValueError(f"Unknown LLM provider: {resolved}")
