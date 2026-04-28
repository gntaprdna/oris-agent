"""ORIS News Tool — fetch berita saham dari yfinance + Google News RSS."""

import re
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from agents import function_tool
import yfinance as yf


def _clean(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


@function_tool
def get_stock_news(kode_saham: str, max_berita: int = 8) -> str:
    """
    Ambil berita terbaru terkait saham IDX dari Yahoo Finance.
    Contoh: get_stock_news('PTRO') atau get_stock_news('BBCA')
    """
    try:
        ticker = kode_saham.upper().strip()
        if not ticker.endswith(".JK"):
            ticker += ".JK"

        news_list = yf.Ticker(ticker).news or []
        if not news_list:
            return f"Tidak ada berita terbaru untuk {kode_saham.upper()} di Yahoo Finance."

        result = f"=== BERITA TERBARU: {kode_saham.upper()} ===\n"
        for i, item in enumerate(news_list[:max_berita], 1):
            content = item.get("content", {})
            title   = _clean(content.get("title", item.get("title", "No title")))
            summary = _clean(content.get("summary", ""))[:300]
            source  = content.get("provider", {}).get("displayName", "Unknown")
            pub     = content.get("pubDate", "")[:10]

            result += f"\n[{i}] {title}\n"
            result += f"    📰 {source} | 📅 {pub}\n"
            if summary:
                result += f"    {summary}...\n"
        return result

    except Exception as e:
        return f"Gagal fetch berita {kode_saham}: {e}"


@function_tool
def get_market_news(topik: str = "IHSG saham Indonesia") -> str:
    """
    Ambil berita pasar modal Indonesia via Google News RSS.
    Contoh: get_market_news('PTRO Petrosea')
            get_market_news('IHSG market outlook')
            get_market_news('coal mining Indonesia')
    """
    try:
        query   = urllib.parse.quote(topik)
        url     = f"https://news.google.com/rss/search?q={query}+saham&hl=id&gl=ID&ceid=ID:id"
        headers = {"User-Agent": "Mozilla/5.0"}
        req     = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()

        root  = ET.fromstring(raw)
        items = root.findall(".//item")[:8]

        if not items:
            return f"Tidak ada berita untuk topik: {topik}"

        result = f"=== BERITA GOOGLE NEWS: {topik.upper()} ===\n"
        for i, item in enumerate(items, 1):
            title   = _clean(item.findtext("title", ""))
            source  = _clean(item.findtext("source", ""))
            pub     = item.findtext("pubDate", "")[:16]
            desc    = _clean(item.findtext("description", ""))[:250]

            result += f"\n[{i}] {title}\n"
            result += f"    📰 {source} | 📅 {pub}\n"
            if desc:
                result += f"    {desc}...\n"
        return result

    except Exception as e:
        return f"Gagal fetch Google News: {e}"


@function_tool
def analyze_sentiment(teks_berita: str) -> str:
    """
    Analisis sentimen manual dari kumpulan teks berita.
    Gunakan setelah get_stock_news atau get_market_news untuk scoring sentimen.
    """
    positif = ["naik", "profit", "laba", "tumbuh", "ekspansi", "kontrak", "proyek",
               "dividen", "buyback", "upgrade", "bullish", "rebound", "capex",
               "pertumbuhan", "optimis", "kinerja baik", "meningkat", "surplus"]
    negatif = ["turun", "rugi", "melemah", "koreksi", "bearish", "penurunan",
               "gagal", "downgrade", "hutang", "bangkrut", "defisit", "suspensi",
               "delisting", "penalty", "denda", "resesi", "inflasi", "sell-off"]

    teks_lower  = teks_berita.lower()
    skor_pos    = sum(teks_lower.count(w) for w in positif)
    skor_neg    = sum(teks_lower.count(w) for w in negatif)
    total       = skor_pos + skor_neg

    if total == 0:
        sentimen, skor = "NETRAL", 0.0
    else:
        skor = round((skor_pos - skor_neg) / total, 2)
        if skor > 0.3:   sentimen = "POSITIF 🟢"
        elif skor < -0.3: sentimen = "NEGATIF 🔴"
        else:             sentimen = "NETRAL 🟡"

    return (
        f"=== ANALISIS SENTIMEN ===\n"
        f"Sentimen   : {sentimen}\n"
        f"Skor       : {skor:+.2f} (-1.0 sangat negatif → +1.0 sangat positif)\n"
        f"Kata Positif ditemukan: {skor_pos}\n"
        f"Kata Negatif ditemukan: {skor_neg}\n"
    )
