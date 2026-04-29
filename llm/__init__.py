"""ORIS — LLM Providers
Abstraksi layer untuk switch provider (OpenRouter/OpenAI/Groq/Gemini).
Saat ini: OpenRouter dengan auto-fallback.
"""
from config.settings import (
    openrouter_client,
    get_model,
    FALLBACK_MODELS,
    RESEARCHER_SETTINGS,
    WRITER_SETTINGS,
    MONITOR_SETTINGS,
)

__all__ = [
    "openrouter_client",
    "get_model",
    "FALLBACK_MODELS",
    "RESEARCHER_SETTINGS",
    "WRITER_SETTINGS",
    "MONITOR_SETTINGS",
]
