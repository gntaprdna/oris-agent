"""ORIS — APScheduler Jobs
Cron jobs untuk morning brief dan portfolio monitor.
Dijalankan dari main.py.
"""
import asyncio
import logging
import os
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None

# Telegram chat ID untuk notifikasi (set di .env)
NOTIFY_CHAT_ID = os.getenv("TELEGRAM_NOTIFY_CHAT_ID", "")


async def _job_morning_brief():
    """Job: kirim morning brief ke Telegram setiap pagi 07:00 WIB."""
    from workflows.morning_brief import run_morning_brief
    logger.info("[scheduler] Running morning brief...")
    try:
        text = await run_morning_brief()
        await _send_notification(text)
    except Exception as e:
        logger.error(f"[scheduler] Morning brief error: {e}")


async def _job_monitor_portfolio():
    """Job: cek TP/SL portfolio setiap 30 menit selama market hours."""
    from workflows.monitor_flow import check_portfolio
    logger.info("[scheduler] Checking portfolio...")
    try:
        alert = await check_portfolio()
        if alert:
            await _send_notification(alert)
    except Exception as e:
        logger.error(f"[scheduler] Portfolio monitor error: {e}")


async def _send_notification(text: str):
    """Kirim notifikasi ke Telegram chat."""
    if not NOTIFY_CHAT_ID:
        logger.info("[scheduler] TELEGRAM_NOTIFY_CHAT_ID tidak diset, skip notifikasi.")
        return

    try:
        import re
        from telegram import Bot
        token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        if not token:
            return

        bot   = Bot(token=token)
        clean = re.sub(r'\*{1,3}(.*?)\*{1,3}', r'\1', text)
        clean = re.sub(r'_{1,2}(.*?)_{1,2}', r'\1', clean)

        # Split kalau terlalu panjang
        limit = 4000
        for chunk in [clean[i:i+limit] for i in range(0, len(clean), limit)]:
            await bot.send_message(chat_id=NOTIFY_CHAT_ID, text=chunk)

    except Exception as e:
        logger.error(f"[scheduler] Gagal kirim notifikasi: {e}")


def start_scheduler() -> AsyncIOScheduler:
    """
    Inisialisasi dan start APScheduler.
    Return scheduler instance (untuk bisa stop dari main.py).
    """
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone="Asia/Jakarta")

    # Morning brief: tiap hari 07:00 WIB
    _scheduler.add_job(
        _job_morning_brief,
        CronTrigger(hour=7, minute=0, timezone="Asia/Jakarta"),
        id="morning_brief",
        name="Morning Brief",
        replace_existing=True,
    )

    # Portfolio monitor: tiap 30 menit, market hours 09:00–16:00 WIB hari kerja
    _scheduler.add_job(
        _job_monitor_portfolio,
        CronTrigger(
            day_of_week="mon-fri",
            hour="9-16",
            minute="0,30",
            timezone="Asia/Jakarta",
        ),
        id="portfolio_monitor",
        name="Portfolio Monitor",
        replace_existing=True,
    )

    _scheduler.start()
    logger.info("[scheduler] APScheduler started — jobs: morning_brief, portfolio_monitor")
    return _scheduler


def stop_scheduler():
    """Stop scheduler dengan graceful shutdown."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("[scheduler] APScheduler stopped.")
