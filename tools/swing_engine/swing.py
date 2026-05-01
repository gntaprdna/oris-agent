"""core.swing — Swing orchestrators

Fungsi utama swing analysis:
- detect_breakout(): deteksi breakout resistance / breakdown support
- analyze_swing(): swing screener untuk 1 saham
- detect_swing_setup(): dispatcher untuk 20 setup detectors
- build_swing_signal(): final signal dict (label + SL/TP + size)
- calc_smart_sltp(): SL/TP calculator berbasis S/R + ATR

Tidak ada Discord dependency (embed formatters tetap di bot.py).
"""
import numpy as np
import pandas as pd

from .data import _safe_float, get_df
from .indicators import (
    calc_rsi, calc_macd, calc_bb, calc_adx, calc_supertrend,
    calc_cmf, calc_obv, find_sr_levels, detect_candle_pattern,
)
from .swing_helpers import (
    _calc_position_size, _swing_sltp,
    SWING_DEFAULT_CAPITAL, SWING_DEFAULT_RISK_PCT,
    SWING_MIN_QUALITY, SWING_STRONG_QUALITY,
)
from .swing_setups import (
    _setup_pullback_uptrend, _setup_breakout_volume, _setup_golden_cross_fresh,
    _setup_reversal_support, _setup_ichimoku_break, _setup_cup_handle,
    _setup_flag_continuation, _setup_weakness_recovery, _setup_donchian_breakout,
    _setup_ema200_bounce, _setup_supertrend_flip, _setup_bb_squeeze_breakout,
    _setup_52week_high_breakout, _setup_inside_bar_breakout, _setup_accumulation_zone,
    _setup_vcp, _setup_flat_base, _setup_rejection_downtrend,
    _setup_breakdown_volume, _setup_reversal_resistance,
)

def detect_breakout(code):
    """
    Deteksi breakout resistance atau breakdown support.
    Mengembalikan dict jika ada sinyal, None jika tidak.
    Tiga status:
      - "breakout"  : harga baru saja menembus resistance (close hari ini vs kemarin)
      - "breakdown" : harga baru saja tembus support ke bawah
      - "near_up"   : dalam 2% dari resistance (potensi breakout)
      - "near_down" : dalam 2% dari support (potensi breakdown)
    """
    df = get_df(code, "3mo", "1d")
    if df is None or len(df) < 30: return None

    close   = df["Close"].squeeze()
    vol     = df["Volume"].squeeze()
    price   = _safe_float(close.iloc[-1])
    prev    = _safe_float(close.iloc[-2])
    vol_avg = _safe_float(vol.iloc[-20:].mean()) if len(vol) >= 20 else _safe_float(vol.mean())
    vol_now = _safe_float(vol.iloc[-1])
    vol_ratio = round(vol_now / vol_avg, 2) if vol_avg else 1
    vol_ok  = vol_ratio >= 1.5

    adx_s, atr_s, pdi_s, ndi_s = calc_adx(df)
    adx_v = round(_safe_float(adx_s.iloc[-1]), 2)
    atr_v = round(_safe_float(atr_s.iloc[-1]), 0)
    resist, support = find_sr_levels(df)

    # ── Breakout Resistance ───────────────────────────────────────────────
    for lvl in resist:
        if lvl <= price * 0.98: continue          # sudah jauh di bawah, skip
        if prev < lvl and price >= lvl * 1.002:   # close hari ini tembus
            tp1 = round(price + 2 * atr_v, 0)
            sl  = round(lvl * 0.985, 0)           # SL di bawah level yang ditembus
            return {
                "code": code.upper(), "price": price, "prev": prev,
                "status": "breakout", "direction": "up",
                "type": "🚀 BREAKOUT RESISTANCE",
                "level": round(lvl, 0),
                "vol_ratio": vol_ratio, "vol_ok": vol_ok,
                "adx": adx_v, "atr": atr_v,
                "tp1": tp1, "sl": sl,
                "rr": round((tp1 - price) / (price - sl), 2) if (price - sl) > 0 else 0,
            }

    # ── Breakdown Support ─────────────────────────────────────────────────
    for lvl in support:
        if lvl >= price * 1.02: continue
        if prev > lvl and price <= lvl * 0.998:
            sl  = round(lvl * 1.015, 0)           # SL di atas level yang ditembus
            tp1 = round(price - 2 * atr_v, 0)
            return {
                "code": code.upper(), "price": price, "prev": prev,
                "status": "breakdown", "direction": "down",
                "type": "📉 BREAKDOWN SUPPORT",
                "level": round(lvl, 0),
                "vol_ratio": vol_ratio, "vol_ok": vol_ok,
                "adx": adx_v, "atr": atr_v,
                "tp1": tp1, "sl": sl,
                "rr": round((price - tp1) / (sl - price), 2) if (sl - price) > 0 else 0,
            }

    # ── Near Breakout (dalam 2% dari resistance) ──────────────────────────
    near_r = [r for r in resist if r > price and r <= price * 1.02]
    if near_r:
        lvl = min(near_r)
        pct = round((lvl - price) / price * 100, 2)
        return {
            "code": code.upper(), "price": price, "prev": prev,
            "status": "near_up", "direction": "up",
            "type": f"👀 MENDEKATI RESISTANCE",
            "level": round(lvl, 0), "pct_to_level": pct,
            "vol_ratio": vol_ratio, "vol_ok": vol_ok,
            "adx": adx_v, "atr": atr_v,
            "tp1": None, "sl": None, "rr": 0,
        }

    # ── Near Breakdown (dalam 2% dari support) ────────────────────────────
    near_s = [s for s in support if s < price and s >= price * 0.98]
    if near_s:
        lvl = max(near_s)
        pct = round((price - lvl) / price * 100, 2)
        return {
            "code": code.upper(), "price": price, "prev": prev,
            "status": "near_down", "direction": "down",
            "type": f"⚠️ MENDEKATI SUPPORT",
            "level": round(lvl, 0), "pct_to_level": pct,
            "vol_ratio": vol_ratio, "vol_ok": vol_ok,
            "adx": adx_v, "atr": atr_v,
            "tp1": None, "sl": None, "rr": 0,
        }

    return None


