"""ORIS Tools — Web search (DuckDuckGo, stub).
Aktifkan dengan install: pip install duckduckgo-search
"""
import logging
from agents import function_tool

logger = logging.getLogger(__name__)


@function_tool
def web_search(query: str) -> str:
    """
    Cari informasi terbaru di web menggunakan DuckDuckGo.
    Gunakan untuk mendapat berita atau data yang tidak ada di tools lain.
    Contoh: web_search('BBCA quarterly report 2025')
    """
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
        if not results:
            return f"Tidak ada hasil untuk: {query}"
        lines = [f"=== WEB SEARCH: {query} ==="]
        for i, r in enumerate(results, 1):
            lines.append(f"\n[{i}] {r.get('title', '')}")
            lines.append(f"    {r.get('body', '')[:200]}...")
            lines.append(f"    🔗 {r.get('href', '')}")
        return "\n".join(lines)
    except ImportError:
        return (
            "Web search tidak tersedia. "
            "Install dengan: pip install duckduckgo-search"
        )
    except Exception as e:
        return f"Gagal melakukan web search: {e}"
