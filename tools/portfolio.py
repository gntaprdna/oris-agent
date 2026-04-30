"""ORIS Tools — Portfolio CRUD + Analytics (Supabase).

Fitur:
- CRUD posisi (save/close/update)
- calc_pnl: PnL dengan fee broker IDX (buy 0.15%, sell 0.25%)
- Equity summary: modal, floating PnL, cash tersedia
- SL/TP proximity warning (80% ke SL, 90% ke TP)
- Hold duration
- User prefs (modal, fee rates)
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from config.settings import USE_SUPABASE, SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

# ── IDX default broker fee ────────────────────────────────────────────────────
DEFAULT_BUY_FEE_PCT  = 0.15   # %
DEFAULT_SELL_FEE_PCT = 0.25   # %
DEFAULT_MODAL        = 10_000_000   # Rp 10 juta default

# ── Supabase client (lazy) ────────────────────────────────────────────────────
_supabase = None

def _get_client():
    global _supabase
    if _supabase is None and USE_SUPABASE:
        try:
            from supabase import create_client
            _supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
        except ImportError:
            logger.warning("Package 'supabase' tidak terinstall.")
        except Exception as e:
            logger.warning(f"Gagal koneksi Supabase: {e}")
    return _supabase


# ── In-memory fallback ────────────────────────────────────────────────────────
_in_memory: list[dict] = []
_in_memory_prefs: dict[str, dict] = {}   # {user_id: {key: value}}


# ═════════════════════════════════════════════════════════════════════════════
# USER PREFS
# ═════════════════════════════════════════════════════════════════════════════

def get_user_pref(user_id: str, key: str, default=None):
    """Ambil preferensi user dari Supabase / in-memory."""
    client = _get_client()
    if client:
        try:
            result = (
                client.table("user_prefs")
                .select("value")
                .eq("user_id", user_id)
                .eq("key", key)
                .execute()
            )
            if result.data:
                return result.data[0]["value"]
        except Exception as e:
            logger.error(f"get_user_pref error: {e}")
    return _in_memory_prefs.get(user_id, {}).get(key, default)


def set_user_pref(user_id: str, key: str, value: str) -> bool:
    """Simpan preferensi user ke Supabase / in-memory."""
    client = _get_client()
    if client:
        try:
            client.table("user_prefs").upsert(
                {"user_id": user_id, "key": key, "value": str(value)}
            ).execute()
            return True
        except Exception as e:
            logger.error(f"set_user_pref error: {e}")
    if user_id not in _in_memory_prefs:
        _in_memory_prefs[user_id] = {}
    _in_memory_prefs[user_id][key] = str(value)
    return True


def get_fee_rates(user_id: str) -> tuple[float, float]:
    """Return (buy_fee_pct, sell_fee_pct) dari prefs user atau default IDX."""
    buy  = float(get_user_pref(user_id, "buy_fee",  DEFAULT_BUY_FEE_PCT)  or DEFAULT_BUY_FEE_PCT)
    sell = float(get_user_pref(user_id, "sell_fee", DEFAULT_SELL_FEE_PCT) or DEFAULT_SELL_FEE_PCT)
    return buy, sell


def get_modal(user_id: str) -> float:
    """Return modal awal user (default Rp 10 juta)."""
    return float(get_user_pref(user_id, "modal", DEFAULT_MODAL) or DEFAULT_MODAL)


# ═════════════════════════════════════════════════════════════════════════════
# P&L CALCULATOR
# ═════════════════════════════════════════════════════════════════════════════

def calc_pnl(pos: dict, current_price: float,
             buy_fee_pct: float = None, sell_fee_pct: float = None,
             user_id: str = "default") -> dict:
    """
    Hitung P&L satu posisi dengan fee broker IDX.

    Returns dict:
        gross_pnl  : PnL sebelum fee
        net_pnl    : PnL setelah fee (=realized_pnl)
        buy_fee    : fee beli
        sell_fee   : fee jual (estimasi pakai current_price kalau open)
        total_fee  : total biaya
        pct_pnl    : net PnL dalam %
        warning    : SL/TP proximity alert string atau None
        hold_days  : jumlah hari hold (None kalau posisi open)
    """
    entry = float(pos.get("entry_price", 0))
    qty   = int(pos.get("quantity", 1))

    # Fee rates
    if buy_fee_pct is None or sell_fee_pct is None:
        _buy, _sell = get_fee_rates(user_id)
        if buy_fee_pct  is None: buy_fee_pct  = _buy
        if sell_fee_pct is None: sell_fee_pct = _sell

    # Untuk posisi closed, pakai exit_price dari DB kalau ada
    if pos.get("status") != "open" and pos.get("exit_price"):
        price = float(pos["exit_price"])
    else:
        price = float(current_price)

    # Fee rupiah
    buy_fee_rp  = entry * qty * buy_fee_pct  / 100
    sell_fee_rp = price * qty * sell_fee_pct / 100
    total_fee   = buy_fee_rp + sell_fee_rp

    gross_pnl = (price - entry) * qty
    net_pnl   = gross_pnl - total_fee
    modal_pos = entry * qty  # modal untuk posisi ini
    pct_pnl   = (net_pnl / modal_pos * 100) if modal_pos else 0

    # ── SL/TP Proximity Warning ──────────────────────────────────────────────
    sl  = pos.get("sl")
    tp1 = pos.get("tp1")
    warning = None

    if pos.get("status") == "open":
        if sl and float(sl) < entry:
            sl_range = entry - float(sl)
            if sl_range > 0:
                fraction = (entry - price) / sl_range
                if   fraction >= 1.0: warning = "🚨 Harga sudah tembus SL!"
                elif fraction >= 0.8: warning = f"⚠️ Mendekati SL ({fraction*100:.0f}%)"

        if tp1 and float(tp1) > entry and warning is None:
            tp_range = float(tp1) - entry
            if tp_range > 0:
                fraction = (price - entry) / tp_range
                if   fraction >= 1.0: warning = "🎯 Harga sudah tembus TP1!"
                elif fraction >= 0.9: warning = f"🎯 Hampir TP1 ({fraction*100:.0f}%)"

    # ── Hold Duration ────────────────────────────────────────────────────────
    hold_days = None
    if pos.get("status") != "open":
        try:
            created = pos.get("created_at") or pos.get("date_open")
            closed  = pos.get("closed_at")  or pos.get("date_close")
            if created and closed:
                d_open  = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
                d_close = datetime.fromisoformat(str(closed).replace("Z", "+00:00"))
                hold_days = max(0, (d_close - d_open).days)
        except Exception:
            pass

    return {
        "id":          pos.get("id"),
        "kode":        pos.get("kode", ""),
        "entry":       entry,
        "current":     price,
        "quantity":    qty,
        "gross_pnl":   round(gross_pnl),
        "net_pnl":     round(net_pnl),
        "buy_fee":     round(buy_fee_rp),
        "sell_fee":    round(sell_fee_rp),
        "total_fee":   round(total_fee),
        "pct_pnl":     round(pct_pnl, 2),
        "modal_pos":   round(modal_pos),
        "sl":          sl,
        "tp1":         tp1,
        "tp2":         pos.get("tp2"),
        "warning":     warning,
        "status":      pos.get("status"),
        "hold_days":   hold_days,
    }


# ═════════════════════════════════════════════════════════════════════════════
# EQUITY SUMMARY
# ═════════════════════════════════════════════════════════════════════════════

def get_equity_summary(user_id: str = "default",
                       price_map: dict = None) -> dict:
    """
    Hitung equity, cash, floating & realized PnL.

    price_map: {kode: price} — opsional, kalau None di-skip (tampil tanpa floating)
    Returns:
        modal, equity, cash, floating_pnl, realized_pnl,
        committed (modal terikat di posisi open),
        equity_pct, cash_pct, open_pct
    """
    modal        = get_modal(user_id)
    all_pos      = get_portfolio(user_id)
    open_pos     = [p for p in all_pos if p.get("status") == "open"]
    closed_pos   = [p for p in all_pos if p.get("status") != "open"]

    # Realized PnL dari posisi closed (pakai nilai yang sudah tersimpan)
    realized_pnl = sum(float(p.get("realized_pnl") or 0) for p in closed_pos)

    # Floating PnL dari posisi open (kalau harga tersedia)
    floating_pnl = 0.0
    committed    = 0.0
    for p in open_pos:
        entry = float(p.get("entry_price", 0))
        qty   = int(p.get("quantity", 1))
        committed += entry * qty
        if price_map:
            kode  = p.get("kode", "")
            price = price_map.get(kode, entry)
            pnl   = calc_pnl(p, price, user_id=user_id)
            floating_pnl += pnl["net_pnl"]

    equity     = modal + realized_pnl + floating_pnl
    cash       = modal + realized_pnl - committed
    equity_pct = ((equity - modal) / modal * 100) if modal else 0

    base       = modal + realized_pnl if (modal + realized_pnl) > 0 else 1
    cash_pct   = max(0, cash / base * 100)
    open_pct   = min(100, committed / base * 100)

    return {
        "modal":        modal,
        "equity":       round(equity),
        "cash":         round(cash),
        "committed":    round(committed),
        "floating_pnl": round(floating_pnl),
        "realized_pnl": round(realized_pnl),
        "equity_pct":   round(equity_pct, 2),
        "cash_pct":     round(cash_pct, 1),
        "open_pct":     round(open_pct, 1),
        "n_open":       len(open_pos),
        "n_closed":     len(closed_pos),
    }


# ═════════════════════════════════════════════════════════════════════════════
# PORTFOLIO CRUD
# ═════════════════════════════════════════════════════════════════════════════

def get_portfolio(user_id: str = "default") -> list[dict]:
    """Ambil semua posisi (open + closed) dari Supabase."""
    client = _get_client()
    if client:
        try:
            result = (
                client.table("portfolio")
                .select("*")
                .eq("user_id", user_id)
                .order("created_at", desc=True)
                .execute()
            )
            return result.data or []
        except Exception as e:
            logger.error(f"get_portfolio error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id]


def get_open_positions(user_id: str = "default") -> list[dict]:
    """Ambil posisi open saja."""
    client = _get_client()
    if client:
        try:
            result = (
                client.table("portfolio")
                .select("*")
                .eq("user_id", user_id)
                .eq("status", "open")
                .order("created_at", desc=True)
                .execute()
            )
            return result.data or []
        except Exception as e:
            logger.error(f"get_open_positions error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id and v.get("status") == "open"]


def get_trade_history(user_id: str = "default") -> list[dict]:
    """Ambil posisi yang sudah closed/tp_hit/sl_hit."""
    client = _get_client()
    if client:
        try:
            result = (
                client.table("portfolio")
                .select("*")
                .eq("user_id", user_id)
                .neq("status", "open")
                .order("closed_at", desc=True)
                .execute()
            )
            return result.data or []
        except Exception as e:
            logger.error(f"get_trade_history error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id and v.get("status") != "open"]


def save_position(
    kode: str, entry_price: float, quantity: int,
    sl: float, tp1: float, tp2: Optional[float] = None,
    notes: Optional[str] = None, user_id: str = "default",
) -> bool:
    """Simpan posisi baru ke portfolio."""
    data = {
        "user_id": user_id, "kode": kode.upper(),
        "entry_price": entry_price, "quantity": quantity,
        "sl": sl, "tp1": tp1, "tp2": tp2,
        "notes": notes, "status": "open",
    }
    client = _get_client()
    if client:
        try:
            client.table("portfolio").insert(data).execute()
            return True
        except Exception as e:
            logger.error(f"save_position error: {e}")
    _in_memory.append(data)
    return True


def close_position(
    kode: str, exit_price: float,
    status: str = "closed", user_id: str = "default",
) -> Optional[dict]:
    """
    Tutup posisi dan catat exit_price + realized PnL (net setelah fee).
    Return dict posisi yang ditutup, atau None kalau tidak ditemukan.
    """
    now       = datetime.now(timezone.utc).isoformat()
    client    = _get_client()
    buy_f, sell_f = get_fee_rates(user_id)

    if client:
        try:
            existing = (
                client.table("portfolio")
                .select("*")
                .eq("user_id", user_id)
                .eq("kode", kode.upper())
                .eq("status", "open")
                .execute()
            )
            if not existing.data:
                return None

            pos   = existing.data[0]
            pnl_d = calc_pnl(pos, exit_price, buy_f, sell_f, user_id)

            update_data = {
                "status":       status,
                "exit_price":   exit_price,
                "realized_pnl": pnl_d["net_pnl"],
                "closed_at":    now,
            }
            client.table("portfolio").update(update_data).eq("id", pos["id"]).execute()
            return {**pos, **update_data, "_pnl": pnl_d}

        except Exception as e:
            logger.error(f"close_position error: {e}")
            return None

    # In-memory fallback
    for item in _in_memory:
        if (item.get("user_id") == user_id and
                item.get("kode") == kode.upper() and
                item.get("status") == "open"):
            pnl_d = calc_pnl(item, exit_price, buy_f, sell_f, user_id)
            item.update({
                "status": status, "exit_price": exit_price,
                "realized_pnl": pnl_d["net_pnl"], "closed_at": now,
            })
            return {**item, "_pnl": pnl_d}
    return None


def update_position(kode: str, status: str, user_id: str = "default") -> bool:
    """Update status posisi tanpa exit price (legacy compat)."""
    client = _get_client()
    if client:
        try:
            client.table("portfolio").update({"status": status}).eq(
                "kode", kode.upper()
            ).eq("user_id", user_id).eq("status", "open").execute()
            return True
        except Exception as e:
            logger.error(f"update_position error: {e}")
    for item in _in_memory:
        if item.get("user_id") == user_id and item.get("kode") == kode.upper():
            item["status"] = status
    return True


def get_portfolio_summary(user_id: str = "default") -> str:
    """Format portfolio sebagai string untuk Telegram (legacy compat)."""
    positions = get_open_positions(user_id)
    if not positions:
        return "📭 Portfolio kosong."
    lines = ["📊 *Portfolio Aktif*\n"]
    for p in positions:
        lines.append(
            f"• *{p['kode']}* — Entry: Rp {p['entry_price']:,.0f} | "
            f"SL: Rp {p['sl']:,.0f} | TP1: Rp {p['tp1']:,.0f}"
        )
    return "\n".join(lines)
