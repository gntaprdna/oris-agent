"""ORIS — Orion Insight | Config dengan auto-fallback model."""

import os
import logging
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import set_tracing_disabled
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from agents import ModelSettings

load_dotenv()
set_tracing_disabled(True)
logger = logging.getLogger(__name__)

_api_key = os.getenv("OPENROUTER_API_KEY")
if not _api_key or _api_key.startswith("sk-or-v1-xxxx"):
    raise EnvironmentError(
        "\n❌ OPENROUTER_API_KEY belum diset!\n"
        "   Salin .env.example ke .env dan isi API key kamu.\n"
    )

openrouter_client = AsyncOpenAI(
    api_key=_api_key,
    base_url="https://openrouter.ai/api/v1",
    default_headers={
        "HTTP-Referer": os.getenv("APP_URL", "http://localhost"),
        "X-Title": os.getenv("APP_NAME", "ORIS - Orion Insight"),
    },
)

def get_model(model_name: str) -> OpenAIChatCompletionsModel:
    return OpenAIChatCompletionsModel(
        model=model_name,
        openai_client=openrouter_client,
    )

# Urutan fallback — dicoba satu per satu kalau kena 429/404
FALLBACK_MODELS = [
    "openrouter/free",                              # Auto-router, support tools
    "google/gemma-3-27b-it:free",                  # Confirmed support tools
    "meta-llama/llama-3.3-70b-instruct:free",      # Confirmed support tools
    "microsoft/phi-4-reasoning-plus:free",          # Support tools
    "deepseek/deepseek-v3-base:free",              # Support tools
]



MODELS = {
    "researcher": get_model(FALLBACK_MODELS[0]),
    "writer":     get_model(FALLBACK_MODELS[0]),
}

RESEARCHER_SETTINGS = ModelSettings(temperature=0.2, max_tokens=2048)
WRITER_SETTINGS     = ModelSettings(temperature=0.6, max_tokens=3072)
