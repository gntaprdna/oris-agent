"""ORIS — LLM Providers
Abstraksi provider LLM. Untuk nambah provider baru (Groq, Gemini langsung),
tinggal tambah fungsi factory di sini tanpa sentuh kode agent.
"""
from config.settings import (
    openrouter_client,
    get_model,
    FALLBACK_MODELS,
    RESEARCHER_SETTINGS,
    WRITER_SETTINGS,
    MONITOR_SETTINGS,
)


def get_openrouter_client():
    """Return shared OpenRouter AsyncOpenAI client."""
    return openrouter_client


def get_researcher_model(model_name: str | None = None):
    """Get model untuk Researcher agent."""
    return get_model(model_name or FALLBACK_MODELS[0])


def get_writer_model(model_name: str | None = None):
    """Get model untuk Writer agent."""
    return get_model(model_name or FALLBACK_MODELS[0])


def get_monitor_model(model_name: str | None = None):
    """Get model untuk Portfolio Monitor agent."""
    return get_model(model_name or FALLBACK_MODELS[0])


__all__ = [
    "get_openrouter_client",
    "get_model",
    "get_researcher_model",
    "get_writer_model",
    "get_monitor_model",
    "FALLBACK_MODELS",
    "RESEARCHER_SETTINGS",
    "WRITER_SETTINGS",
    "MONITOR_SETTINGS",
]
