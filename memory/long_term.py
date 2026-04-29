"""ORIS — Long-Term Memory (Supabase)
Graceful stub — tidak error kalau Supabase belum dikonfigurasi.
"""
import logging
from config.settings import USE_SUPABASE, SUPABASE_URL, SUPABASE_KEY

logger    = logging.getLogger(__name__)
_supabase = None


def _get_client():
    global _supabase
    if _supabase is None and USE_SUPABASE:
        try:
            from supabase import create_client
            _supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
        except ImportError:
            logger.warning("Package 'supabase' tidak terinstall. Long-term memory nonaktif.")
        except Exception as e:
            logger.warning(f"Supabase koneksi gagal: {e}")
    return _supabase


def save(table: str, data: dict) -> bool:
    """Insert row ke Supabase table. Return True kalau berhasil."""
    client = _get_client()
    if not client:
        return False
    try:
        client.table(table).insert(data).execute()
        return True
    except Exception as e:
        logger.error(f"Supabase save({table}) error: {e}")
        return False


def fetch(table: str, filters: dict | None = None) -> list[dict]:
    """Fetch rows dari Supabase table dengan optional filter."""
    client = _get_client()
    if not client:
        return []
    try:
        q = client.table(table).select("*")
        if filters:
            for col, val in filters.items():
                q = q.eq(col, val)
        return q.execute().data or []
    except Exception as e:
        logger.error(f"Supabase fetch({table}) error: {e}")
        return []


def update(table: str, filters: dict, data: dict) -> bool:
    """Update rows di Supabase."""
    client = _get_client()
    if not client:
        return False
    try:
        q = client.table(table).update(data)
        for col, val in filters.items():
            q = q.eq(col, val)
        q.execute()
        return True
    except Exception as e:
        logger.error(f"Supabase update({table}) error: {e}")
        return False