# ── Swing Screener ────────────────────────────────────────────────────────────
def analyze_swing(code):
    """
    Analisis swing trading 1 minggu–1 bulan.
    Return dict jika saham lolos filter, None jika tidak.
    Kriteria:
      - RSI 35–65 (masih ada ruang gerak)
      - MACD histogram positif atau baru golden cross
      - Harga di atas EMA 20
      - Volume di atas rata-rata 20 hari
      - Supertrend bullish
      - Dekat support (risk kecil) — opsional, menambah skor
    """
    df = get_df(code, "6mo", "1d")
    if df is None or len(df) < 60:
        return None

    close = df["Close"].squeeze()
    vol   = df["Volume"].squeeze()
    price = _safe_float(close.iloc[-1])

    # ── Indikator ────────────────────────────────────────────────────────
    rsi_s = calc_rsi(close)
    rsi_v = round(_safe_float(rsi_s.iloc[-1]), 2)

    macd_l, macd_sg, macd_h = calc_macd(close)
    macd_val  = _safe_float(macd_l.iloc[-1])
    macd_sig  = _safe_float(macd_sg.iloc[-1])
    macd_hist = _safe_float(macd_h.iloc[-1])
    macd_prev = _safe_float(macd_h.iloc[-2]) if len(macd_h) > 1 else 0
    golden_cross = macd_prev <= 0 and macd_hist > 0  # baru golden cross

    ema20  = _safe_float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50  = _safe_float(close.ewm(span=50, adjust=False).mean().iloc[-1])
    ema200 = _safe_float(close.ewm(span=200, adjust=False).mean().iloc[-1])

    vol_avg = _safe_float(vol.iloc[-20:].mean()) if len(vol) >= 20 else _safe_float(vol.mean())
    vol_now = _safe_float(vol.iloc[-1])
    vol_ratio = round(vol_now / vol_avg, 2) if vol_avg else 1.0

    st_trend, st_sup, st_res = calc_supertrend(df)
    st_bull = int(st_trend.iloc[-1]) == 1
    st_line = round(_safe_float(st_sup.iloc[-1]) if st_bull else _safe_float(st_res.iloc[-1]), 0)

    adx_s, atr_s, pdi_s, ndi_s = calc_adx(df)
    adx_v = round(_safe_float(adx_s.iloc[-1]), 2)
    atr_v = round(_safe_float(atr_s.iloc[-1]), 2)

    obv = calc_obv(df)
    obv_confirm = _safe_float(obv.iloc[-1]) > _safe_float(obv.ewm(span=20, adjust=False).mean().iloc[-1])

    cmf_v = round(_safe_float(calc_cmf(df).iloc[-1]), 4)

    resist, support = find_sr_levels(df)
    nr = min([r for r in resist if r > price], default=None)  # nearest resistance
    ns = max([s for s in support if s < price], default=None)  # nearest support

    bb_u, bb_l, bb_m = calc_bb(close)
    bb_upper = _safe_float(bb_u.iloc[-1])
    bb_lower = _safe_float(bb_l.iloc[-1])
    bb_width = round((bb_upper - bb_lower) / _safe_float(bb_m.iloc[-1]) * 100, 2) if _safe_float(bb_m.iloc[-1]) > 0 else 0

    candles = detect_candle_pattern(df)

    # ── Scoring swing (0–10) ─────────────────────────────────────────────
    score = 0
    reasons = []

    # RSI zona ideal swing (35–65)
    if 35 <= rsi_v <= 65:
        score += 1
        reasons.append(f"RSI {rsi_v} (zona swing)")
    else:
        return None  # di luar range, skip

    # MACD bullish
    if golden_cross:
        score += 2
        reasons.append("MACD golden cross ✨")
    elif macd_hist > 0 and macd_val > macd_sig:
        score += 1.5
        reasons.append("MACD bullish")
    elif macd_hist > 0:
        score += 1
        reasons.append("MACD hist positif")
    else:
        return None  # MACD bearish, skip

    # Harga di atas EMA 20
    if price > ema20:
        score += 1
        reasons.append(f"Di atas EMA20 ({ema20:,.0f})")
    else:
        return None  # di bawah EMA20, skip

    # Harga di atas EMA 50 (bonus)
    if price > ema50:
        score += 0.5
        reasons.append(f"Di atas EMA50")

    # Harga di atas EMA 200 (bonus)
    if price > ema200:
        score += 0.5
        reasons.append("Uptrend (>EMA200)")

    # Volume konfirmasi
    if vol_ratio >= 1.5:
        score += 1.5
        reasons.append(f"Volume spike {vol_ratio}x 🔥")
    elif vol_ratio >= 1.0:
        score += 0.5
        reasons.append(f"Volume OK ({vol_ratio}x)")
    else:
        score -= 0.5  # volume lemah

    # Supertrend bullish
    if st_bull:
        score += 1
        reasons.append("Supertrend bullish")
    else:
        return None  # Supertrend bearish, skip

    # ADX — trend kuat
    if adx_v >= 25:
        score += 0.5
        reasons.append(f"ADX {adx_v} (trend kuat)")

    # OBV konfirmasi
    if obv_confirm:
        score += 0.5
        reasons.append("OBV akumulasi")

    # CMF positif
    if cmf_v > 0.05:
        score += 0.5
        reasons.append(f"CMF {cmf_v:+.3f} (uang masuk)")

    # Dekat support (risk kecil)
    if ns and (price - ns) / price < 0.03:
        score += 0.5
        reasons.append(f"Dekat support Rp {ns:,.0f}")

    # Candle pattern bullish
    bullish_candles = [c for c in candles if c in ["Hammer","Engulfing Bullish","Morning Star","Dragonfly Doji"]]
    if bullish_candles:
        score += 0.5
        reasons.append(f"Pola: {', '.join(bullish_candles)}")

    # Bollinger squeeze (potensi breakout)
    if bb_width < 10:
        score += 0.5
        reasons.append("BB Squeeze (siap breakout)")

    # Minimum score untuk lolos
    if score < 5:
        return None

    # ── Entry, SL, TP ────────────────────────────────────────────────────
    sl = ns if ns and (price - ns) / price < 0.05 else round(price - 1.5 * atr_v, 0)
    sl = round(sl, 0)
    risk = price - sl
    tp1 = round(price + 2.0 * atr_v, 0)
    tp2 = nr if nr and nr > tp1 else round(price + 3.0 * atr_v, 0)
    tp2 = round(tp2, 0)
    rr = round((tp1 - price) / risk, 2) if risk > 0 else 0

    # ── Rating ────────────────────────────────────────────────────────────
    if score >= 8:
        rating = "⭐⭐⭐ STRONG"
    elif score >= 6.5:
        rating = "⭐⭐ GOOD"
    else:
        rating = "⭐ OK"

    return {
        "code": code.upper(), "price": price, "score": round(score, 1),
        "rating": rating, "reasons": reasons,
        "rsi": rsi_v, "macd_hist": round(macd_hist, 2), "golden_cross": golden_cross,
        "ema20": round(ema20, 0), "ema50": round(ema50, 0), "ema200": round(ema200, 0),
        "vol_ratio": vol_ratio, "adx": adx_v, "atr": round(atr_v, 0),
        "st_bull": st_bull, "st_line": st_line,
        "cmf": cmf_v, "obv_confirm": obv_confirm,
        "support": ns, "resist": nr,
        "sl": sl, "tp1": tp1, "tp2": tp2, "rr": rr,
        "candles": candles, "bb_width": bb_width,
    }


