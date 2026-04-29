"""ORIS — Portfolio Monitor Flow
Cek TP/SL posisi open tiap 30 menit selama market hours.
Dijadwalkan via scheduler/jobs.py.
"""
import logging
from tools.portfolio import get_portfolio, get_portfolio_summary

logger = logging.getLogger(__name__)


async def check_portfolio(user_id: str = "default") -> str | None:
    """
    Cek semua posisi open.
    Return: alert string kalau ada posisi hit TP/SL, None kalau semua aman.
    """
    import yfinance as yf

    positions = get_portfolio(user_id)
    open_pos  = [p for p in positions if p.get("status") == "open"]

    if not open_pos:
        return None

    alerts = []
    for pos in open_pos:
        kode  = pos.get("kode", "")
        entry = pos.get("entry_price", 0)
        sl    = pos.get("sl", 0)
        tp1   = pos.get("tp1", 0)
        tp2   = pos.get("tp2")

        try:
            ticker = yf.Ticker(f"{kode}.JK")
            price  = ticker.fast_info.get("lastPrice", 0) or ticker.history(period="1d")["Close"].iloc[-1]
        except Exception as e:
            logger.warning(f"[monitor] Gagal fetch harga {kode}: {e}")
            continue

        pct = ((price - entry) / entry) * 100 if entry else 0

        if sl and price <= sl:
            alerts.append(f"🔴 *{kode}* — SL HIT! Harga: Rp {price:,.0f} ({pct:+.1f}%)")
        elif tp1 and price >= tp1:
            alerts.append(f"✅ *{kode}* — TP1 HIT! Harga: Rp {price:,.0f} ({pct:+.1f}%)")
        elif tp2 and price >= tp2:
            alerts.append(f"🎯 *{kode}* — TP2 HIT! Harga: Rp {price:,.0f} ({pct:+.1f}%)")

    if alerts:
        header = "⚡ *ORIS Portfolio Alert*\n"
        return header + "\n".join(alerts)

    return None  # Semua posisi aman, tidak perlu kirim alert
