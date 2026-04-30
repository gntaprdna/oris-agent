"""ORIS Tools — Portfolio CRUD (Supabase).
Saat ini: graceful stub — tidak error kalau Supabase belum disetup.
Aktifkan USE_SUPABASE=True di config/settings.py setelah Supabase siap.
"""
import logging
from datetime import datetime, timezone
from typing import Optional
from config.settings import USE_SUPABASE, SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

# ── Supabase client (lazy init) ───────────────────────────────────────────────
_supabase = None

def _get_client():
    global _supabase
    if _supabase is None and USE_SUPABASE:
        try:
            from supabase import create_client
            _supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
        except ImportError:
            logger.warning("Package 'supabase' tidak terinstall. Portfolio storage nonaktif.")
        except Exception as e:
            logger.warning(f"Gagal koneksi Supabase: {e}")
    return _supabase


# ── In-memory fallback ────────────────────────────────────────────────────────
_in_memory: list[dict] = []


def get_portfolio(user_id: str = "default") -> list[dict]:
    """Ambil semua posisi (open maupun closed) dari Supabase."""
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
            logger.error(f"Supabase get_portfolio error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id]


def get_open_positions(user_id: str = "default") -> list[dict]:
    """Ambil hanya posisi open."""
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
            logger.error(f"Supabase get_open_positions error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id and v.get("status") == "open"]


def get_trade_history(user_id: str = "default") -> list[dict]:
    """Ambil semua posisi yang sudah closed/tp_hit/sl_hit."""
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
            logger.error(f"Supabase get_trade_history error: {e}")
    return [v for v in _in_memory if v.get("user_id") == user_id and v.get("status") != "open"]


def save_position(
    kode: str,
    entry_price: float,
    quantity: int,
    sl: float,
    tp1: float,
    tp2: Optional[float] = None,
    notes: Optional[str] = None,
    user_id: str = "default",
) -> bool:
    """Simpan posisi baru ke portfolio. Return True kalau berhasil."""
    data = {
        "user_id":     user_id,
        "kode":        kode.upper(),
        "entry_price": entry_price,
        "quantity":    quantity,
        "sl":          sl,
        "tp1":         tp1,
        "tp2":         tp2,
        "notes":       notes,
        "status":      "open",
    }
    client = _get_client()
    if client:
        try:
            client.table("portfolio").insert(data).execute()
            return True
        except Exception as e:
            logger.error(f"Supabase save_position error: {e}")
    _in_memory.append(data)
    return True


def close_position(
    kode: str,
    exit_price: float,
    status: str = "closed",   # closed | tp_hit | sl_hit
    user_id: str = "default",
) -> Optional[dict]:
    """
    Tutup posisi dan catat exit_price + realized_pnl.
    Return data posisi yang ditutup, atau None kalau tidak ditemukan.
    """
    now = datetime.now(timezone.utc).isoformat()
    client = _get_client()

    if client:
        try:
            # Ambil posisi open dulu untuk hitung PnL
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
            qty   = pos.get("quantity", 1)
            entry = pos.get("entry_price", 0)
            pnl   = (exit_price - entry) * qty

            update_data = {
                "status":       status,
                "exit_price":   exit_price,
                "realized_pnl": round(pnl, 2),
                "closed_at":    now,
            }
            client.table("portfolio").update(update_data).eq("id", pos["id"]).execute()
            return {**pos, **update_data}

        except Exception as e:
            logger.error(f"Supabase close_position error: {e}")
            return None

    # In-memory fallback
    for item in _in_memory:
        if item.get("user_id") == user_id and item.get("kode") == kode.upper() and item.get("status") == "open":
            entry = item.get("entry_price", 0)
            qty   = item.get("quantity", 1)
            item.update({
                "status":       status,
                "exit_price":   exit_price,
                "realized_pnl": round((exit_price - entry) * qty, 2),
                "closed_at":    now,
            })
            return item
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
            logger.error(f"Supabase update_position error: {e}")
    for item in _in_memory:
        if item.get("user_id") == user_id and item.get("kode") == kode.upper():
            item["status"] = status
    return True


def get_portfolio_summary(user_id: str = "default") -> str:
    """Format portfolio sebagai string untuk Telegram."""
    positions = get_open_positions(user_id)
    if not positions:
        return "📭 Portfolio kosong. Belum ada posisi yang tersimpan."
    lines = ["📊 *Portfolio Aktif*\n"]
    for p in positions:
        lines.append(
            f"• *{p['kode']}* — Entry: Rp {p['entry_price']:,.0f} | "
            f"SL: Rp {p['sl']:,.0f} | TP1: Rp {p['tp1']:,.0f}"
        )
    return "\n".join(lines)
