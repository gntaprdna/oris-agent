"""ORIS — Portfolio Monitor Flow
Cek TP/SL posisi open tiap 30 menit selama market hours.
Dijadwalkan via scheduler/jobs.py.

Alerts:
- 🚨 SL HIT (harga ≤ SL)
- ✅ TP1/TP2 HIT (harga ≥ TP)
- ⚠️ Proximity warning: harga 80%+ menuju SL atau 90%+ menuju TP1
"""
import logging
from tools.portfolio import get_open_positions, calc_pnl

logger = logging.getLogger(__name__)


async def check_portfolio(user_id: str = "default") -> str | None:
    """
    Cek semua posisi open.
    Return: alert string kalau ada posisi hit TP/SL atau proximity warning,
            None kalau semua aman.
    """
    import yfinance as yf

    positions = get_open_positions(user_id)
    if not positions:
        return None

    hit_alerts      = []   # TP/SL sudah hit
    proximity_alerts = []   # Mendekati SL/TP

    for pos in positions:
        kode  = pos.get("kode", "")
        entry = float(pos.get("entry_price", 0))
        sl    = pos.get("sl")
        tp1   = pos.get("tp1")
        tp2   = pos.get("tp2")

        try:
            ticker = yf.Ticker(f"{kode}.JK")
            price  = ticker.fast_info.get("lastPrice") or \
                     ticker.history(period="1d")["Close"].iloc[-1]
            price  = float(price)
        except Exception as e:
            logger.warning(f"[monitor] Gagal fetch harga {kode}: {e}")
            continue

        # Hitung PnL + proximity warning
        pnl_data = calc_pnl(pos, price, user_id=user_id)
        pct      = pnl_data["pct_pnl"]
        net_pnl  = pnl_data["net_pnl"]
        warning  = pnl_data.get("warning")

        pnl_str = f"Rp {net_pnl:+,.0f} ({pct:+.1f}%)"

        # ── Hard hit alerts ────────────────────────────────────────────────
        if tp2 and price >= float(tp2):
            hit_alerts.append(
                f"🎯 *{kode}* — TP2 HIT!\n"
                f"   Harga: Rp {price:,.0f} | PnL Net: {pnl_str}"
            )
        elif tp1 and price >= float(tp1):
            hit_alerts.append(
                f"✅ *{kode}* — TP1 HIT!\n"
                f"   Harga: Rp {price:,.0f} | PnL Net: {pnl_str}"
            )
        elif sl and price <= float(sl):
            hit_alerts.append(
                f"🔴 *{kode}* — SL HIT!\n"
                f"   Harga: Rp {price:,.0f} | PnL Net: {pnl_str}"
            )
        # ── Proximity warning (bukan hit) ──────────────────────────────────
        elif warning:
            proximity_alerts.append(
                f"{warning}\n"
                f"   *{kode}* — Harga: Rp {price:,.0f} | PnL: {pnl_str}"
            )

    if not hit_alerts and not proximity_alerts:
        return None

    parts = ["⚡ *ORIS Portfolio Alert*\n"]

    if hit_alerts:
        parts.append("*─── TARGET TERCAPAI ───*")
        parts.extend(hit_alerts)

    if proximity_alerts:
        if hit_alerts:
            parts.append("")
        parts.append("*─── PROXIMITY WARNING ───*")
        parts.extend(proximity_alerts)

    return "\n".join(parts)
