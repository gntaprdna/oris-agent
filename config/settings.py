"""ORIS — Orion Insight | Settings (config layer)
Semua environment variables dan client setup ada di sini.
"""
import os
import logging
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import set_tracing_disabled, ModelSettings
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel

load_dotenv()
set_tracing_disabled(True)
logger = logging.getLogger(__name__)

# ── API Keys ──────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
SUPABASE_URL       = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY       = os.getenv("SUPABASE_KEY", "")
ORION_ALPHA_API_URL = os.getenv("ORION_ALPHA_API_URL", "https://web-production-9318e.up.railway.app")
ORION_ALPHA_API_KEY = os.getenv("ORION_ALPHA_API_KEY", "")

# ── App Info ──────────────────────────────────────────────────────────────────
APP_NAME = os.getenv("APP_NAME", "ORIS - Orion Insight")
APP_URL  = os.getenv("APP_URL", "http://localhost")
PORT     = int(os.getenv("PORT", 8080))

# ── Validasi wajib ────────────────────────────────────────────────────────────
if not OPENROUTER_API_KEY or OPENROUTER_API_KEY.startswith("sk-or-v1-xxxx"):
    raise EnvironmentError(
        "\n❌ OPENROUTER_API_KEY belum diset!\n"
        "   Salin .env.example ke .env dan isi API key kamu.\n"
    )

# ── OpenRouter Client ─────────────────────────────────────────────────────────
openrouter_client = AsyncOpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1",
    default_headers={
        "HTTP-Referer": APP_URL,
        "X-Title": APP_NAME,
    },
)

# ── Model factory ─────────────────────────────────────────────────────────────
def get_model(model_name: str) -> OpenAIChatCompletionsModel:
    return OpenAIChatCompletionsModel(
        model=model_name,
        openai_client=openrouter_client,
    )

# ── Fallback chain ────────────────────────────────────────────────────────────
FALLBACK_MODELS = [
    "openrouter/auto",
    "google/gemma-3-27b-it:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "microsoft/phi-4-reasoning-plus:free",
    "deepseek/deepseek-v3-base:free",
]

# ── Model settings per agent ──────────────────────────────────────────────────
RESEARCHER_SETTINGS = ModelSettings(temperature=0.2, max_tokens=4096)
WRITER_SETTINGS     = ModelSettings(temperature=0.6, max_tokens=8192)
MONITOR_SETTINGS    = ModelSettings(temperature=0.1, max_tokens=2048)

# ── Feature flags ─────────────────────────────────────────────────────────────
USE_SUPABASE    = bool(SUPABASE_URL and SUPABASE_KEY)
USE_VECTOR_STORE = False  # aktifkan kalau sudah setup pgvector
