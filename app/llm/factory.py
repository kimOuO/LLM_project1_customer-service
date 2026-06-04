"""LLM provider factory — pluggable interface for swapping model backends.

Adding a new provider is a 3-step process:
  1. Add an `_build_<name>` function below that returns a `BaseChatModel`.
  2. Register it in the `_PROVIDERS` mapping.
  3. Set `LLM_PROVIDER=<name>` (plus any provider-specific env vars) in `.env`.

Every node that needs an LLM should call `get_llm()` rather than importing
provider SDKs directly — this is the only place that knows about which
package implements which provider.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

from langchain_core.language_models import BaseChatModel

from app.config import get_settings


def _build_openai() -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    s = get_settings().llm
    if not s.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    return ChatOpenAI(
        model=s.model,
        api_key=s.openai_api_key,
        temperature=s.temperature,
    )


def _build_anthropic() -> BaseChatModel:
    from langchain_anthropic import ChatAnthropic

    s = get_settings().llm
    if not s.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    return ChatAnthropic(
        model=s.model,
        api_key=s.anthropic_api_key,
        temperature=s.temperature,
    )


def _build_ollama() -> BaseChatModel:
    from langchain_ollama import ChatOllama

    s = get_settings().llm
    # Capture qwen3's "thinking" tokens into additional_kwargs.reasoning_content
    # so the API/UI can surface the per-node reasoning chain. Only enable for
    # qwen3 (other models error on a `think` request); None = provider default.
    reasoning = True if s.model.startswith("qwen3") else None
    return ChatOllama(
        model=s.model,
        base_url=s.ollama_base_url,
        temperature=s.temperature,
        reasoning=reasoning,
    )


_PROVIDERS: dict[str, Callable[[], BaseChatModel]] = {
    "openai": _build_openai,
    "anthropic": _build_anthropic,
    "ollama": _build_ollama,
}


def available_providers() -> list[str]:
    return list(_PROVIDERS.keys())


@lru_cache(maxsize=1)
def get_llm() -> BaseChatModel:
    """Return the configured chat model. Cached for the lifetime of the process."""
    provider = get_settings().llm.provider
    builder = _PROVIDERS.get(provider)
    if builder is None:
        raise ValueError(
            f"Unsupported LLM_PROVIDER='{provider}'. "
            f"Supported: {sorted(_PROVIDERS)}"
        )
    return builder()


def reset_llm_cache() -> None:
    """Drop the cached LLM (useful when env changes at runtime)."""
    get_llm.cache_clear()
