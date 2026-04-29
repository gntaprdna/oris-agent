"""ORIS — Vector Store (future feature)
Placeholder untuk semantic search dengan pgvector.
Aktifkan setelah Supabase + pgvector extension disetup.
"""


def search_similar(query: str, table: str = "embeddings", limit: int = 5) -> list[dict]:
    """
    Semantic search menggunakan pgvector.
    Saat ini: stub yang return empty list.
    """
    return []


def upsert_embedding(text: str, metadata: dict, table: str = "embeddings") -> bool:
    """
    Simpan embedding ke vector store.
    Saat ini: stub yang return False.
    """
    return False
