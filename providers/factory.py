"""LLM provider factory — reads config and returns the appropriate provider."""

import logging

from config.settings import get_settings
from providers.base import LLMProvider

logger = logging.getLogger("jobflowtrack.providers.factory")


def get_provider() -> LLMProvider:
    """Create and return the configured LLM provider.

    Reads JOBFLOWTRACK_LLM_PROVIDER from config and instantiates the matching provider.

    Returns:
        An LLMProvider instance ready to use.

    Raises:
        ValueError: If the configured provider is unknown.
    """
    settings = get_settings()
    provider_name = settings.llm_provider
    model = settings.llm_model

    logger.info(f"Creating LLM provider: {provider_name} (model: {model})")

    match provider_name:
        case "gemini":
            from providers.gemini import GeminiProvider
            return GeminiProvider(api_key=settings.gemini_api_key, model=model)

        case "claude":
            from providers.claude import ClaudeProvider
            return ClaudeProvider(api_key=settings.anthropic_api_key, model=model)

        case "openai":
            from providers.openai import OpenAIProvider
            return OpenAIProvider(api_key=settings.openai_api_key, model=model)

        case "ollama":
            from providers.ollama import OllamaProvider
            return OllamaProvider(base_url=settings.ollama_base_url, model=model)

        case _:
            raise ValueError(
                f"Unknown LLM provider: '{provider_name}'. "
                f"Valid options: gemini, claude, openai, ollama"
            )