def calc_smart_sltp(price, atr_v, support, resist):
    """Hitung SL/TP berdasarkan level S/R terdekat, fallback ke ATR."""
    # ── Stop Loss ────────────────────────────────────────────────────────
    sl_atr = round(price - 1.5 * atr_v, 0)
    sl = sl_atr
    sl_method = "ATR 1.5x"

    supports_below = sorted([s for s in support if s < price], reverse=True)
    if supports_below:
        ns = supports_below[0]
        if (price - ns) <= 2 * atr_v:
            sl_sr = round(ns * (1 - 0.008), 0)  # 0.8% di bawah support
            if sl_sr < price:                     # sanity: SL harus di bawah harga
                sl = sl_sr
                sl_method = f"Below Support Rp {ns:,.0f}"

    # ── Take Profit 1 — resistance terdekat (jarak ≤ 4×ATR) ─────────────
    tp1_atr = round(price + 2.0 * atr_v, 0)
    tp1 = tp1_atr
    tp1_method = "ATR 2x"

    resists_above = sorted([r for r in resist if r > price])
    if resists_above:
        nr = resists_above[0]
        if (nr - price) <= 4 * atr_v:
            tp1_sr = round(nr * (1 - 0.005), 0)  # 0.5% di bawah resistance
            if tp1_sr > price:                     # sanity: TP harus di atas harga
                tp1 = tp1_sr
                tp1_method = f"Below Resist Rp {nr:,.0f}"

    # ── Take Profit 2 — resistance kedua, fallback ATR 3x ───────────────
    tp2_atr = round(price + 3.0 * atr_v, 0)
    tp2 = tp2_atr

    if len(resists_above) >= 2:
        r2 = resists_above[1]
        tp2_sr = round(r2 * (1 - 0.005), 0)
        if tp2_sr > tp1:
            tp2 = tp2_sr

    # ── Risk : Reward ────────────────────────────────────────────────────
    rr = round((tp1 - price) / (price - sl), 2) if (price - sl) > 0 else 0

    return {"sl": sl, "tp1": tp1, "tp2": tp2, "rr": rr, "sl_method": sl_method}
