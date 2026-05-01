"""ORIS Tools — Berita pasar modal + sentimen.
Dipindahkan dari tools/news.py → tools/market.py
"""
import re
import datetime
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from agents import function_tool
import yfinance as yf

_NEWS_MAX_AGE_DAYS = 7


def _clean(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M WIB")


@function_tool
def get_ihsg_data(periode: str = "3mo") -> str:
    """
    Ambil data IHSG (Indeks Harga Saham Gabungan / ^JKSE) secara real-time.
    Gunakan tool ini ketika user bertanya tentang kondisi IHSG, pasar IDX,
    atau bursa saham Indonesia secara umum.
    periode: 1mo | 3mo | 6mo | 1y
    """
    try:
        import ta
        df = yf.Ticker("^JKSE").history(period=periode)
        if df.empty:
            return "Gagal mengambil data IHSG (^JKSE). Coba lagi nanti."

        df["RSI"]  = ta.momentum.RSIIndicator(df["Close"]).rsi()
        df["MA20"] = df["Close"].rolling(20).mean()
        df["MA50"] = df["Close"].rolling(50).mean()
        df["BB_U"] = ta.volatility.BollingerBands(df["Close"]).bollinger_hband()
        df["BB_L"] = ta.volatility.BollingerBands(df["Close"]).bollinger_lband()

        last  = df.iloc[-1]
        prev  = df.iloc[-2]
        start = df.iloc[0]
        pct_h = ((last["Close"] - prev["Close"])  / prev["Close"])  * 100
        pct_p = ((last["Close"] - start["Close"]) / start["Close"]) * 100
        r     = last["RSI"]
        rs    = "OVERBOUGHT" if r > 70 else ("OVERSOLD" if r < 30 else "NORMAL")
        last_date = df.index[-1].strftime("%Y-%m-%d") if hasattr(df.index[-1], "strftime") else str(df.index[-1])[:10]

        if last["Close"] > last["MA20"] > last["MA50"]:
            tren = "UPTREND (Close > MA20 > MA50)"
        elif last["Close"] < last["MA20"] < last["MA50"]:
            tren = "DOWNTREND (Close < MA20 < MA50)"
        else:
            tren = "SIDEWAYS / MIXED"

        return f"""=== DATA IHSG (^JKSE) [{periode}] === [{_now()}]
Data terakhir : {last_date}
Level IHSG    : {last['Close']:,.2f} | Hari: {pct_h:+.2f}% | Periode: {pct_p:+.2f}%
Volume        : {int(last['Volume']):,}
RSI (14)      : {r:.1f} → {rs}
MA20          : {last['MA20']:,.2f}
MA50          : {last['MA50']:,.2f}
Tren          : {tren}
Bollinger     : U {last['BB_U']:,.2f} | L {last['BB_L']:,.2f}
High/Low ({periode}) : {df['High'].max():,.2f} / {df['Low'].min():,.2f}"""

    except Exception as e:
        return f"Gagal fetch data IHSG: {e}"


@function_tool
def get_stock_news(kode_saham: str, max_berita: int = 8) -> str:
    """
    Ambil berita terbaru terkait saham IDX dari Yahoo Finance.
    WAJIB gunakan kode persis dari user. Untuk IHSG, gunakan 'IHSG'.
    Contoh: get_stock_news('UNVR'), get_stock_news('BBCA'), get_stock_news('IHSG')
    """
    try:
        raw_kode = kode_saham.upper().strip()
        _SPECIAL = {"IHSG": "^JKSE", "JKSE": "^JKSE", "^JKSE": "^JKSE", "IDX": "^JKSE"}
        if raw_kode in _SPECIAL:
            ticker = _SPECIAL[raw_kode]
        elif raw_kode.startswith("^") or raw_kode.endswith(".JK"):
            ticker = raw_kode
        else:
            ticker = f"{raw_kode}.JK"

        news_list = yf.Ticker(ticker).news or []
        if not news_list:
            return f"Tidak ada berita terbaru untuk {raw_kode} ({ticker}) di Yahoo Finance."

        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=_NEWS_MAX_AGE_DAYS)
        result = f"=== BERITA TERBARU: {raw_kode} ({ticker}) ===\n"
        count = 0
        for item in news_list:
            content = item.get("content", {})
            pub_str = content.get("pubDate", "")
            # Filter berita lama
            if pub_str:
                try:
                    pub_dt = datetime.datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                    if pub_dt < cutoff:
                        continue
                except (ValueError, TypeError):
                    pass  # keep if unparseable
            title   = _clean(content.get("title", item.get("title", "No title")))
            summary = _clean(content.get("summary", ""))[:300]
            source  = content.get("provider", {}).get("displayName", "Unknown")
            pub     = pub_str[:10] if pub_str else "N/A"
            count += 1
            result += f"\n[{count}] {title}\n"
            result += f"    📰 {source} | 📅 {pub}\n"
            if summary:
                result += f"    {summary}...\n"
            if count >= max_berita:
                break
        if count == 0:
            return f"Tidak ada berita terbaru (< {_NEWS_MAX_AGE_DAYS} hari) untuk {raw_kode}."
        return result

    except Exception as e:
        return f"Gagal fetch berita {kode_saham}: {e}"


