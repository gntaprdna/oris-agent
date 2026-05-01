"""core.swing_setups — 20 swing setup detectors

Setiap detector menerima `ctx` dict dan return setup dict atau None.
Setup dict: {setup_type, direction, quality, entry, swing_lo, swing_hi,
             checklist, holding_days, pattern_target (optional)}

Detectors (20):
  Bullish: pullback_uptrend, breakout_volume, golden_cross_fresh,
           reversal_support, ichimoku_break, cup_handle, flag_continuation,
           weakness_recovery, donchian_breakout, ema200_bounce,
           supertrend_flip, bb_squeeze_breakout, 52week_high_breakout,
           inside_bar_breakout, accumulation_zone, vcp, flat_base
  Bearish: rejection_downtrend, breakdown_volume, reversal_resistance

Dependencies: indicators (calc_bb, calc_obv, find_peaks_troughs),
              patterns (detect_cup_handle, detect_flag_pennant),
              data (_safe_float).
Tidak ada Discord dependency.
"""
import numpy as np

from .data import _safe_float
from .indicators import calc_bb, calc_obv, find_peaks_troughs
from .patterns import detect_cup_handle, detect_flag_pennant

# ── SETUP DETECTORS ────────────────────────────────────────────────────────────
# Each detector receives ctx dict and returns setup dict or None.
# Setup dict: {setup_type, direction, quality, entry, swing_lo, swing_hi,
#              checklist, holding_days, pattern_target (optional)}

