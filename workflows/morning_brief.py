"""ORIS — Morning Brief Flow
Generate ringkasan pasar harian untuk dikirim ke Telegram.
Dijadwalkan via scheduler/jobs.py tiap pagi 07:00 WIB.
"""
import logging
from agent.core.executor import run_with_fallback

logger = logging.getLogger(__name__)

BRIEF_PROMPT = """
Buat morning brief pasar saham Indonesia untuk hari ini. Format:

🌅 *ORIS Morning Brief — [tanggal]*

📊 *IHSG Update*
[data + kondisi teknikal IHSG]

📰 *Headline Pagi*
[3-5 berita pasar terpenting]

🎯 *Watchlist Hari Ini*
[2-3 saham yang perlu diperhatikan + alasan singkat]

⚠️ *Risk & Sentimen*
[sentimen pasar + potensi risiko hari ini]

---
_ORIS Morning Brief · Bukan rekomendasi investasi resmi_

Gunakan get_ihsg_data() dan get_market_news() untuk data real-time.
"""


async def run_morning_brief() -> str:
    """
    Generate morning brief.
    Return: teks brief yang siap dikirim ke Telegram.
    """
    logger.info("[morning_brief] Generating morning brief...")
    try:
        res = await run_with_fallback(BRIEF_PROMPT, agent_type="researcher")
        logger.info("[morning_brief] Done.")
        return res.final_output
    except Exception as e:
        logger.error(f"[morning_brief] Error: {e}")
        return f"⚠️ Gagal generate morning brief: {e}"
