"""ORIS Tools — Swing setup validator via Orion Alpha API.

Memanggil endpoint https://web-production-9318e.up.railway.app/api/swing
untuk mendapatkan swing setup terbaik dari Orion Alpha (signalbot-idx).
"""
import os
import time
import requests
from agents import function_tool

# ── Config ────────────────────────────────────────────────────────────────────
_BASE_URL = os.getenv("ORION_ALPHA_API_URL", "https://web-production-9318e.up.railway.app").rstrip("/")
_API_KEY  = os.getenv("ORION_ALPHA_API_KEY", "")
_TIMEOUT   = 30   # detik
_MAX_RETRY = 2    # retry untuk error 502/503


def _headers() -> dict:
    h = {"Accept": "application/json"}
    if _API_KEY:
        h["X-API-Key"] = _API_KEY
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
    code = kode_saham.upper().strip()
    url  = f"{_BASE_URL}/api/swing?code={code}"

    # Retry untuk 502/503 (Railway kadang restart container)
    last_err = None
    for attempt in range(1, _MAX_RETRY + 1):
        try:
            resp = requests.get(url, headers=_headers(), timeout=_TIMEOUT)
            if resp.status_code in (502, 503) and attempt < _MAX_RETRY:
                time.sleep(3)  # tunggu 3 detik sebelum retry
                continue
            resp.raise_for_status()
            data = resp.json()
            last_err = None
            break
        except requests.exceptions.ConnectionError as e:
            last_err = f"Tidak bisa terhubung ke Orion Alpha API."
        except requests.exceptions.Timeout:
            last_err = f"Orion Alpha API timeout ({_TIMEOUT}s)."
        except requests.exceptions.HTTPError as e:
            code_err = getattr(resp, 'status_code', 0)
            if code_err == 401:
                return f"Orion Alpha: API Key tidak valid. Periksa konfigurasi."
            last_err = f"Orion Alpha service tidak tersedia sementara (HTTP {code_err})."
            if attempt < _MAX_RETRY:
                time.sleep(3)
                continue
        except Exception as e:
            last_err = f"Error memanggil Orion Alpha: {e}"

        if attempt < _MAX_RETRY:
            continue

    if last_err:
        return (
            f"Orion Alpha (swing setup) sedang tidak dapat diakses saat ini.\n"
            f"Analisa swing tetap bisa dilakukan berdasarkan data teknikal (RSI, MACD, MA).\n"
            f"Coba tanyakan kembali dalam beberapa menit."
        )

    # ── Parse response ────────────────────────────────────────────────────────
    if data.get("error"):
        return f"❌ Orion Alpha error untuk {code}: {data['error']}"

    if not data.get("found"):
        msg = data.get("message", f"Tidak ada swing setup valid untuk {code} saat ini.")
        return f"📊 *Swing Setup {code}*\n\n{msg}\n\n_Saham mungkin tidak dalam kondisi setup yang kuat. Coba saham lain atau tunggu setup terbentuk._"

    price = data.get("price", 0)
    s     = data.get("setup", {})

    setup_name  = s.get("setup_name", s.get("setup_type", "Unknown"))
    direction   = s.get("direction", "").upper()
    quality     = s.get("quality", 0)
    label       = s.get("label", "—")
    entry       = s.get("entry", price)
    entry_lo    = s.get("entry_zone_lo") or entry
    entry_hi    = s.get("entry_zone_hi") or entry
    sl          = s.get("sl", 0)
    tp1         = s.get("tp1", 0)
    tp2         = s.get("tp2")
    rr          = s.get("rr", "—")
    hold_days   = s.get("holding_days", [5, 15])
    counter     = s.get("counter_trend", False)
    checklist   = s.get("checklist", [])

    # ── Format output ─────────────────────────────────────────────────────────
    dir_emoji = "🟢" if direction == "BULLISH" else "🔴"
    quality_bar = "█" * (quality // 10) + "░" * (10 - quality // 10)

    lines = [
        f"📊 *Orion Alpha — Swing Setup {code}*",
        f"",
        f"{label}  |  {dir_emoji} {direction}",
        f"💰 Harga: Rp {price:,.0f}",
        f"",
        f"🎯 *Setup: {setup_name}*",
        f"⭐ Quality: {quality}% [{quality_bar}]",
    ]

    if counter:
        lines.append("⚠️ _Counter-trend setup — risiko lebih tinggi_")

    lines += [
        f"",
        f"📌 *Entry Zone:*",
        f"   Rp {entry_lo:,.0f} – Rp {entry_hi:,.0f}" if entry_lo != entry_hi else f"   Rp {entry:,.0f}",
        f"",
        f"🛑 Stop Loss : Rp {sl:,.0f}" if sl else "🛑 SL: —",
        f"✅ TP1      : Rp {tp1:,.0f}" if tp1 else "✅ TP1: —",
    ]
    if tp2:
        lines.append(f"✅ TP2      : Rp {tp2:,.0f}")

    if rr and rr != "—":
        lines.append(f"⚖️ Risk/Reward: 1:{rr}")

    if hold_days and len(hold_days) == 2:
        lines.append(f"📅 Holding  : {hold_days[0]}–{hold_days[1]} hari")

    # Checklist ringkas (hanya yang gagal atau kunci)
    if checklist:
        passed   = sum(1 for c in checklist if c.get("passed"))
        total    = len(checklist)
        failed   = [c for c in checklist if not c.get("passed")]
        lines   += [f"", f"✔️ Checklist: {passed}/{total} passed"]
        if failed:
            lines.append("⚠️ Yang belum terpenuhi:")
            for c in failed[:3]:  # max 3 biar tidak terlalu panjang
                lines.append(f"   • {c['label']}")

    lines += [
        f"",
        f"_Data dari Orion Alpha (signalbot-idx) · Bukan rekomendasi investasi resmi_",
    ]

    return "\n".join(lines)