def _setup_pullback_uptrend(ctx):
    """
    Pullback in Uptrend (Trend Continuation) — highest edge IDX setup.
    Weekly up + Daily EMA stack + price pulled back to EMA20/swing support.
    """
    price = ctx["price"]; ema20 = ctx["ema20"]; ema50 = ctx["ema50"]
    ema100 = ctx["ema100"]; ema200 = ctx["ema200"]; atr = ctx["atr"]
    rsi = ctx["rsi"]; vol_ratio = ctx["vol_ratio"]
    wk = ctx["mtf_data"].get("Weekly") if ctx.get("mtf_data") else None
    support = ctx["support"]

    checklist = []

    # 1. Weekly uptrend
    wk_up = False
    if wk and wk.get("price") and wk.get("ema20"):
        wk_up = wk["price"] > wk["ema20"] and wk.get("macd_hist", 0) >= 0
    checklist.append(("Weekly uptrend (price>EMA20 & MACD≥0)", wk_up, ""))

    # 2. Daily EMA stack bullish
    ema_stack = ema20 > ema50 > ema100 and price > ema20
    checklist.append(("Daily EMA stack bullish (20>50>100, price>EMA20)",
                      ema_stack, f"{ema20:,.0f} > {ema50:,.0f} > {ema100:,.0f}"))

    # 3. Price above EMA200 (long-term uptrend)
    above_200 = price > ema200
    checklist.append(("Di atas EMA200 (major uptrend)", above_200, ""))

    # 4. Pullback zone: price within 1.2 ATR above EMA20 OR near swing support
    near_ema20 = 0 <= (price - ema20) <= atr * 1.2
    nearest_sup = max([s for s in support if s < price], default=None)
    near_sup = nearest_sup is not None and (price - nearest_sup) <= atr * 1.5
    in_pullback = near_ema20 or near_sup
    detail_pb = "EMA20" if near_ema20 else (f"S={nearest_sup:,.0f}" if near_sup else "no")
    checklist.append(("Di zona pullback (EMA20/support ≤1.5 ATR)",
                      in_pullback, detail_pb))

    # 5. RSI cooled: 38-62 (tidak overbought, sudah dari puncak)
    rsi_ok = 38 <= rsi <= 62
    checklist.append((f"RSI cooled 38-62 (now {rsi})", rsi_ok, ""))

    # 6. Not overselling: recent volume didn't explode downside
    # volume today not showing panic (vol_ratio < 2.5)
    vol_healthy = vol_ratio <= 2.5
    checklist.append(("Volume sehat (tidak panic-dump)", vol_healthy,
                      f"{vol_ratio}x avg"))

    # 7. ADX trending
    adx_trend = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 trending (now {ctx['adx']})", adx_trend, ""))

    # 8. IHSG regime not bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG regime tidak bear", regime_ok, ctx.get("regime", "")))

    passed = sum(1 for _, ok, _ in checklist if ok)
    total = len(checklist)
    quality = int(passed / total * 100)

    # Minimum required: weekly up + EMA stack + in_pullback + above_200
    hard_ok = wk_up and ema_stack and in_pullback and above_200
    if not hard_ok:
        return None

    # Swing low from recent 20 bars
    df = ctx["df"]
    swing_lo = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.97
    swing_hi = float(df["High"].squeeze().iloc[-30:].max()) if "High" in df.columns else price * 1.05

    return {
        "setup_type": "Pullback-Uptrend",
        "setup_name": "Pullback in Uptrend",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(ema20, 0),
        "entry_zone_hi": round(min(price, ema20 + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (5, 15),
    }


def _setup_breakout_volume(ctx):
    """Breakout + Volume — range/squeeze break dengan konfirmasi volume."""
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    bb_width = ctx.get("bb_width", 0); bb_width_avg = ctx.get("bb_width_avg", 0)
    resist = ctx["resist"]; support = ctx["support"]
    df = ctx["df"]
    close = df["Close"].squeeze()

    checklist = []

    # 1. Was in squeeze/consolidation (BB width < avg*0.8 in last 5-10 bars, now expanding)
    was_squeeze = False
    if bb_width_avg > 0 and len(close) >= 10:
        # cek 5-10 bar lalu
        try:
            bb_u_series, bb_l_series, bb_m_series = calc_bb(close)
            past_width = ((bb_u_series - bb_l_series) / bb_m_series.replace(0, np.nan) * 100).iloc[-10:-3]
            was_squeeze = past_width.mean() < bb_width_avg * 0.85
        except Exception:
            was_squeeze = bb_width < bb_width_avg * 0.85
    checklist.append(("Sebelumnya konsolidasi/squeeze", was_squeeze,
                      f"BBw={bb_width:.1f}% vs avg {bb_width_avg:.1f}%"))

    # 2. Breakout ke atas resistance terdekat atau upper BB
    last_close = _safe_float(close.iloc[-1])
    prev_high_20 = float(df["High"].squeeze().iloc[-20:-1].max()) if "High" in df.columns else last_close
    breakout = last_close > prev_high_20 * 1.002  # 0.2% margin
    checklist.append((f"Close > high 20 bar (Rp {prev_high_20:,.0f})", breakout, ""))

    # 3. Volume surge ≥ 1.5x
    vol_surge = vol_ratio >= 1.5
    checklist.append((f"Volume surge ≥ 1.5x (now {vol_ratio}x)", vol_surge, ""))

    # 4. ADX rising and >18
    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 (now {ctx['adx']})", adx_ok, ""))

    # 5. Above EMA50 (not a random pop)
    above_ema50 = price > ctx["ema50"]
    checklist.append(("Di atas EMA50", above_ema50, ""))

    # 6. IHSG regime supportive
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    # 7. Weekly not bearish
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) < wk.get("ema20", 0) and wk.get("macd_hist", 0) < 0)
    checklist.append(("Weekly tidak bearish", wk_ok, ""))

    # 8. No major resistance within 2% above
    nearest_r_above = min([r for r in resist if r > price], default=None)
    no_block = nearest_r_above is None or (nearest_r_above - price) / price > 0.02
    checklist.append(("Tidak ada resistance ≤2% di atas",
                      no_block,
                      f"R={nearest_r_above:,.0f}" if nearest_r_above else "clear"))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Hard requirements — above_ema50 dibuang dari hard req supaya counter-trend
    # breakout (price breakout 20-day high tapi masih di bawah EMA50) tetap bisa fire.
    # EMA50 tetap ada di checklist sebagai quality hit.
    if not (breakout and vol_surge):
        return None

    swing_lo = prev_high_20  # breakout level = new support
    # Pattern target: measured move = range height projected
    range_low_20 = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.95
    range_height = prev_high_20 - range_low_20
    pattern_target = price + range_height if range_height > 0 else None

    # Trigger bar: first close yg break above prev_high_20 dalam last 5 bar
    _trigger_ago = 0
    for _i in range(1, min(6, len(close))):
        if _safe_float(close.iloc[-_i]) > prev_high_20 * 1.002:
            _trigger_ago = _i - 1
        else:
            break

    return {
        "setup_type": "Breakout-Volume",
        "setup_name": "Breakout + Volume",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(prev_high_20, 0),
        "entry_zone_hi": round(min(price, prev_high_20 + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": None,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (10, 30),
        "trigger_bar_ago": _trigger_ago,
    }


def _setup_golden_cross_fresh(ctx):
    """EMA20 crosses above EMA50 in last 5 bars — trend initiation."""
    price = ctx["price"]; ema20 = ctx["ema20"]; ema50 = ctx["ema50"]
    atr = ctx["atr"]
    df = ctx["df"]; close = df["Close"].squeeze()

    if len(close) < 60:
        return None

    # Compute ema20/50 series last 10 bars
    ema20_s = close.ewm(span=20, adjust=False).mean()
    ema50_s = close.ewm(span=50, adjust=False).mean()
    # Check if crossed in last 5 bars
    fresh_cross = False
    cross_bar_idx = None
    for i in range(1, 6):
        if i + 1 > len(ema20_s):
            break
        curr = _safe_float(ema20_s.iloc[-i]) > _safe_float(ema50_s.iloc[-i])
        prev = _safe_float(ema20_s.iloc[-i - 1]) > _safe_float(ema50_s.iloc[-i - 1])
        if curr and not prev:
            fresh_cross = True
            cross_bar_idx = i
            break

    if not fresh_cross:
        return None

    checklist = []
    checklist.append((f"EMA20 cross di atas EMA50 ({cross_bar_idx} bar lalu)",
                      True, ""))
    checklist.append(("Price > EMA20 > EMA50", price > ema20 > ema50, ""))
    checklist.append(("MACD histogram positif",
                      ctx.get("macd_hist", 0) > 0, ""))
    checklist.append((f"ADX ≥18 trending ({ctx['adx']})",
                      ctx["adx"] >= 18, ""))
    checklist.append((f"Volume uptick ({ctx['vol_ratio']}x)",
                      ctx["vol_ratio"] >= 1.0, ""))
    checklist.append(("IHSG tidak bear",
                      "BEAR" not in ctx.get("regime", "").upper(), ""))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) < wk.get("ema20", 0))
    checklist.append(("Weekly tidak bearish", wk_ok, ""))
    checklist.append(("Di atas EMA200 (long-term uptrend)",
                      price > ctx["ema200"], ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (price > ema20 > ema50):
        return None

    swing_lo = ema50  # SL below EMA50
    swing_hi = float(df["High"].squeeze().iloc[-50:].max()) if "High" in df.columns else price * 1.1

    return {
        "setup_type": "Golden-Cross",
        "setup_name": "Golden Cross Fresh",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(ema20, 0),
        "entry_zone_hi": round(min(price, ema20 + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (10, 25),
        # Trigger: bar dimana EMA20 cross di atas EMA50
        "trigger_bar_ago": cross_bar_idx - 1 if cross_bar_idx else 0,
    }


def _setup_reversal_support(ctx):
    """Reversal from Support — bullish divergence + oversold + strong candle."""
    price = ctx["price"]; atr = ctx["atr"]; rsi = ctx["rsi"]
    support = ctx["support"]
    divergence = ctx.get("divergence", "")
    strong_bull = ctx.get("strong_bull_candle", False)
    mfi = ctx.get("mfi", 50); cmf = ctx.get("cmf", 0)
    df = ctx["df"]

    # Nearest support
    nearest_sup = max([s for s in support if s < price], default=None)
    if nearest_sup is None:
        return None

    at_support = (price - nearest_sup) <= atr * 1.0

    checklist = []
    checklist.append((f"Price di support (Rp {nearest_sup:,.0f})",
                      at_support,
                      f"Δ={((price-nearest_sup)/atr):.1f} ATR"))
    checklist.append((f"RSI oversold/low ({rsi})",
                      rsi < 38, ""))
    checklist.append(("Bullish RSI divergence",
                      bool(divergence and "BULLISH" in divergence), ""))
    checklist.append(("Strong bullish candle (Hammer/Engulfing)",
                      strong_bull, ""))
    checklist.append((f"MFI oversold ({mfi})",
                      mfi < 35, ""))
    checklist.append((f"CMF improving ({cmf:+.3f})",
                      cmf > -0.1, ""))
    # Weekly not downtrend (avoid catching falling knife)
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) < wk.get("ema20", 0) and
                     wk.get("macd_hist", 0) < 0)
    checklist.append(("Weekly bukan strong downtrend", wk_ok, ""))
    checklist.append(("IHSG tidak bear",
                      "BEAR" not in ctx.get("regime", "").upper(), ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Hard requirement: at support + (oversold OR bullish divergence)
    hard_ok = at_support and (rsi < 38 or "BULLISH" in (divergence or ""))
    if not hard_ok:
        return None

    swing_lo = nearest_sup
    # Target: mid of recent range or EMA50
    ema50 = ctx["ema50"]
    swing_hi = max(ema50, float(df["High"].squeeze().iloc[-30:].max())) if "High" in df.columns else price * 1.08

    return {
        "setup_type": "Reversal-Support",
        "setup_name": "Reversal from Support",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(nearest_sup, 0),
        "entry_zone_hi": round(min(price * 1.005, nearest_sup + 1.0 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (5, 15),
    }


def _setup_ichimoku_break(ctx):
    """Ichimoku Cloud Breakout — price breaks above Kumo + Tenkan>Kijun."""
    price = ctx["price"]
    atr = ctx["atr"]
    ichi = ctx.get("ichi") or {}
    df = ctx["df"]

    above_cloud = ichi.get("above_cloud") is True
    in_cloud = ichi.get("in_cloud") is True
    tk_bull = ichi.get("tk_bull", False)

    if not above_cloud:
        return None

    checklist = []
    checklist.append(("Price di atas Kumo cloud", above_cloud, ""))
    checklist.append(("Tenkan > Kijun (TK cross bullish)", tk_bull, ""))
    checklist.append(("MACD histogram positif",
                      ctx.get("macd_hist", 0) > 0, ""))
    checklist.append((f"ADX ≥20 ({ctx['adx']})",
                      ctx["adx"] >= 20, ""))
    checklist.append((f"Volume uptick ({ctx['vol_ratio']}x)",
                      ctx["vol_ratio"] >= 1.0, ""))
    checklist.append(("Price > EMA50",
                      price > ctx["ema50"], ""))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = wk.get("price", 0) >= wk.get("ema20", 0)
    checklist.append(("Weekly selaras (price ≥ EMA20)", wk_ok, ""))
    checklist.append(("IHSG tidak bear",
                      "BEAR" not in ctx.get("regime", "").upper(), ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not tk_bull:
        return None

    kijun = ichi.get("kijun", price * 0.97)
    swing_lo = kijun  # SL below Kijun
    swing_hi = float(df["High"].squeeze().iloc[-50:].max()) if "High" in df.columns else price * 1.1

    return {
        "setup_type": "Ichimoku-Break",
        "setup_name": "Ichimoku Cloud Breakout",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(kijun, 0),
        "entry_zone_hi": round(min(price, kijun + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (15, 30),
    }


def _setup_cup_handle(ctx):
    """Cup & Handle Breakout — leverage existing detect_cup_handle()."""
    df = ctx["df"]; close = df["Close"].squeeze()
    try:
        peaks, troughs = find_peaks_troughs(close, order=7)
        cup = detect_cup_handle(close, troughs, peaks)
    except Exception:
        cup = None
    if cup is None:
        return None

    price = ctx["price"]
    atr = ctx["atr"]
    rim = cup.get("rim", price)
    confirmed = cup.get("confirmed", False)

    checklist = []
    checklist.append((f"Cup & Handle terdeteksi (depth {cup['depth_pct']}%)",
                      True, ""))
    checklist.append(("Pattern confirmed (price ≥ rim)",
                      confirmed, f"rim Rp {rim:,.0f}"))
    checklist.append((f"Volume uptick ({ctx['vol_ratio']}x)",
                      ctx["vol_ratio"] >= 1.2, ""))
    checklist.append(("Price > EMA50",
                      price > ctx["ema50"], ""))
    checklist.append(("Handle ada (koreksi kecil)",
                      cup.get("has_handle", False), ""))
    checklist.append(("IHSG tidak bear",
                      "BEAR" not in ctx.get("regime", "").upper(), ""))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = wk.get("price", 0) >= wk.get("ema20", 0)
    checklist.append(("Weekly selaras", wk_ok, ""))
    checklist.append((f"ADX ≥18 ({ctx['adx']})",
                      ctx["adx"] >= 18, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not confirmed:
        return None

    bottom = cup.get("bottom_val", price * 0.95)
    return {
        "setup_type": "CupHandle",
        "setup_name": "Cup & Handle Breakout",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(rim, 0),
        "entry_zone_hi": round(min(price, rim + 0.5 * atr), 0),
        "swing_lo": cup.get("handle_low") or bottom,
        "swing_hi": None,
        "pattern_target": cup.get("target"),
        "checklist": checklist,
        "holding_days": (15, 40),
    }


def _setup_flag_continuation(ctx):
    """Flag/Pennant Continuation — leverage existing detect_flag_pennant()."""
    df = ctx["df"]; close = df["Close"].squeeze()
    try:
        peaks, troughs = find_peaks_troughs(close, order=7)
        flag = detect_flag_pennant(close, peaks, troughs)
    except Exception:
        flag = None
    if flag is None or flag.get("type") != "bullish":
        return None

    price = ctx["price"]
    atr = ctx["atr"]

    checklist = []
    checklist.append((f"{flag['pattern']} terdeteksi (pole {flag['pole_pct']}%)",
                      True, ""))
    checklist.append(("Volume uptick (breakout confirm)",
                      ctx["vol_ratio"] >= 1.2, f"{ctx['vol_ratio']}x"))
    checklist.append(("Price > EMA20",
                      price > ctx["ema20"], ""))
    checklist.append(("MACD histogram positif",
                      ctx.get("macd_hist", 0) > 0, ""))
    checklist.append((f"ADX trending ({ctx['adx']})",
                      ctx["adx"] >= 18, ""))
    checklist.append(("IHSG tidak bear",
                      "BEAR" not in ctx.get("regime", "").upper(), ""))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = wk.get("price", 0) >= wk.get("ema20", 0)
    checklist.append(("Weekly selaras", wk_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Swing low = lowest trough in flag
    flag_troughs_val = flag.get("troughs_val", [])
    swing_lo = min(flag_troughs_val) if flag_troughs_val else price * 0.97

    return {
        "setup_type": "Flag-Continuation",
        "setup_name": flag["pattern"],
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(price - 0.3 * atr, 0),
        "entry_zone_hi": round(price, 0),
        "swing_lo": swing_lo,
        "swing_hi": None,
        "pattern_target": flag.get("target"),
        "checklist": checklist,
        "holding_days": (5, 20),
    }


def _setup_weakness_recovery(ctx):
    """
    Weakness Recovery — Buy on Weakness dikonfirmasi Golden Cross.
    Saham koreksi ke zona support, penjual exhausted, lalu EMA20 cross EMA50
    ke atas (dalam 7 bar). Double confirmation: support hold + momentum turning.
    High-conviction setup, lebih kuat dari Golden Cross atau BoW sendiri-sendiri.
    """
    price    = ctx["price"]
    ema20    = ctx["ema20"]
    ema50    = ctx["ema50"]
    ema100   = ctx["ema100"]
    ema200   = ctx["ema200"]
    atr      = ctx["atr"]
    rsi      = ctx["rsi"]
    vol_ratio = ctx["vol_ratio"]
    df       = ctx["df"]
    close    = df["Close"].squeeze()
    support  = ctx["support"]

    if len(close) < 25:
        return None

    # ── 1. Weakness: harga turun ≥5% dari high 20-bar ──────────────────
    high_20  = float(df["High"].squeeze().iloc[-21:-1].max()) if "High" in df.columns else price
    depth_pct = (high_20 - price) / high_20 * 100 if high_20 > 0 else 0
    has_weakness = depth_pct >= 5.0

    # ── 2. Fresh Golden Cross dalam 7 bar terakhir ──────────────────────
    ema20_s = close.ewm(span=20, adjust=False).mean()
    ema50_s = close.ewm(span=50, adjust=False).mean()
    fresh_cross = False
    cross_bar = None
    for i in range(1, 8):
        if i + 1 > len(ema20_s):
            break
        curr = _safe_float(ema20_s.iloc[-i]) > _safe_float(ema50_s.iloc[-i])
        prev = _safe_float(ema20_s.iloc[-i-1]) > _safe_float(ema50_s.iloc[-i-1])
        if curr and not prev:
            fresh_cross = True
            cross_bar = i
            break

    # Hard requirements — tanpa keduanya, setup tidak valid
    if not (has_weakness and fresh_cross):
        return None

    # ── 3. Harga tidak collapsed: di atas EMA100 ───────────────────────
    above_ema100 = price > ema100

    # ── 4. Volume exhaustion selama fase turun ─────────────────────────
    # Cek 3 red candle terakhir sebelum cross — volume harus < avg 20-bar
    avg_vol_20 = _safe_float(df["Volume"].squeeze().iloc[-20:].mean()) if "Volume" in df.columns else 0
    recent_vols = df["Volume"].squeeze().iloc[-6:-1].tolist() if "Volume" in df.columns else []
    recent_closes = close.iloc[-6:-1].tolist()
    recent_opens  = df["Open"].squeeze().iloc[-6:-1].tolist() if "Open" in df.columns else recent_closes
    red_vols = [v for v, c, o in zip(recent_vols, recent_closes, recent_opens) if c < o]
    vol_exhaustion = (sum(red_vols) / len(red_vols) < avg_vol_20 * 0.9) if red_vols else False

    # ── 5. Swing low selama weakness — jadi SL reference ───────────────
    weakness_lo = float(df["Low"].squeeze().iloc[-21:-1].min()) if "Low" in df.columns else price * 0.95

    # ── Checklist ───────────────────────────────────────────────────────
    checklist = []
    checklist.append((
        f"Koreksi {depth_pct:.1f}% dari high 20-bar (≥5%)",
        has_weakness, f"high={high_20:,.0f} → now={price:,.0f}"
    ))
    checklist.append((
        f"Fresh Golden Cross EMA20×EMA50 ({cross_bar} bar lalu)",
        True, ""
    ))
    checklist.append((
        "Price > EMA20 > EMA50 (confirmed cross)",
        price > ema20 > ema50, ""
    ))
    checklist.append((
        "Di atas EMA100 (belum collapse)",
        above_ema100, f"EMA100={ema100:,.0f}"
    ))
    checklist.append((
        "Volume exhaustion pada fase turun",
        vol_exhaustion, "penjual menipis"
    ))
    checklist.append((
        f"RSI 35–58 (ada ruang naik, now {rsi})",
        35 <= rsi <= 58, ""
    ))
    checklist.append((
        f"CMF membaik ({ctx.get('cmf', 0):+.3f})",
        ctx.get("cmf", 0) > -0.1, ""
    ))
    checklist.append((
        "Di atas EMA200 (major uptrend)",
        price > ema200, ""
    ))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) < wk.get("ema20", 0) and
                     wk.get("macd_hist", 0) < 0)
    checklist.append(("Weekly tidak strong bearish", wk_ok, ""))
    checklist.append((
        f"Volume cross uptick ({vol_ratio}x)",
        vol_ratio >= 1.0, ""
    ))
    checklist.append((
        "IHSG tidak bear",
        "BEAR" not in ctx.get("regime", "").upper(), ""
    ))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Bonus: makin dalam koreksi + makin fresh cross = makin kuat sinyalnya
    if depth_pct >= 10:
        quality = min(100, quality + 5)
    if cross_bar <= 2:
        quality = min(100, quality + 5)

    # TP1 = high sebelum koreksi (mean reversion penuh)
    # TP2 = 1.5× measured move dari depth
    measured_move = high_20 - weakness_lo
    pattern_target = round(weakness_lo + measured_move * 1.5, 0)

    return {
        "setup_type":    "Weakness-Recovery",
        "setup_name":    "Weakness Recovery",
        "direction":     "bullish",
        "quality":       quality,
        "entry":         price,
        "entry_zone_lo": round(weakness_lo + atr * 0.3, 0),
        "entry_zone_hi": round(min(price, weakness_lo + atr * 0.3 + 0.5 * atr), 0),
        "swing_lo":      weakness_lo,
        "swing_hi":      high_20,
        "pattern_target": pattern_target,
        "checklist":     checklist,
        "holding_days":  (7, 25),
        "depth_pct":     round(depth_pct, 1),
    }


def _setup_donchian_breakout(ctx):
    """
    Donchian 20/55 Breakout — Turtle-style classic trend follower.
    Close > highest close dalam 20 (System 1) atau 55 (System 2) bar.
    Core trend-following setup: buy breakout, trail dengan Chandelier.
    """
    price = ctx["price"]; atr = ctx["atr"]
    df = ctx["df"]; close = df["Close"].squeeze()
    vol_ratio = ctx["vol_ratio"]
    trend_state = ctx.get("trend_profile", {}).get("state", "RANGE")

    if len(close) < 60:
        return None

    # Donchian channels
    donch_hi_20 = float(close.iloc[-21:-1].max())   # exclude today
    donch_lo_20 = float(close.iloc[-21:-1].min())
    donch_hi_55 = float(close.iloc[-56:-1].max()) if len(close) >= 56 else donch_hi_20
    donch_lo_55 = float(close.iloc[-56:-1].min()) if len(close) >= 56 else donch_lo_20

    # Is this a breakout today?
    last_close = _safe_float(close.iloc[-1])
    broke_20 = last_close > donch_hi_20
    broke_55 = last_close > donch_hi_55

    if not broke_20:
        return None

    # Channel width (% of price) — filter tight ranges yg sering false
    channel_width_pct = (donch_hi_20 - donch_lo_20) / donch_lo_20 * 100 if donch_lo_20 > 0 else 0

    checklist = []
    checklist.append((
        f"Close > 20-day Donchian high (Rp {donch_hi_20:,.0f})",
        broke_20, ""
    ))
    checklist.append((
        f"Close > 55-day Donchian high (Rp {donch_hi_55:,.0f})",
        broke_55, "System 2 breakout" if broke_55 else "only S1"
    ))
    # Channel must have reasonable width (avoid tight chop false breakouts)
    width_ok = channel_width_pct >= 3.0
    checklist.append((
        f"Channel width ≥3% ({channel_width_pct:.1f}%)",
        width_ok, "avoid tight false breakout"
    ))
    # Volume confirmation
    vol_ok = vol_ratio >= 1.2
    checklist.append((
        f"Volume ≥1.2x avg ({vol_ratio}x)",
        vol_ok, ""
    ))
    # Trend profile — informational, bukan hard blocker.
    # Donchian breakout SELAMA downtrend = classic Turtle reversal entry.
    # Hanya block STRONG_DOWNTREND murni (belum ada bukti reversal) & RANGE kacau.
    trend_ok = trend_state not in ("STRONG_DOWNTREND", "RANGE")
    trend_fresh = trend_state in (
        "LATE_DOWNTREND", "EARLY_UPTREND", "STRONG_UPTREND", "WEAK_UPTREND"
    )
    checklist.append((
        f"Trend profile supportive ({ctx.get('trend_profile', {}).get('label', 'N/A')})",
        trend_fresh, ""
    ))
    # ADX trending
    adx_ok = ctx["adx"] >= 20
    checklist.append((f"ADX ≥20 trending ({ctx['adx']})", adx_ok, ""))
    # Above EMA50
    above_ema50 = price > ctx["ema50"]
    checklist.append(("Di atas EMA50", above_ema50, ""))
    # IHSG not bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))
    # Weekly not bearish
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) < wk.get("ema20", 0) and
                     wk.get("macd_hist", 0) < 0)
    checklist.append(("Weekly tidak bearish", wk_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Bonus quality kalau System 2 (55-bar) breakout — lebih kuat
    if broke_55:
        quality = min(100, quality + 5)

    # Hard requirements
    if not (broke_20 and width_ok and vol_ok and trend_ok):
        return None

    # Swing low untuk SL = 10-day Donchian low (Turtle rule)
    donch_lo_10 = float(close.iloc[-11:-1].min()) if len(close) >= 11 else donch_lo_20
    swing_lo = donch_lo_10
    # Pattern target: channel width projected upward (measured move)
    pattern_target = price + (donch_hi_20 - donch_lo_20) * 0.8

    setup_name = "Donchian-55 Breakout (Turtle S2)" if broke_55 else "Donchian-20 Breakout (Turtle S1)"

    # Trigger bar: first bar yg close > donch_hi_20 dalam last 5 bar
    _trigger_ago = 0
    for _i in range(1, min(6, len(close))):
        if _safe_float(close.iloc[-_i]) > donch_hi_20:
            _trigger_ago = _i - 1
        else:
            break

    return {
        "setup_type": "Donchian-Break",
        "setup_name": setup_name,
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(donch_hi_20, 0),
        "entry_zone_hi": round(min(price, donch_hi_20 + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": None,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (15, 45),  # trend-following = longer holds
        "trigger_bar_ago": _trigger_ago,
    }


# ── NEW TREND-FOLLOWING BULLISH SETUPS ────────────────────────────────────────

def _setup_ema200_bounce(ctx):
    """
    EMA200 Bounce — Harga koreksi ke area EMA200 lalu bouncing.
    Setup instituasional: EMA200 = level support jangka panjang yang kuat.
    """
    price = ctx["price"]; ema50 = ctx["ema50"]; ema200 = ctx["ema200"]
    atr = ctx["atr"]; rsi = ctx["rsi"]; vol_ratio = ctx["vol_ratio"]
    df = ctx["df"]; close = df["Close"].squeeze()

    checklist = []

    # 1. Pernah di atas EMA200 secara signifikan (bukan saham yang memang di bawah)
    above_200_recently = False
    if len(close) >= 60:
        above_200_recently = any(
            _safe_float(close.iloc[i]) > ema200 * 1.05
            for i in range(-60, -5)
        )
    checklist.append(("Pernah di atas EMA200+5% (60 bar)", above_200_recently, ""))

    # 2. Harga dekat EMA200 (dalam 2 ATR)
    near_ema200 = 0 <= (price - ema200) <= atr * 2.0
    checklist.append((f"Harga dekat EMA200 ±2ATR (EMA200={ema200:,.0f})",
                      near_ema200, f"gap={price - ema200:+.0f}"))

    # 3. Harga di atas EMA200 (tidak break down)
    above_ema200 = price >= ema200 * 0.99
    checklist.append(("Harga di atas EMA200 (±1%)", above_ema200, ""))

    # 4. EMA50 > EMA200 (golden cross terkonfirmasi)
    ema_ok = ema50 > ema200
    checklist.append(("EMA50 > EMA200 (GC area)", ema_ok, ""))

    # 5. RSI cooled (koreksi cukup dalam)
    rsi_ok = rsi <= 52
    checklist.append((f"RSI ≤52 (koreksi, now {rsi})", rsi_ok, ""))

    # 6. Volume konfirmasi bounce
    vol_ok = vol_ratio >= 1.0
    checklist.append((f"Volume ≥1x avg ({vol_ratio}x)", vol_ok, ""))

    # 7. Bullish reversal candle
    bull_candle = ctx.get("strong_bull_candle", False)
    checklist.append(("Bullish reversal candle (hammer/engulfing)", bull_candle, ""))

    # 8. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Hard requirements
    if not (near_ema200 and above_ema200 and above_200_recently):
        return None

    swing_lo = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.97
    swing_hi = float(df["High"].squeeze().iloc[-60:].max()) if "High" in df.columns else price * 1.1

    return {
        "setup_type": "EMA200-Bounce",
        "setup_name": "EMA200 Bounce (Institutional Support)",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(ema200, 0),
        "entry_zone_hi": round(min(price, ema200 + 1.0 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (7, 20),
    }


def _setup_supertrend_flip(ctx):
    """
    Supertrend Flip Bullish — Supertrend baru ganti dari bearish ke bullish (≤5 bar).
    Sinyal direction change yang jelas + konfirmasi volume.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    st_bull = ctx.get("st_bull", False); st_line = ctx.get("st_line", 0)

    if not st_bull:
        return None  # Supertrend harus sudah bullish

    # Deteksi flip: gunakan _st_series dari ctx (pre-computed, no lookahead)
    st_series = ctx.get("_st_series")
    flip_bar = None
    if st_series is not None and len(st_series) >= 3:
        for k in range(1, min(7, len(st_series))):
            try:
                curr = int(st_series.iloc[-k])
                prev = int(st_series.iloc[-k - 1])
                if curr == 1 and prev == -1:
                    flip_bar = k
                    break
            except Exception:
                break
    if flip_bar is None:
        return None  # Tidak ada flip baru

    checklist = []

    # 1. Flip fresh (≤5 bar lalu)
    flip_fresh = flip_bar <= 5
    checklist.append((f"Supertrend flip bullish ≤5 bar ({flip_bar} bar lalu)", flip_fresh, ""))

    # 2. Volume konfirmasi saat flip
    vol_ok = vol_ratio >= 1.3
    checklist.append((f"Volume ≥1.3x saat flip ({vol_ratio}x)", vol_ok, ""))

    # 3. Harga di atas Supertrend line
    above_st = price > st_line
    checklist.append((f"Harga > Supertrend line (Rp {st_line:,.0f})", above_st, ""))

    # 4. ADX mulai naik
    adx_ok = ctx["adx"] >= 15
    checklist.append((f"ADX ≥15 ({ctx['adx']})", adx_ok, ""))

    # 5. RSI tidak overbought
    rsi_ok = ctx["rsi"] <= 70
    checklist.append((f"RSI ≤70 ({ctx['rsi']})", rsi_ok, ""))

    # 6. Harga di atas EMA20
    above_ema20 = price > ctx["ema20"]
    checklist.append(("Harga di atas EMA20", above_ema20, ""))

    # 7. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (flip_fresh and vol_ok and above_st):
        return None

    df = ctx["df"]
    swing_lo = st_line  # SL di bawah supertrend line
    swing_hi = float(df["High"].squeeze().iloc[-30:].max()) if "High" in df.columns else price * 1.08

    return {
        "setup_type": "Supertrend-Flip",
        "setup_name": f"Supertrend Flip Bullish ({flip_bar}b ago)",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(st_line, 0),
        "entry_zone_hi": round(min(price, st_line + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (7, 25),
        # Trigger: bar dimana ST flip dari bearish → bullish
        "trigger_bar_ago": flip_bar - 1 if flip_bar else 0,
    }


def _setup_bb_squeeze_breakout(ctx):
    """
    BB Squeeze Breakout — BB menyempit (squeeze) lalu harga break ke atas upper BB.
    Sinyal 'ledakan' setelah konsolidasi. Trend filter: di atas EMA50.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    bb_upper = ctx.get("bb_upper", 0)
    bb_width = ctx.get("bb_width", 0); bb_width_avg = ctx.get("bb_width_avg", 0)
    ema50 = ctx["ema50"]

    checklist = []

    # 1. BB squeeze (width < 80% dari rata-rata 50-bar)
    squeeze_ok = bb_width_avg > 0 and bb_width < bb_width_avg * 0.8
    checklist.append((f"BB squeeze (width {bb_width:.1f} < avg×0.8={bb_width_avg*0.8:.1f})",
                      squeeze_ok, ""))

    # 2. Harga break di atas upper BB
    break_ok = price >= bb_upper * 0.995
    checklist.append((f"Harga ≥ upper BB (Rp {bb_upper:,.0f})", break_ok, ""))

    # 3. Trend filter: di atas EMA50
    above_ema50 = price > ema50
    checklist.append(("Di atas EMA50 (trend filter)", above_ema50, ""))

    # 4. Volume surge
    vol_ok = vol_ratio >= 1.5
    checklist.append((f"Volume surge ≥1.5x ({vol_ratio}x)", vol_ok, ""))

    # 5. ADX trending
    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_ok, ""))

    # 6. RSI tidak extreme overbought
    rsi_ok = ctx["rsi"] <= 78
    checklist.append((f"RSI ≤78 ({ctx['rsi']})", rsi_ok, ""))

    # 7. CMF positif
    cmf_ok = ctx.get("cmf", 0) > 0
    checklist.append((f"CMF positif ({ctx.get('cmf', 0):.3f})", cmf_ok, ""))

    # 8. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (squeeze_ok and break_ok and above_ema50 and vol_ok):
        return None

    df = ctx["df"]
    swing_lo = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.97
    swing_hi = float(df["High"].squeeze().iloc[-20:].max()) if "High" in df.columns else price * 1.08
    pattern_target = round(price + bb_width, 0)  # projected: width squeeze

    return {
        "setup_type": "BB-Squeeze-Break",
        "setup_name": "BB Squeeze Breakout",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(bb_upper, 0),
        "entry_zone_hi": round(min(price, bb_upper + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (5, 15),
    }


def _setup_52week_high_breakout(ctx):
    """
    52-Week High Breakout — Harga break di atas high 252 bar terakhir.
    Momentum murni: tidak ada overhead resistance, price discovery zone.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    df = ctx["df"]; close = df["Close"].squeeze()

    if len(close) < 60:
        return None

    lookback = min(252, len(close) - 1)
    high_n = float(close.iloc[-lookback - 1:-1].max())  # exclude today

    checklist = []

    # 1. Break N-bar high
    broke_high = price >= high_n
    checklist.append((f"Break {lookback}-bar high (Rp {high_n:,.0f})", broke_high, ""))

    # 2. Volume surge (conviction)
    vol_ok = vol_ratio >= 1.5
    checklist.append((f"Volume surge ≥1.5x ({vol_ratio}x)", vol_ok, ""))

    # 3. ADX trending
    adx_ok = ctx["adx"] >= 20
    checklist.append((f"ADX ≥20 ({ctx['adx']})", adx_ok, ""))

    # 4. Di atas EMA50 & EMA200
    above_ema50 = price > ctx["ema50"]
    above_ema200 = price > ctx["ema200"]
    checklist.append(("Di atas EMA50", above_ema50, ""))
    checklist.append(("Di atas EMA200", above_ema200, ""))

    # 5. RSI momentum zone (tidak exhausted)
    rsi_ok = 45 <= ctx["rsi"] <= 82
    checklist.append((f"RSI 45-82 (momentum, now {ctx['rsi']})", rsi_ok, ""))

    # 6. CMF positif
    cmf_ok = ctx.get("cmf", 0) > 0
    checklist.append((f"CMF positif ({ctx.get('cmf', 0):.3f})", cmf_ok, ""))

    # 7. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (broke_high and vol_ok):
        return None

    swing_lo = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.96
    # Pattern target: measured move dari 20-bar range
    if "Low" in df.columns:
        range_20 = float(close.iloc[-21:-1].max()) - float(df["Low"].squeeze().iloc[-21:-1].min())
    else:
        range_20 = 2 * atr
    pattern_target = price + range_20 * 0.8

    # Trigger bar: first close yg break 52W high dalam last 5 bar
    _trigger_ago = 0
    for _i in range(1, min(6, len(close))):
        if _safe_float(close.iloc[-_i]) >= high_n:
            _trigger_ago = _i - 1
        else:
            break

    return {
        "setup_type": "52W-High-Break",
        "setup_name": f"{lookback}-Bar High Breakout (Price Discovery)",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(high_n, 0),
        "entry_zone_hi": round(min(price, high_n + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": None,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (10, 30),
        "trigger_bar_ago": _trigger_ago,
    }


def _setup_inside_bar_breakout(ctx):
    """
    Inside Bar Breakout — Bar kemarin inside range bar sebelumnya (mother bar),
    lalu hari ini breakout di atas mother bar high. Trend filter: di atas EMA50.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    ema50 = ctx["ema50"]; df = ctx["df"]

    if len(df) < 5:
        return None

    try:
        high_s = df["High"].squeeze()
        low_s  = df["Low"].squeeze()
        # bar[-3] = mother bar, bar[-2] = inside bar, bar[-1] = today
        inside_hi = _safe_float(high_s.iloc[-2])
        inside_lo = _safe_float(low_s.iloc[-2])
        mother_hi = _safe_float(high_s.iloc[-3])
        mother_lo = _safe_float(low_s.iloc[-3])
    except Exception:
        return None

    is_inside  = inside_hi <= mother_hi and inside_lo >= mother_lo
    broke_out  = price >= mother_hi * 0.998   # breakout di atas mother bar high

    checklist = []

    # 1. Inside bar pattern valid
    checklist.append(("Inside bar (bar[-2] dalam range bar[-3])", is_inside, ""))

    # 2. Breakout di atas mother bar high hari ini
    checklist.append((f"Break mother bar high (Rp {mother_hi:,.0f})", broke_out, ""))

    # 3. Trend filter: di atas EMA50
    above_ema50 = price > ema50
    checklist.append(("Di atas EMA50 (trend filter)", above_ema50, ""))

    # 4. Volume pada breakout
    vol_ok = vol_ratio >= 1.3
    checklist.append((f"Volume ≥1.3x saat breakout ({vol_ratio}x)", vol_ok, ""))

    # 5. ADX
    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_ok, ""))

    # 6. RSI tidak overbought
    rsi_ok = ctx["rsi"] <= 72
    checklist.append((f"RSI ≤72 ({ctx['rsi']})", rsi_ok, ""))

    # 7. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (is_inside and broke_out and above_ema50):
        return None

    swing_lo    = inside_lo   # SL di bawah inside bar low
    mother_range = mother_hi - mother_lo
    pattern_target = price + mother_range   # measured move
    swing_hi = float(high_s.iloc[-30:].max()) if len(high_s) >= 30 else price * 1.08

    return {
        "setup_type": "Inside-Bar-Break",
        "setup_name": "Inside Bar Breakout",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(mother_hi, 0),
        "entry_zone_hi": round(min(price, mother_hi + 0.3 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (3, 10),
    }


def _setup_accumulation_zone(ctx):
    """
    Accumulation Zone — Sideways di atas EMA50 dengan OBV naik + CMF positif.
    Smart money masuk diam-diam sebelum breakout. Pre-breakout entry.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    ema50 = ctx["ema50"]; ema20 = ctx["ema20"]
    cmf = ctx.get("cmf", 0); mfi = ctx.get("mfi", 50)
    df = ctx["df"]

    checklist = []

    # 1. Trend filter: di atas EMA50
    above_ema50 = price > ema50
    checklist.append(("Di atas EMA50 (trend filter)", above_ema50, ""))

    # 2. Sideways: ADX rendah (konsolidasi)
    adx_low = ctx["adx"] <= 25
    checklist.append((f"ADX ≤25 (sideways, now {ctx['adx']})", adx_low, ""))

    # 3. CMF positif (akumulasi / inflow)
    cmf_ok = cmf > 0.05
    checklist.append((f"CMF > 0.05 (inflow, now {cmf:.3f})", cmf_ok, ""))

    # 4. MFI moderate (tidak overbought, tidak dumping)
    mfi_ok = 30 <= mfi <= 65
    checklist.append((f"MFI 30-65 ({mfi})", mfi_ok, ""))

    # 5. Harga dekat EMA20 (dalam zona)
    near_ema20 = abs(price - ema20) <= atr * 1.0
    checklist.append((f"Harga dekat EMA20 (±1ATR, EMA20={ema20:,.0f})", near_ema20, ""))

    # 6. RSI netral (bukan overbought)
    rsi_ok = ctx["rsi"] <= 60
    checklist.append((f"RSI ≤60 ({ctx['rsi']})", rsi_ok, ""))

    # 7. OBV naik (smart money masuk)
    try:
        obv = calc_obv(df)
        obv_up = _safe_float(obv.iloc[-1]) > _safe_float(obv.iloc[-10])
    except Exception:
        obv_up = False
    checklist.append(("OBV naik dalam 10 bar (akumulasi)", obv_up, ""))

    # 8. IHSG tidak bear
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (above_ema50 and adx_low and cmf_ok):
        return None

    swing_lo = float(df["Low"].squeeze().iloc[-20:].min()) if "Low" in df.columns else price * 0.97
    resist   = ctx.get("resist", [])
    resists_above = sorted([r for r in resist if r > price])
    pattern_target = resists_above[0] if resists_above else price + 2.5 * atr
    swing_hi = float(df["High"].squeeze().iloc[-30:].max()) if "High" in df.columns else price * 1.08

    return {
        "setup_type": "Accumulation-Zone",
        "setup_name": "Accumulation Zone (Pre-Breakout)",
        "direction": "bullish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(ema20 - 0.3 * atr, 0),
        "entry_zone_hi": round(min(price, ema20 + 0.5 * atr), 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (7, 20),
    }


def _setup_vcp(ctx):
    """
    VCP (Volatility Contraction Pattern) — Mark Minervini.
    Serangkaian kontraksi harga yang makin mengecil (depth & range makin sempit)
    di atas EMA50, volume mengering, lalu breakout dari pivot tertinggi.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    ema50 = ctx["ema50"]; ema200 = ctx["ema200"]
    df = ctx["df"]

    if len(df) < 60:
        return None

    try:
        close = df["Close"].squeeze()
        high_s = df["High"].squeeze()
        low_s  = df["Low"].squeeze()
        vol_s  = df["Volume"].squeeze() if "Volume" in df.columns else None
    except Exception:
        return None

    # ── 1. Deteksi 3 kontraksi dalam 60 bar terakhir ────────────────────
    # Bagi 60 bar ke 3 window masing-masing 20 bar, hitung depth tiap window
    n = min(60, len(close))
    w = n // 3
    contractions = []
    for i in range(3):
        seg_hi = float(high_s.iloc[-(n - i*w): -(i*w) if i > 0 else None].max())
        seg_lo = float(low_s.iloc[-(n - i*w): -(i*w) if i > 0 else None].min())
        depth = (seg_hi - seg_lo) / seg_hi * 100 if seg_hi > 0 else 0
        contractions.append(depth)
    # Kontraksi makin mengecil: depth[0] > depth[1] > depth[2] (terbaru = terkecil)
    contracting = (contractions[0] > contractions[1] > contractions[2]
                   and contractions[2] < contractions[0] * 0.65)

    checklist = []
    checklist.append((
        f"3 kontraksi mengecil ({contractions[0]:.1f}% → {contractions[1]:.1f}% → {contractions[2]:.1f}%)",
        contracting, "depth tiap fase makin kecil"
    ))

    # ── 2. Pivot: breakout dari high 10-bar terakhir (tightest contraction) ──
    pivot = float(high_s.iloc[-11:-1].max())
    broke_pivot = price >= pivot * 0.998
    checklist.append((f"Breakout dari pivot {pivot:,.0f}", broke_pivot, ""))

    # ── 3. Volume mengering selama kontraksi ────────────────────────────
    vol_dry = False
    if vol_s is not None and len(vol_s) >= 40:
        vol_early = float(vol_s.iloc[-40:-20].mean())
        vol_late  = float(vol_s.iloc[-20:].mean())
        vol_dry   = vol_late < vol_early * 0.85 if vol_early > 0 else False
    checklist.append(("Volume mengering selama kontraksi (late < 85% early)", vol_dry, ""))

    # ── 4. Volume surge saat breakout ───────────────────────────────────
    vol_surge = vol_ratio >= 1.5
    checklist.append((f"Volume surge ≥1.5x saat breakout ({vol_ratio}x)", vol_surge, ""))

    # ── 5. Di atas EMA50 selama kontraksi ───────────────────────────────
    above_ema50 = price > ema50
    checklist.append(("Price > EMA50 (trend filter)", above_ema50, ""))

    # ── 6. Di atas EMA200 (uptrend mayor) ───────────────────────────────
    above_ema200 = price > ema200
    checklist.append(("Price > EMA200 (major uptrend)", above_ema200, ""))

    # ── 7. Kontraksi terkecil ≤ 10% (tight base) ────────────────────────
    tight_base = contractions[2] <= 10.0
    checklist.append((f"Base terakhir ketat ≤10% ({contractions[2]:.1f}%)", tight_base, ""))

    # ── 8. ADX mulai naik (momentum building) ───────────────────────────
    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_ok, ""))

    # ── 9. IHSG tidak bear ──────────────────────────────────────────────
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    # Hard requirements
    if not (contracting and broke_pivot and vol_surge and above_ema50):
        return None

    # Bonus: makin tight base = makin kuat
    if tight_base:
        quality = min(100, quality + 5)
    if above_ema200:
        quality = min(100, quality + 5)

    swing_lo = float(low_s.iloc[-20:].min())
    # Measured move: projected dari depth kontraksi pertama
    pattern_target = round(price + (contractions[0] / 100) * price * 0.5, 0)
    swing_hi = float(high_s.iloc[-60:].max())

    return {
        "setup_type":    "VCP",
        "setup_name":    f"VCP Breakout ({contractions[2]:.1f}% base)",
        "direction":     "bullish",
        "quality":       quality,
        "entry":         price,
        "entry_zone_lo": round(pivot, 0),
        "entry_zone_hi": round(min(price, pivot + 0.3 * atr), 0),
        "swing_lo":      swing_lo,
        "swing_hi":      swing_hi,
        "pattern_target": pattern_target,
        "checklist":     checklist,
        "holding_days":  (10, 30),
    }


def _setup_flat_base(ctx):
    """
    Flat Base — O'Neil / CAN SLIM style.
    Konsolidasi ketat (<15% depth) selama ≥5 minggu (≥25 bar) dekat N-bar high,
    volume mengering, lalu breakout dari base high pada volume.
    """
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    ema50 = ctx["ema50"]; ema200 = ctx["ema200"]
    df = ctx["df"]

    if len(df) < 40:
        return None

    try:
        close = df["Close"].squeeze()
        high_s = df["High"].squeeze()
        low_s  = df["Low"].squeeze()
        vol_s  = df["Volume"].squeeze() if "Volume" in df.columns else None
    except Exception:
        return None

    # ── 1. Base window: 25–40 bar terakhir ──────────────────────────────
    base_n = min(40, len(close) - 1)
    base_hi = float(high_s.iloc[-base_n:-1].max())
    base_lo = float(low_s.iloc[-base_n:-1].min())
    base_depth = (base_hi - base_lo) / base_hi * 100 if base_hi > 0 else 100

    # Flat = depth < 15%
    is_flat = base_depth < 15.0
    checklist = []
    checklist.append((f"Base ketat < 15% (depth {base_depth:.1f}%)", is_flat,
                      f"hi={base_hi:,.0f} lo={base_lo:,.0f}"))

    # ── 2. Near prior high — base di dekat N-bar high ───────────────────
    high_prior = float(high_s.iloc[-120:-base_n].max()) if len(high_s) >= base_n + 10 else base_hi
    near_high = base_hi >= high_prior * 0.85
    checklist.append((f"Base dekat prior high (≥85%, prior={high_prior:,.0f})", near_high, ""))

    # ── 3. Breakout dari base high ───────────────────────────────────────
    broke_base = price >= base_hi * 0.998
    checklist.append((f"Breakout dari base high Rp {base_hi:,.0f}", broke_base, ""))

    # ── 4. Volume mengering selama base ─────────────────────────────────
    vol_dry = False
    if vol_s is not None and len(vol_s) >= base_n + 10:
        vol_pre  = float(vol_s.iloc[-(base_n + 10):-base_n].mean())
        vol_base = float(vol_s.iloc[-base_n:].mean())
        vol_dry  = vol_base < vol_pre * 0.80 if vol_pre > 0 else False
    checklist.append(("Volume mengering selama base (< 80% pre-base)", vol_dry, ""))

    # ── 5. Volume surge saat breakout ───────────────────────────────────
    vol_surge = vol_ratio >= 1.4
    checklist.append((f"Volume surge ≥1.4x saat breakout ({vol_ratio}x)", vol_surge, ""))

    # ── 6. Price > EMA50 ────────────────────────────────────────────────
    above_ema50 = price > ema50
    checklist.append(("Price > EMA50", above_ema50, ""))

    # ── 7. Price > EMA200 ───────────────────────────────────────────────
    above_ema200 = price > ema200
    checklist.append(("Price > EMA200 (major uptrend)", above_ema200, ""))

    # ── 8. ADX ──────────────────────────────────────────────────────────
    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_ok, ""))

    # ── 9. RSI tidak overbought ──────────────────────────────────────────
    rsi_ok = ctx["rsi"] <= 80
    checklist.append((f"RSI ≤80 ({ctx['rsi']})", rsi_ok, ""))

    # ── 10. IHSG tidak bear ─────────────────────────────────────────────
    regime_ok = "BEAR" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bear", regime_ok, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (is_flat and broke_base and vol_surge and above_ema50):
        return None

    # Bonus: sangat ketat = high conviction
    if base_depth < 8.0:
        quality = min(100, quality + 8)
    if above_ema200:
        quality = min(100, quality + 5)

    swing_lo = base_lo
    # Pattern target: base depth diproyeksikan ke atas dari breakout
    pattern_target = round(base_hi + (base_hi - base_lo), 0)
    swing_hi = float(high_s.iloc[-120:].max()) if len(high_s) >= 120 else price * 1.1

    return {
        "setup_type":    "Flat-Base",
        "setup_name":    f"Flat Base Breakout ({base_depth:.1f}% / {base_n}b)",
        "direction":     "bullish",
        "quality":       quality,
        "entry":         price,
        "entry_zone_lo": round(base_hi, 0),
        "entry_zone_hi": round(min(price, base_hi + 0.4 * atr), 0),
        "swing_lo":      swing_lo,
        "swing_hi":      swing_hi,
        "pattern_target": pattern_target,
        "checklist":     checklist,
        "holding_days":  (15, 40),
    }


# ── BEARISH SETUPS ─────────────────────────────────────────────────────────────

def _setup_rejection_downtrend(ctx):
    """Rejection at Resistance in Downtrend (bearish pullback)."""
    price = ctx["price"]; ema20 = ctx["ema20"]; ema50 = ctx["ema50"]
    ema200 = ctx["ema200"]; atr = ctx["atr"]; rsi = ctx["rsi"]
    resist = ctx["resist"]
    wk = ctx["mtf_data"].get("Weekly") if ctx.get("mtf_data") else None

    checklist = []

    wk_down = False
    if wk and wk.get("price") and wk.get("ema20"):
        wk_down = wk["price"] < wk["ema20"] and wk.get("macd_hist", 0) <= 0
    checklist.append(("Weekly downtrend (price<EMA20 & MACD≤0)", wk_down, ""))

    ema_stack = ema20 < ema50 and price < ema20
    checklist.append(("Daily EMA stack bearish (EMA20<EMA50, price<EMA20)",
                      ema_stack, ""))

    below_200 = price < ema200
    checklist.append(("Di bawah EMA200", below_200, ""))

    nearest_r = min([r for r in resist if r > price], default=None)
    near_ema20 = 0 <= (ema20 - price) <= atr * 1.2
    near_r = nearest_r is not None and (nearest_r - price) <= atr * 1.5
    in_pullback = near_ema20 or near_r
    checklist.append(("Di zona bounce (EMA20/resistance)", in_pullback,
                      "EMA20" if near_ema20 else (f"R={nearest_r:,.0f}" if near_r else "no")))

    rsi_ok = 38 <= rsi <= 62
    checklist.append((f"RSI recovered 38-62 (now {rsi})", rsi_ok, ""))

    adx_trend = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_trend, ""))

    regime_ok = "BULL" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bull", regime_ok, ""))

    strong_bear = ctx.get("strong_bear_candle", False)
    checklist.append(("Strong bear candle (Engulfing/Shooting Star)",
                      strong_bear, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    hard_ok = wk_down and ema_stack and in_pullback and below_200
    if not hard_ok:
        return None

    df = ctx["df"]
    swing_hi = float(df["High"].squeeze().iloc[-20:].max()) if "High" in df.columns else price * 1.03
    swing_lo = float(df["Low"].squeeze().iloc[-30:].min()) if "Low" in df.columns else price * 0.95

    return {
        "setup_type": "Rejection-Downtrend",
        "setup_name": "Rejection in Downtrend",
        "direction": "bearish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(price, 0),
        "entry_zone_hi": round(ema20, 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (5, 15),
    }


def _setup_breakdown_volume(ctx):
    """Breakdown from Support with Volume."""
    price = ctx["price"]; atr = ctx["atr"]; vol_ratio = ctx["vol_ratio"]
    support = ctx["support"]; resist = ctx["resist"]
    df = ctx["df"]; close = df["Close"].squeeze()

    checklist = []

    last_close = _safe_float(close.iloc[-1])
    prev_low_20 = float(df["Low"].squeeze().iloc[-20:-1].min()) if "Low" in df.columns else last_close
    breakdown = last_close < prev_low_20 * 0.998
    checklist.append((f"Close < low 20 bar (Rp {prev_low_20:,.0f})", breakdown, ""))

    vol_surge = vol_ratio >= 1.5
    checklist.append((f"Volume surge ≥ 1.5x ({vol_ratio}x)", vol_surge, ""))

    adx_ok = ctx["adx"] >= 18
    checklist.append((f"ADX ≥18 ({ctx['adx']})", adx_ok, ""))

    below_ema50 = price < ctx["ema50"]
    checklist.append(("Di bawah EMA50", below_ema50, ""))

    below_ema200 = price < ctx["ema200"]
    checklist.append(("Di bawah EMA200", below_ema200, ""))

    regime_ok = "BULL" not in ctx.get("regime", "").upper()
    checklist.append(("IHSG tidak bull", regime_ok, ""))

    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) > wk.get("ema20", 0) and
                     wk.get("macd_hist", 0) > 0)
    checklist.append(("Weekly tidak bullish", wk_ok, ""))

    nearest_s_below = max([s for s in support if s < price], default=None)
    no_floor = nearest_s_below is None or (price - nearest_s_below) / price > 0.02
    checklist.append(("Tidak ada support ≤2% di bawah", no_floor, ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    if not (breakdown and vol_surge and below_ema50):
        return None

    swing_hi = prev_low_20  # breakdown level = new resistance
    range_high_20 = float(df["High"].squeeze().iloc[-20:].max()) if "High" in df.columns else price * 1.05
    range_height = range_high_20 - prev_low_20
    pattern_target = price - range_height if range_height > 0 else None

    return {
        "setup_type": "Breakdown-Volume",
        "setup_name": "Breakdown + Volume",
        "direction": "bearish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(price, 0),
        "entry_zone_hi": round(prev_low_20, 0),
        "swing_lo": None,
        "swing_hi": swing_hi,
        "pattern_target": pattern_target,
        "checklist": checklist,
        "holding_days": (10, 30),
    }


def _setup_reversal_resistance(ctx):
    """Reversal from Resistance — bearish divergence + overbought + rejection."""
    price = ctx["price"]; atr = ctx["atr"]; rsi = ctx["rsi"]
    resist = ctx["resist"]
    divergence = ctx.get("divergence", "")
    strong_bear = ctx.get("strong_bear_candle", False)
    mfi = ctx.get("mfi", 50); cmf = ctx.get("cmf", 0)
    df = ctx["df"]

    nearest_r = min([r for r in resist if r > price], default=None)
    if nearest_r is None:
        return None

    at_resist = (nearest_r - price) <= atr * 1.0

    checklist = []
    checklist.append((f"Price di resistance (Rp {nearest_r:,.0f})",
                      at_resist,
                      f"Δ={((nearest_r-price)/atr):.1f} ATR"))
    checklist.append((f"RSI overbought ({rsi})", rsi > 62, ""))
    checklist.append(("Bearish RSI divergence",
                      bool(divergence and "BEARISH" in divergence), ""))
    checklist.append(("Strong bear candle (Engulfing/Shooting Star)",
                      strong_bear, ""))
    checklist.append((f"MFI overbought ({mfi})", mfi > 65, ""))
    checklist.append((f"CMF weakening ({cmf:+.3f})", cmf < 0.1, ""))
    wk = ctx.get("mtf_data", {}).get("Weekly")
    wk_ok = True
    if wk:
        wk_ok = not (wk.get("price", 0) > wk.get("ema20", 0) and
                     wk.get("macd_hist", 0) > 0)
    checklist.append(("Weekly bukan strong uptrend", wk_ok, ""))
    checklist.append(("IHSG tidak bull",
                      "BULL" not in ctx.get("regime", "").upper(), ""))

    passed = sum(1 for _, ok, _ in checklist if ok)
    quality = int(passed / len(checklist) * 100)

    hard_ok = at_resist and (rsi > 62 or "BEARISH" in (divergence or ""))
    if not hard_ok:
        return None

    swing_hi = nearest_r
    ema50 = ctx["ema50"]
    swing_lo = min(ema50, float(df["Low"].squeeze().iloc[-30:].min())) if "Low" in df.columns else price * 0.92

    return {
        "setup_type": "Reversal-Resistance",
        "setup_name": "Reversal from Resistance",
        "direction": "bearish",
        "quality": quality,
        "entry": price,
        "entry_zone_lo": round(price * 0.995, 0),
        "entry_zone_hi": round(nearest_r, 0),
        "swing_lo": swing_lo,
        "swing_hi": swing_hi,
        "checklist": checklist,
        "holding_days": (5, 15),
    }


# ── MAIN DISPATCHER ────────────────────────────────────────────────────────────

