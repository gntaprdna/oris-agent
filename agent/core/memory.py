"""ORIS — Memory Context Injection
Interface antara agent dan memory layer.
"""
import logging
from memory.short_term import ShortTermMemory

logger  = logging.getLogger(__name__)
_st_mem = ShortTermMemory()


def inject_context(base_prompt: str, session_id: str = "default") -> str:
    """
    Inject context dari short-term memory ke prompt.
    Return prompt yang sudah diperkaya dengan context session.
    """
    ctx = _st_mem.get_all(session_id)
    if not ctx:
        return base_prompt

    context_str = "\n".join(f"- {k}: {v}" for k, v in ctx.items())
    return f"[Context Sesi]\n{context_str}\n\n{base_prompt}"


def save_context(key: str, value: str, session_id: str = "default") -> None:
    """Simpan key-value ke short-term memory untuk session ini."""
    _st_mem.set(session_id, key, value)


def clear_context(session_id: str = "default") -> None:
    """Hapus semua context untuk session."""
    _st_mem.clear(session_id)