@function_tool
def get_market_news(topik: str = "IHSG saham Indonesia") -> str:
    """
    Ambil berita pasar modal Indonesia via Google News RSS.
    Contoh: get_market_news('PTRO Petrosea')
            get_market_news('IHSG market outlook')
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

        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=_NEWS_MAX_AGE_DAYS)
        result = f"=== BERITA GOOGLE NEWS: {topik.upper()} ===\n"
        count = 0
        for item in items:
            pub_raw = item.findtext("pubDate", "")
            if pub_raw:
                try:
                    pub_dt = parsedate_to_datetime(pub_raw)
                    if pub_dt < cutoff:
                        continue
                except (ValueError, TypeError):
                    pass
            title  = _clean(item.findtext("title", ""))
            source = _clean(item.findtext("source", ""))
            pub    = pub_raw[:16] if pub_raw else "N/A"
            desc   = _clean(item.findtext("description", ""))[:250]
            count += 1
            result += f"\n[{count}] {title}\n"
            result += f"    📰 {source} | 📅 {pub}\n"
            if desc:
                result += f"    {desc}...\n"
            if count >= 8:
                break
        if count == 0:
            return f"Tidak ada berita terbaru (< {_NEWS_MAX_AGE_DAYS} hari) untuk topik: {topik}"
        return result

    except Exception as e:
        return f"Gagal fetch Google News: {e}"


@function_tool
def analyze_sentiment(teks_berita: str) -> str:
    """
    Analisis sentimen manual dari kumpulan teks berita.
    Gunakan setelah get_stock_news atau get_market_news untuk scoring sentimen.
    """
    positif = [
        "naik", "profit", "laba", "tumbuh", "ekspansi", "kontrak", "proyek",
        "dividen", "buyback", "upgrade", "bullish", "rebound", "capex",
        "pertumbuhan", "optimis", "kinerja baik", "meningkat", "surplus",
    ]
    negatif = [
        "turun", "rugi", "melemah", "koreksi", "bearish", "penurunan",
        "gagal", "downgrade", "hutang", "bangkrut", "defisit", "suspensi",
        "delisting", "penalty", "denda", "resesi", "inflasi", "sell-off",
    ]
    teks_lower = teks_berita.lower()
    skor_pos   = sum(teks_lower.count(w) for w in positif)
    skor_neg   = sum(teks_lower.count(w) for w in negatif)
    total      = skor_pos + skor_neg

    if total == 0:
        sentimen, skor = "NETRAL", 0.0
    else:
        skor = round((skor_pos - skor_neg) / total, 2)
        if skor > 0.3:    sentimen = "POSITIF 🟢"
        elif skor < -0.3: sentimen = "NEGATIF 🔴"
        else:             sentimen = "NETRAL 🟡"

    return (
        f"=== ANALISIS SENTIMEN ===\n"
        f"Sentimen   : {sentimen}\n"
        f"Skor       : {skor:+.2f} (-1.0 sangat negatif → +1.0 sangat positif)\n"
        f"Kata Positif ditemukan: {skor_pos}\n"
        f"Kata Negatif ditemukan: {skor_neg}\n"
        f"\n⚠️ Catatan: Sentimen dihitung berdasarkan keyword matching sederhana, "
        f"bukan analisis AI. Gunakan sebagai indikator awal, bukan acuan utama."
    )