def detect_swing_setup(ctx):
    """
    Main swing setup dispatcher — trend-following only (reversal disabled).
    Runs all detectors, picks highest quality, applies per-emiten adaptive adjustments
    berbasis trendiness score & avg trend length.
    Returns best setup dict or None if no setup ≥ SWING_MIN_QUALITY.
    """
    # Trend-following focus, LONG-ONLY.
    # IDX tidak punya short selling retail → bearish setups DISABLED.
    # Reversal setups juga disabled (trend-follow murni).
    # Donchian breakout (Turtle) sebagai inti trend-follow.
    bullish_detectors = [
        _setup_donchian_breakout,
        _setup_weakness_recovery,      # P1: BoW + Golden Cross — high conviction
        _setup_vcp,                    # Minervini VCP — tightest contraction breakout
        _setup_flat_base,              # O'Neil flat base — ketat, dekat prior high
        _setup_52week_high_breakout,   # momentum price discovery
        _setup_ema200_bounce,          # institutional support
        _setup_supertrend_flip,        # direction change
        _setup_pullback_uptrend,
        _setup_breakout_volume,
        _setup_bb_squeeze_breakout,    # explosive post-squeeze
        _setup_inside_bar_breakout,    # precision entry
        _setup_golden_cross_fresh,
        _setup_ichimoku_break,
        _setup_accumulation_zone,      # pre-breakout smart money
        _setup_cup_handle,
        _setup_flag_continuation,
    ]

    candidates = []
    for fn in bullish_detectors:
        try:
            setup = fn(ctx)
            if not setup:
                continue
            # ── Adaptive per-emiten adjustments ────────────────────────────
            trendiness = ctx.get("trendiness") or {}
            t_score = trendiness.get("score", 50)
            t_label = trendiness.get("label", "MIXED")
            avg_trend_len = trendiness.get("avg_trend_len")

            # Quality boost/penalty berbasis trendiness
            if t_score >= 70:
                setup["quality"] = min(100, setup["quality"] + 5)
                setup.setdefault("checklist", []).append(
                    (f"Trendy stock (score {t_score}) — boost +5", True, "")
                )
            elif t_score < 30:
                setup["quality"] = max(0, setup["quality"] - 10)
                setup.setdefault("checklist", []).append(
                    (f"Choppy stock (score {t_score}) — penalty -10", False, "")
                )

            # Skip trend-following setups kalau sangat choppy.
            # Weakness-Recovery & Pullback-Uptrend tetap jalan (reversal bisa terjadi di choppy).
            if t_label == "CHOPPY" and setup["setup_type"] in (
                "Donchian-Break", "Breakout-Volume", "Golden-Cross",
                "Flag-Continuation", "Ichimoku-Break",
                "52W-High-Break", "BB-Squeeze-Break",
                "Inside-Bar-Break", "Supertrend-Flip",
                "VCP", "Flat-Base",
            ):
                continue

            # Override holding_days pakai avg trend episode length (6m historical)
            if avg_trend_len and isinstance(avg_trend_len, (int, float)) and avg_trend_len >= 5:
                hold_lo = max(3, int(avg_trend_len * 0.4))
                hold_hi = int(avg_trend_len * 1.2)
                if hold_hi > hold_lo:
                    setup["holding_days"] = (hold_lo, hold_hi)

            # Counter-trend setups: turunkan threshold ke 50 (dari 60).
            # Banyak checklist item (IHSG bear, weekly bearish, EMA200) akan
            # gagal secara wajar saat downtrend → quality tertekan ke 50-58.
            # User ingin setup tetap muncul selama setup itu valid secara teknis.
            _trend_state = ctx.get("trend_profile", {}).get("state", "")
            _is_counter = "DOWNTREND" in _trend_state
            _min_q = SWING_MIN_QUALITY - 10 if _is_counter else SWING_MIN_QUALITY

            if setup.get("quality", 0) >= _min_q:
                if _is_counter:
                    setup["counter_trend"] = True  # flag untuk embed
                candidates.append(setup)
        except Exception as _e:
            # Setup detector boleh fail silently
            continue

    if not candidates:
        return None

    # Pick highest quality; tie-break: prefer Donchian/Weakness-Recovery/trend-continuation
    priority = {
        "Donchian-Break":      0,
        "Weakness-Recovery":   1,
        "VCP":                 2,   # Minervini — tightest, highest conviction
        "Flat-Base":           3,   # O'Neil — tight base near high
        "52W-High-Break":      4,
        "EMA200-Bounce":       5,
        "Supertrend-Flip":     6,
        "Pullback-Uptrend":    7,
        "Breakout-Volume":     8,
        "BB-Squeeze-Break":    9,
        "Inside-Bar-Break":    10,
        "Golden-Cross":        11,
        "Ichimoku-Break":      12,
        "Accumulation-Zone":   13,
        "CupHandle":           14,
        "Flag-Continuation":   15,
    }
    candidates.sort(key=lambda s: (-s["quality"],
                                    priority.get(s["setup_type"], 99)))
    return candidates[0]


