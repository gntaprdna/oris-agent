"""ORIS — Short-Term Memory (in-memory, per session)"""
from collections import defaultdict


class ShortTermMemory:
    """
    Simple in-memory key-value store per session.
    Thread-safe untuk single process (bot polling).
    """

    def __init__(self):
        self._store: dict[str, dict] = defaultdict(dict)

    def set(self, session_id: str, key: str, value) -> None:
        self._store[session_id][key] = value

    def get(self, session_id: str, key: str, default=None):
        return self._store[session_id].get(key, default)

    def get_all(self, session_id: str) -> dict:
        return dict(self._store[session_id])

    def clear(self, session_id: str) -> None:
        self._store[session_id].clear()

    def delete(self, session_id: str, key: str) -> None:
        self._store[session_id].pop(key, None)
