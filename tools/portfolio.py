"""ORIS Tools — Portfolio CRUD (Supabase).
Saat ini: graceful stub — tidak error kalau Supabase belum disetup.
Aktifkan USE_SUPABASE=True di config/settings.py setelah Supabase siap.
"""
import logging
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
_in_memory_portfolio: dict[str, dict] = {}


def get_portfolio(user_id: str = "default") -> list[dict]:
    """
    Ambil daftar posisi portfolio user dari Supabase.
    Fallback ke in-memory kalau Supabase tidak tersedia.
    """
    client = _get_client()
    if client:
        try:
            result = client.table("portfolio").select("*").eq("user_id", user_id).execute()
            return result.data or []
        except Exception as e:
            logger.error(f"Supabase get_portfolio error: {e}")

    # In-memory fallback
    return [v for v in _in_memory_portfolio.values() if v.get("user_id") == user_id]


def save_position(
    kode: str,
    entry_price: float,
    quantity: int,
    sl: float,
    tp1: float,
    tp2: Optional[float] = None,
    user_id: str = "default",
) -> bool:
    """
    Simpan posisi baru ke portfolio.
    Return True kalau berhasil.
    """
    data = {
        "user_id":     user_id,
        "kode":        kode.upper(),
        "entry_price": entry_price,
        "quantity":    quantity,
        "sl":          sl,
        "tp1":         tp1,
        "tp2":         tp2,
        "status":      "open",
    }

    client = _get_client()
    if client:
        try:
            client.table("portfolio").insert(data).execute()
            return True
        except Exception as e:
            logger.error(f"Supabase save_position error: {e}")

    # In-memory fallback
    _in_memory_portfolio[f"{user_id}_{kode}"] = data
    return True


def update_position(kode: str, status: str, user_id: str = "default") -> bool:
    """
    Update status posisi (open → tp_hit | sl_hit | closed).
    """
    client = _get_client()
    if client:
        try:
            client.table("portfolio").update({"status": status}).eq("kode", kode.upper()).eq("user_id", user_id).execute()
            return True
        except Exception as e:
            logger.error(f"Supabase update_position error: {e}")

    # In-memory fallback
    key = f"{user_id}_{kode}"
    if key in _in_memory_portfolio:
        _in_memory_portfolio[key]["status"] = status
    return True


def get_portfolio_summary(user_id: str = "default") -> str:
    """Format portfolio sebagai string untuk Telegram."""
    positions = get_portfolio(user_id)
    if not positions:
        return "📭 Portfolio kosong. Belum ada posisi yang tersimpan."

    lines = ["📊 *Portfolio Aktif*\n"]
    for p in positions:
        if p.get("status") != "open":
            continue
        lines.append(
            f"• *{p['kode']}* — Entry: Rp {p['entry_price']:,.0f} | "
            f"SL: Rp {p['sl']:,.0f} | TP1: Rp {p['tp1']:,.0f}"
        )
    return "\n".join(lines) if len(lines) > 1 else "📭 Tidak ada posisi open saat ini."