def build_swing_signal(ctx, setup, support, resist):
    """
    Build final swing signal dict dari setup + context.
    Menghitung SL/TP/RR + position sizing + signal label.
    """
    if setup is None:
        return None

    entry = setup["entry"]
    atr_v = ctx["atr"]
    sltp = _swing_sltp(
        setup_type=setup["setup_type"],
        direction=setup["direction"],
        entry=entry,
        atr_v=atr_v,
        support=support,
        resist=resist,
        swing_lo=setup.get("swing_lo"),
        swing_hi=setup.get("swing_hi"),
        pattern_target=setup.get("pattern_target"),
        entry_zone_lo=setup.get("entry_zone_lo"),
        entry_zone_hi=setup.get("entry_zone_hi"),
    )

    # Position sizing
    size = _calc_position_size(
        capital=SWING_DEFAULT_CAPITAL,
        risk_pct=SWING_DEFAULT_RISK_PCT,
        entry=entry,
        sl=sltp["sl"],
    )

    # Signal label berdasarkan quality + direction
    q = setup["quality"]
    if setup["direction"] == "bullish":
        if q >= SWING_STRONG_QUALITY:
            label = "🟢 STRONG BUY"
        else:
            label = "🟩 BUY"
    else:
        if q >= SWING_STRONG_QUALITY:
            label = "🔴 STRONG SELL"
        else:
            label = "🟥 SELL"

    return {
        "setup": setup,
        "sltp": sltp,
        "size": size,
        "label": label,
    }

