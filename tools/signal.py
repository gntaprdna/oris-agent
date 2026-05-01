"""ORIS Tools — Swing setup validator via Orion Alpha API.
Dipindahkan dari tools/swing.py → tools/signal.py
"""
import os
import time
import requests
from agents import function_tool
from config.settings import ORION_ALPHA_API_URL, ORION_ALPHA_API_KEY

_BASE_URL  = ORION_ALPHA_API_URL.rstrip("/")
_TIMEOUT   = 30
_MAX_RETRY = 2


def _headers() -> dict:
    h = {"Accept": "application/json"}
    if ORION_ALPHA_API_KEY:
        h["X-API-Key"] = ORION_ALPHA_API_KEY
    return h


@function_tool
def get_swing_setup(kode_saham: str) -> str:
    """
    Ambil swing setup terbaik untuk saham IDX dari Orion Alpha.
    Mengembalikan nama setup, arah (bullish/bearish), quality score,
    entry zone, stop loss, target profit (TP1/TP2), dan checklist validasi.

    Gunakan tool ini ketika user bertanya tentang:
    - Setup swing trading suatu saham
    - Apakah saham layak di-swing
    - Konfirmasi atau validasi sinyal swing
    - Entry point, SL, dan TP untuk swing trading

    Contoh: get_swing_setup('BBCA') → swing setup BBCA dari Orion Alpha
    """
    code     = kode_saham.upper().strip()
    url      = f"{_BASE_URL}/api/swing?code={code}"
    last_err = None

    for attempt in range(1, _MAX_RETRY + 1):
        try:
            resp = requests.get(url, headers=_headers(), timeout=_TIMEOUT)
            if resp.status_code in (502, 503) and attempt < _MAX_RETRY:
                time.sleep(3)
                continue
            resp.raise_for_status()
            data     = resp.json()
            last_err = None
            break
        except requests.exceptions.ConnectionError:
            last_err = "Tidak bisa terhubung ke Orion Alpha API."
        except requests.exceptions.Timeout:
            last_err = f"Orion Alpha API timeout ({_TIMEOUT}s)."
        except requests.exceptions.HTTPError as e:
            code_err = getattr(resp, "status_code", 0)
            if code_err == 401:
                return "Orion Alpha: API Key tidak valid. Periksa konfigurasi."
            last_err = f"Orion Alpha service tidak tersedia sementara (HTTP {code_err})."
            if attempt < _MAX_RETRY:
                time.sleep(3)
                continue
        except Exception as e:
            last_err = f"Error memanggil Orion Alpha: {e}"

        if attempt < _MAX_RETRY:
            continue

    if last_err:
        # Fallback to local swing engine
        try:
            from tools.swing_engine import analyze_swing
            local_data = analyze_swing(code)
            if local_data:
                return _format_local_swing(local_data)
            else:
                return f"📊 *Swing Setup {code}*\n\nTidak ada swing setup valid untuk {code} saat ini (Local Engine).\n\n_Saham mungkin tidak dalam kondisi setup yang kuat._"
        except Exception as e:
            return (
                "⚠️ Data swing setup tidak tersedia saat ini.\n"
                f"(API Error: {last_err} | Local Error: {e})\n"
                "Analisa swing tetap bisa dilakukan berdasarkan data teknikal (RSI, MACD, MA)."
            )

    if data.get("error"):
        return f"❌ Orion Alpha error untuk {code}: {data['error']}"

    if not data.get("found"):
        msg = data.get("message", f"Tidak ada swing setup valid untuk {code} saat ini.")
        return (
            f"📊 *Swing Setup {code}*\n\n{msg}\n\n"
            "_Saham mungkin tidak dalam kondisi setup yang kuat. "
            "Coba saham lain atau tunggu setup terbentuk._"
        )

    price = data.get("price", 0)
    s     = data.get("setup", {})

    setup_name = s.get("setup_name", s.get("setup_type", "Unknown"))
    direction  = s.get("direction", "").upper()
    quality    = s.get("quality", 0)
    label      = s.get("label", "—")
    entry      = s.get("entry", price)
    entry_lo   = s.get("entry_zone_lo") or entry
    entry_hi   = s.get("entry_zone_hi") or entry
    sl         = s.get("sl", 0)
    tp1        = s.get("tp1", 0)
    tp2        = s.get("tp2")
    rr         = s.get("rr", "—")
    hold_days  = s.get("holding_days", [5, 15])
    counter    = s.get("counter_trend", False)
    checklist  = s.get("checklist", [])

    dir_emoji   = "🟢" if direction == "BULLISH" else "🔴"
    quality_bar = "█" * (quality // 10) + "░" * (10 - quality // 10)

    lines = [
        f"📊 *Orion Alpha — Swing Setup {code}*",
        "",
        f"{label}  |  {dir_emoji} {direction}",
        f"💰 Harga: Rp {price:,.0f}",
        "",
        f"🎯 *Setup: {setup_name}*",
        f"⭐ Quality: {quality}% [{quality_bar}]",
    ]

    if counter:
        lines.append("⚠️ _Counter-trend setup — risiko lebih tinggi_")

    lines += [
        "",
        "📌 *Entry Zone:*",
        f"   Rp {entry_lo:,.0f} – Rp {entry_hi:,.0f}" if entry_lo != entry_hi else f"   Rp {entry:,.0f}",
        "",
        f"🛑 Stop Loss : Rp {sl:,.0f}" if sl else "🛑 SL: —",
        f"✅ TP1      : Rp {tp1:,.0f}" if tp1 else "✅ TP1: —",
    ]

    if tp2:
        lines.append(f"✅ TP2      : Rp {tp2:,.0f}")
    if rr and rr != "—":
        lines.append(f"⚖️ Risk/Reward: 1:{rr}")
    if hold_days and len(hold_days) == 2:
        lines.append(f"📅 Holding  : {hold_days[0]}–{hold_days[1]} hari")

    if checklist:
        passed = sum(1 for c in checklist if c.get("passed"))
        total  = len(checklist)
        failed = [c for c in checklist if not c.get("passed")]
        lines += ["", f"✔️ Checklist: {passed}/{total} passed"]
        if failed:
            lines.append("⚠️ Yang belum terpenuhi:")
            for c in failed[:3]:
                lines.append(f"   • {c['label']}")

    lines += [
        "",
        "_Data dari Orion Alpha (signalbot-idx) · Bukan rekomendasi investasi resmi_",
    ]

    return "\n".join(lines)


def _format_local_swing(data: dict) -> str:
    """Format output from local swing engine (analyze_swing)."""
    code = data["code"]
    price = data["price"]
    score = data["score"]
    rating = data["rating"]
    reasons = data["reasons"]
    
    sl = data["sl"]
    tp1 = data["tp1"]
    tp2 = data["tp2"]
    rr = data["rr"]
    
    lines = [
        f"📊 *ORIS Local Engine — Swing Setup {code}*",
        "",
        f"⭐ Rating: {rating} (Score: {score}/10)",
        f"💰 Harga: Rp {price:,.0f}",
        "",
        "🎯 *Alasan Entry:*",
    ]
    
    for r in reasons:
        lines.append(f"✔️ {r}")
        
    lines += [
        "",
        "📌 *Trading Plan:*",
        f"   Entry: Rp {price:,.0f}",
        f"🛑 Stop Loss : Rp {sl:,.0f}",
        f"✅ Target 1  : Rp {tp1:,.0f}",
        f"✅ Target 2  : Rp {tp2:,.0f}" if tp2 else "",
        f"⚖️ Risk/Reward: 1:{rr}",
        "",
        "_Data dari ORIS Local Swing Engine (Fallback Mode)_",
    ]
    
    return "\n".join(filter(None, lines))

