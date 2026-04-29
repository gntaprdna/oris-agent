"""ORIS — Intent Planner
Route user query ke tipe agent yang tepat tanpa LLM call (keyword matching).
Intent: analisa | portfolio | brief | chat
"""

# ── Keyword maps ──────────────────────────────────────────────────────────────
_ANALISA_KW = [
    "analisa", "analisis", "laporan", "review", "riset", "fundamental",
    "teknikal", "valuasi", "bandingkan", "banding", "sektor", "swing",
    "sinyal", "setup", "entry", "target", "stop loss", "tp", "sl",
    "layak", "rekomendasi", "beli", "jual", "cek",
]

_PORTFOLIO_KW = [
    "portfolio", "posisi", "hold", "open position", "pnl",
    "profit loss", "monitor", "pantau posisi",
]

_BRIEF_KW = [
    "morning brief", "brief", "ringkasan pasar", "market update",
    "kondisi pasar", "pasar hari ini", "ihsg hari ini",
    "top mover", "top gainer", "top loser",
]


def route_intent(query: str) -> str:
    """
    Klasifikasi intent dari query user.

    Returns:
        "analisa"   — butuh Researcher + optional Writer
        "portfolio" — cek portfolio / posisi
        "brief"     — morning brief / ringkasan pasar
        "chat"      — general chat, routing ke Researcher tanpa Writer
    """
    q = query.lower()

    if any(kw in q for kw in _PORTFOLIO_KW):
        return "portfolio"

    if any(kw in q for kw in _BRIEF_KW):
        return "brief"

    if any(kw in q for kw in _ANALISA_KW):
        return "analisa"

    return "chat"


def needs_writer(query: str) -> bool:
    """
    True kalau query kemungkinan butuh laporan terformat dari Writer.
    Dipakai di cmd_chat untuk trigger Writer setelah Researcher.
    """
    return route_intent(query) == "analisa"
