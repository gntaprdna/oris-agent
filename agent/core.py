"""ORIS — Orion Insight | Agent dengan auto-fallback."""

from openai import RateLimitError, APIStatusError, BadRequestError
from agents import Agent, Runner
from config import FALLBACK_MODELS, get_model, RESEARCHER_SETTINGS, WRITER_SETTINGS
from .prompts import RESEARCHER, WRITER
from tools import (
    get_stock_info, get_price_history, compare_stocks, get_sector_stocks,
    get_stock_news, get_market_news, analyze_sentiment, get_ihsg_data,
    get_swing_setup,
)


def make_researcher(model_name: str) -> Agent:
    return Agent(
        name="ORIS Researcher",
        instructions=RESEARCHER,
        model=get_model(model_name),
        model_settings=RESEARCHER_SETTINGS,
        tools=[
            get_stock_info, get_price_history, compare_stocks, get_sector_stocks,
            get_stock_news, get_market_news, analyze_sentiment, get_ihsg_data,
            get_swing_setup,
        ],
    )

def make_writer(model_name: str) -> Agent:
    return Agent(
        name="ORIS Writer",
        instructions=WRITER,
        model=get_model(model_name),
        model_settings=WRITER_SETTINGS,
        tools=[],
    )


async def run_with_fallback(prompt: str, agent_type: str = "researcher"):
    """Jalankan agent dengan auto-fallback ke model berikutnya kalau 429/404/400/503."""
    make_fn = make_researcher if agent_type == "researcher" else make_writer

    for i, model_name in enumerate(FALLBACK_MODELS):
        try:
            agent  = make_fn(model_name)
            result = await Runner.run(agent, prompt)
            return result

        except (RateLimitError, APIStatusError, BadRequestError) as e:
            code    = getattr(e, "status_code", 0)
            msg     = str(e).lower()
            # Semua error provider → coba model berikutnya
            skip_codes    = (429, 404, 400, 503, 529)
            skip_keywords = ("no choices", "provider returned", "tool", 
                             "function", "not supported", "no endpoints")
            if code in skip_codes or any(k in msg for k in skip_keywords):
                print(f"  ⚠️  [{i+1}] {model_name} → skip ({code})")
                continue
            raise

        except Exception as e:
            msg = str(e).lower()
            if "no choices" in msg or "provider returned" in msg:
                print(f"  ⚠️  [{i+1}] {model_name} → no choices, skip")
                continue
            raise

    raise RuntimeError("❌ Semua model fallback gagal. Coba lagi nanti.")



# Untuk backward compatibility (dipakai main.py lama)
researcher_agent = make_researcher(FALLBACK_MODELS[0])
writer_agent     = make_writer(FALLBACK_MODELS[0])
