"""ORIS — Agent Factory
Buat instance Agent per tipe. Pisah dari executor agar mudah di-test dan di-extend.
"""
from pathlib import Path
from agents import Agent
from llm.providers import (
    get_researcher_model,
    get_writer_model,
    get_monitor_model,
    RESEARCHER_SETTINGS,
    WRITER_SETTINGS,
    MONITOR_SETTINGS,
)
from tools import (
    get_stock_info, get_price_history, compare_stocks, get_sector_stocks,
    get_stock_news, get_market_news, analyze_sentiment, get_ihsg_data,
    get_swing_setup,
)

# ── Load prompts dari txt files ───────────────────────────────────────────────
_PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts"

def _load_prompt(name: str) -> str:
    """Load prompt dari file txt. Fallback ke string kosong kalau file tidak ada."""
    path = _PROMPTS_DIR / f"{name}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return f"Kamu adalah ORIS {name.capitalize()} agent."

RESEARCHER_PROMPT = _load_prompt("researcher")
WRITER_PROMPT     = _load_prompt("writer")
MONITOR_PROMPT    = _load_prompt("portfolio_monitor")

# ── Researcher tools ──────────────────────────────────────────────────────────
_RESEARCHER_TOOLS = [
    get_stock_info, get_price_history, compare_stocks, get_sector_stocks,
    get_stock_news, get_market_news, analyze_sentiment, get_ihsg_data,
    get_swing_setup,
]


def make_researcher(model_name: str | None = None) -> Agent:
    """Buat ORIS Researcher agent dengan model tertentu."""
    return Agent(
        name="ORIS Researcher",
        instructions=RESEARCHER_PROMPT,
        model=get_researcher_model(model_name),
        model_settings=RESEARCHER_SETTINGS,
        tools=_RESEARCHER_TOOLS,
    )


def make_writer(model_name: str | None = None) -> Agent:
    """Buat ORIS Writer agent dengan model tertentu."""
    return Agent(
        name="ORIS Writer",
        instructions=WRITER_PROMPT,
        model=get_writer_model(model_name),
        model_settings=WRITER_SETTINGS,
        tools=[],
    )


def make_portfolio_monitor(model_name: str | None = None) -> Agent:
    """Buat ORIS Portfolio Monitor agent."""
    return Agent(
        name="ORIS Portfolio Monitor",
        instructions=MONITOR_PROMPT,
        model=get_monitor_model(model_name),
        model_settings=MONITOR_SETTINGS,
        tools=[get_price_history, get_stock_info],
    )


# ── Agent type registry ───────────────────────────────────────────────────────
_AGENT_FACTORIES = {
    "researcher":        make_researcher,
    "writer":            make_writer,
    "portfolio_monitor": make_portfolio_monitor,
}


def get_agent_factory(agent_type: str):
    """Return factory function untuk agent_type. Raise ValueError kalau tidak dikenal."""
    factory = _AGENT_FACTORIES.get(agent_type)
    if not factory:
        raise ValueError(
            f"Agent type '{agent_type}' tidak dikenal. "
            f"Pilihan: {list(_AGENT_FACTORIES.keys())}"
        )
    return factory
