"""ORIS — Orion Insight v2 | Entry Point
Jalankan lokal: python main.py
"""
import sys
import logging
from pathlib import Path

# Pastikan root dir ada di sys.path
ROOT = Path(__file__).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

logging.basicConfig(
    format="%(asctime)s [ORIS] %(levelname)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    import os
    mode = os.getenv("ORIS_MODE", "bot").lower()

    if mode == "bot":
        logger.info("Starting ORIS in bot mode...")
        # Import di sini agar sys.path sudah benar
        from bot.bot import main as run_bot
        run_bot()

    elif mode == "cli":
        logger.info("Starting ORIS in CLI mode...")
        import asyncio
        from rich.console import Console
        from rich.prompt import Prompt
        from rich.panel import Panel
        from rich.markdown import Markdown
        from agent.core.executor import run_with_fallback

        console = Console()
        console.print(Panel("[bold cyan]ORIS v2 — CLI Mode[/bold cyan]", border_style="cyan"))

        async def cli_loop():
            while True:
                q = Prompt.ask("[green]Query[/green] (q=quit)").strip()
                if q.lower() == "q":
                    break
                res = await run_with_fallback(q, agent_type="researcher")
                console.print(Markdown(res.final_output))

        asyncio.run(cli_loop())

    else:
        logger.error(f"Mode tidak dikenal: {mode}. Set ORIS_MODE=bot atau ORIS_MODE=cli")
        sys.exit(1)
