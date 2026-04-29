"""ORIS — Executor
run_with_fallback: jalankan agent dengan auto-fallback ke model berikutnya.
Sama persis dengan logic di agent/core.py lama, tapi lebih clean.
"""
import logging
from openai import RateLimitError, APIStatusError, BadRequestError
from agents import Runner
from config.settings import FALLBACK_MODELS
from .agent import get_agent_factory

logger = logging.getLogger(__name__)

# Error codes yang trigger fallback ke model berikutnya
_SKIP_CODES    = (429, 403, 404, 400, 503, 529)
_SKIP_KEYWORDS = (
    "no choices", "provider returned", "tool",
    "function", "not supported", "no endpoints",
    "key limit", "daily limit", "quota",
)


async def run_with_fallback(prompt: str, agent_type: str = "researcher"):
    """
    Jalankan agent dengan auto-fallback ke model berikutnya kalau kena 429/404/400/503.

    Args:
        prompt:     Query / instruksi untuk agent
        agent_type: "researcher" | "writer" | "portfolio_monitor"

    Returns:
        RunResult dari openai-agents SDK

    Raises:
        RuntimeError: kalau semua model fallback gagal
    """
    make_agent        = get_agent_factory(agent_type)
    last_was_key_limit = False

    for i, model_name in enumerate(FALLBACK_MODELS):
        try:
            agent  = make_agent(model_name)
            result = await Runner.run(agent, prompt)
            return result

        except (RateLimitError, APIStatusError, BadRequestError) as e:
            code = getattr(e, "status_code", 0)
            msg  = str(e).lower()
            is_key_limit = code == 403 or any(k in msg for k in ("key limit", "daily limit", "quota"))
            if is_key_limit:
                last_was_key_limit = True
                logger.warning(f"[{i+1}/{len(FALLBACK_MODELS)}] {model_name} → key limit (403), skip")
                continue
            if code in _SKIP_CODES or any(k in msg for k in _SKIP_KEYWORDS):
                logger.warning(f"[{i+1}/{len(FALLBACK_MODELS)}] {model_name} → skip (code={code})")
                continue
            raise

        except Exception as e:
            msg = str(e).lower()
            if "no choices" in msg or "provider returned" in msg:
                logger.warning(f"[{i+1}/{len(FALLBACK_MODELS)}] {model_name} → no choices, skip")
                continue
            raise

    # Semua model gagal
    if last_was_key_limit:
        raise RuntimeError(
            "⚠️ OpenRouter API key limit harian sudah habis.\n"
            "Silakan:\n"
            "• Tunggu reset besok, atau\n"
            "• Top-up / upgrade limit di https://openrouter.ai/settings/keys"
        )
    raise RuntimeError(
        "❌ Semua model fallback gagal. Coba lagi nanti.\n"
        f"   Models tried: {FALLBACK_MODELS}"
    )
