"""ORIS — Analisa Flow
Researcher → Writer pipeline. Dipakai oleh bot commands dan API.
"""
import logging
from agent.core.executor import run_with_fallback

logger = logging.getLogger(__name__)


async def run_analisa(kode: str) -> tuple[str, str]:
    """
    Jalankan full analisa: Researcher → Writer.

    Returns:
        (researcher_output, writer_output) — keduanya string
    """
    logger.info(f"[analisa_flow] Start: {kode}")

    res = await run_with_fallback(
        f"Analisa lengkap fundamental + teknikal untuk saham {kode.upper()}. "
        "Gunakan semua tools yang tersedia.",
        agent_type="researcher",
    )
    researcher_out = res.final_output
    logger.info(f"[analisa_flow] Researcher done: {kode}")

    report = await run_with_fallback(
        f"Tulis laporan analisa saham profesional berdasarkan data riset ini:\n\n{researcher_out}",
        agent_type="writer",
    )
    writer_out = report.final_output
    logger.info(f"[analisa_flow] Writer done: {kode}")

    return researcher_out, writer_out


async def run_quick_research(query: str) -> str:
    """
    Riset cepat — hanya Researcher, tanpa Writer.
    Untuk /riset, /banding, /sektor.
    """
    logger.info(f"[analisa_flow] Quick research: {query[:50]}")
    res = await run_with_fallback(query, agent_type="researcher")
    return res.final_output
