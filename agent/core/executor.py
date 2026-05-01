"""ORIS — Executor
run_with_fallback: jalankan agent dengan auto-fallback ke model berikutnya.
Sama persis dengan logic di agent/core.py lama, tapi lebih clean.
"""
import re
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
            result.final_output = validate_output(result)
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

    # — should not reach here without returning above —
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


# ── Output Validation ────────────────────────────────────────────────────────
_PRICE_RE = re.compile(r"Rp\s?[\d.,]+")
_HALLUCINATION_WARN = (
    "\n\n⚠️ *Peringatan: beberapa angka dalam laporan ini mungkin tidak berasal "
    "dari data tool. Verifikasi ulang sebelum mengambil keputusan.*"
)


def validate_output(result) -> str:
    """
    Check if LLM output contains numbers that can be traced back to tool results.
    Appends a warning if potential hallucination is detected.
    """
    output = result.final_output if hasattr(result, "final_output") else str(result)

    # Collect all tool output texts from run result
    tool_texts = []
    if hasattr(result, "new_items"):
        for item in result.new_items:
            # Tool output items contain the raw tool result
            if hasattr(item, "output"):
                tool_texts.append(str(item.output))
            if hasattr(item, "raw_item") and isinstance(item.raw_item, dict):
                content = item.raw_item.get("content", "")
                if isinstance(content, str):
                    tool_texts.append(content)

    if not tool_texts:
        # No tool was called — high hallucination risk for data-heavy queries
        return output + _HALLUCINATION_WARN

    # Extract prices/numbers from LLM output
    output_prices = set(_PRICE_RE.findall(output))
    if not output_prices:
        return output  # no numeric claims to validate

    # Combine all tool outputs
    tool_combined = " ".join(tool_texts)

    # Check how many LLM prices appear in tool data
    verified = sum(1 for p in output_prices if p in tool_combined)
    ratio = verified / len(output_prices) if output_prices else 1.0

    if ratio < 0.3:
        logger.warning(
            f"Hallucination risk: only {verified}/{len(output_prices)} "
            f"prices in output match tool data"
        )
        return output + _HALLUCINATION_WARN

    return output
