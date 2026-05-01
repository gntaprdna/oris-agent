"""core.swing_helpers — Scoring helpers untuk swing setups

Helper fungsi yang dipakai oleh swing setup detectors:
- _rsi_score_adaptive(): RSI scoring adaptif per regime
- _calc_relative_strength(): kekuatan relatif vs sektor
- _detect_ara_arb(): deteksi ARA/ARB
- _detect_recent_gap(): deteksi gap harga
- _calc_position_size(): position sizing
- _classify_trend_profile(): trend profiling
- _calc_trendiness_score(): skor "trendiness"
- _chandelier_trail(): trailing stop chandelier
- _swing_sltp(): SL/TP calculator

Tidak ada Discord dependency.
"""
SEKTOR_MAP = {}
from .data import _safe_float, get_df

def _rsi_score_adaptive(rsi_v, regime_str):
    """RSI scoring adaptive berdasar market regime IHSG."""
    r = (regime_str or "").upper()
    if "BULL" in r:
        if rsi_v < 40: return 1.0
        elif rsi_v < 50: return 0.5
        elif rsi_v > 80: return -1.0
        elif rsi_v > 70: return -0.3
        else: return 0
    elif "BEAR" in r:
        if rsi_v < 20: return 0.3
        elif rsi_v < 30: return 0
        elif rsi_v > 60: return -1.0
        elif rsi_v > 50: return -0.5
        else: return -0.2
    else:
        if rsi_v < 30: return 1.0
        elif rsi_v < 45: return 0.5
        elif rsi_v > 70: return -1.0
        elif rsi_v > 55: return -0.5
        else: return 0


# ═══════════════════════════════════════════════════════════════════════════════
# SWING SETUP ENGINE v2.0 — Setup-based technical analysis for IDX swing trading
# ═══════════════════════════════════════════════════════════════════════════════
# Philosophy: identify specific swing setups with statistical edge in IDX market,
# score each by its own checklist, pick the highest-quality one. More actionable
# than generic "sum-of-indicators" scoring.
#
# Supported setups (ordered by typical edge in IDX):
#   BULLISH: Pullback-in-Uptrend, Breakout+Volume, Golden Cross Fresh,
#            Reversal-from-Support, Ichimoku Cloud Breakout,
#            Cup & Handle, Flag/Pennant Continuation
#   BEARISH: Rejection-in-Downtrend, Breakdown+Volume, Reversal-from-Resistance
#
# IDX-specific context: foreign flow proxy, ARA/ARB awareness, sector relative
# strength, recent gap detection, position sizing.
# ═══════════════════════════════════════════════════════════════════════════════

# Default config untuk swing setup (user bisa override lewat command di masa depan)
SWING_DEFAULT_CAPITAL   = 50_000_000   # Rp 50 juta
SWING_DEFAULT_RISK_PCT  = 0.01         # 1% per trade
SWING_MIN_QUALITY       = 60           # quality minimum supaya setup dianggap valid
SWING_STRONG_QUALITY    = 80           # threshold untuk "STRONG BUY/SELL"


# ── IDX-SPECIFIC HELPERS ──────────────────────────────────────────────────────

def _get_sector_for_code(code):
    """Return sector name (lowercase key) untuk kode saham, atau None."""
    code_u = code.upper().replace(".JK", "")
    return next((k for k, v in SEKTOR_MAP.items() if code_u in v), None)


def _calc_relative_strength(code, period_days=20):
    """
    Relative strength stock vs sektornya.
    Return dict dengan stock_return, sector_avg, rs_diff, label.
    """
    sector = _get_sector_for_code(code)
    if sector is None:
        return {"stock_return": 0.0, "sector_avg": 0.0, "rs_diff": 0.0,
                "label": "N/A", "sector": None}

    peer_codes = [c for c in SEKTOR_MAP[sector] if c.upper() != code.upper().replace(".JK", "")]
    if not peer_codes:
        return {"stock_return": 0.0, "sector_avg": 0.0, "rs_diff": 0.0,
                "label": "N/A", "sector": sector}

    def _period_return(c):
        try:
            _df = get_df(c, "3mo", "1d")
            if _df is None or len(_df) < period_days + 1:
                return None
            _cl = _df["Close"].squeeze()
            _p0 = _safe_float(_cl.iloc[-(period_days + 1)])
            _p1 = _safe_float(_cl.iloc[-1])
            if _p0 <= 0:
                return None
            return (_p1 - _p0) / _p0 * 100
        except Exception:
            return None

    stock_ret = _period_return(code)
    if stock_ret is None:
        return {"stock_return": 0.0, "sector_avg": 0.0, "rs_diff": 0.0,
                "label": "N/A", "sector": sector}

    peer_rets = [_period_return(c) for c in peer_codes[:6]]  # cap 6 peers utk speed
    peer_rets = [r for r in peer_rets if r is not None]
    if not peer_rets:
        return {"stock_return": round(stock_ret, 2), "sector_avg": 0.0,
                "rs_diff": 0.0, "label": "N/A", "sector": sector}

    sector_avg = sum(peer_rets) / len(peer_rets)
    rs_diff = stock_ret - sector_avg
    if rs_diff >= 3:
        label = "🟢 LEADER"
    elif rs_diff >= 0:
        label = "🟡 IN-LINE"
    elif rs_diff >= -3:
        label = "🟠 LAGGARD"
    else:
        label = "🔴 WEAK"
    return {
        "stock_return": round(stock_ret, 2),
        "sector_avg": round(sector_avg, 2),
        "rs_diff": round(rs_diff, 2),
        "label": label,
        "sector": sector,
    }


def _detect_ara_arb(df):
    """
    Detect apakah kemarin/hari ini kena ARA (auto-reject atas) atau ARB (auto-reject bawah).
    Aturan IDX (simplified):
      - ARA: +20% (big cap) s/d +35% (low price) — pakai +20% sebagai trigger konservatif
      - ARB: -7% konsisten (atau -20% tergantung aturan)
    Return dict dengan flags + last_pct.
    """
    if df is None or len(df) < 2:
        return {"post_ara": False, "post_arb": False, "yday_pct": 0.0, "note": None}
    close = df["Close"].squeeze()
    p_yday = _safe_float(close.iloc[-2]) if len(close) >= 2 else 0
    p_2day = _safe_float(close.iloc[-3]) if len(close) >= 3 else p_yday
    if p_2day <= 0:
        return {"post_ara": False, "post_arb": False, "yday_pct": 0.0, "note": None}
    yday_pct = (p_yday - p_2day) / p_2day * 100
    post_ara = yday_pct >= 20.0
    post_arb = yday_pct <= -6.5
    note = None
    if post_ara:
        note = f"⚠️ Kemarin ARA (+{yday_pct:.1f}%) — risiko profit-taking/gap-down"
    elif post_arb:
        note = f"⚠️ Kemarin ARB ({yday_pct:.1f}%) — panic selling, tunggu stabilisasi"
    return {"post_ara": post_ara, "post_arb": post_arb,
            "yday_pct": round(yday_pct, 2), "note": note}


def _detect_recent_gap(df, days=20, threshold=0.03):
    """Cek apakah ada gap up/down > threshold dalam N bar terakhir."""
    if df is None or len(df) < days + 1:
        return {"has_gap": False, "gaps": []}
    _open = df["Open"].squeeze() if "Open" in df.columns else None
    close = df["Close"].squeeze()
    if _open is None:
        return {"has_gap": False, "gaps": []}
    gaps = []
    for i in range(max(1, len(df) - days), len(df)):
        prev_close = _safe_float(close.iloc[i - 1])
        curr_open = _safe_float(_open.iloc[i])
        if prev_close <= 0:
            continue
        gap_pct = (curr_open - prev_close) / prev_close
        if abs(gap_pct) >= threshold:
            gaps.append({"bars_ago": len(df) - 1 - i,
                         "pct": round(gap_pct * 100, 1),
                         "direction": "up" if gap_pct > 0 else "down"})
    return {"has_gap": len(gaps) > 0, "gaps": gaps}


def _calc_position_size(capital, risk_pct, entry, sl):
    """
    Hitung position sizing berdasarkan fixed-risk per trade.
    shares = (capital * risk_pct) / (entry - sl)
    Round ke lot 100 lembar (standar IDX).
    """
    if entry <= 0 or sl <= 0 or entry <= sl:
        return {"shares": 0, "lots": 0, "size_value": 0, "size_pct": 0.0,
                "risk_amount": 0, "valid": False}
    risk_amount = capital * risk_pct
    risk_per_share = entry - sl
    shares_raw = risk_amount / risk_per_share
    lots = max(int(shares_raw // 100), 1)
    shares = lots * 100
    size_value = shares * entry
    size_pct = size_value / capital * 100 if capital > 0 else 0
    # Cap size supaya tidak lebih dari 20% capital (diversifikasi)
    valid = size_pct <= 20.0
    return {
        "shares": shares,
        "lots": lots,
        "size_value": round(size_value, 0),
        "size_pct": round(size_pct, 1),
        "risk_amount": round(risk_amount, 0),
        "valid": valid,
    }


# ── TREND PROFILE & TRENDINESS (per-emiten trend-following core) ──────────────

def _classify_trend_profile(df, atr_v, adx_v, ema20, ema50, ema100, ema200, price):
    """
    Klasifikasi STATE trend saham saat ini (per-emiten, bukan generik).
    Output:
      - 💪 STRONG_UPTREND   : trend kuat, riding phase
      - 📈 EARLY_UPTREND    : baru mulai, best RR entry
      - ⚠️ LATE_UPTREND     : overextended, rawan koreksi
      - ↔️ RANGE            : ADX lemah, EMA flat — hindari trend-following
      - 📉 EARLY_DOWNTREND / STRONG_DOWNTREND / LATE_DOWNTREND
    Return dict dengan state, label, details (slope, distance_atr, hh_count, hl_count).
    """
    close = df["Close"].squeeze()
    high = df["High"].squeeze() if "High" in df.columns else close
    low = df["Low"].squeeze() if "Low" in df.columns else close

    # EMA slope (% per bar, last 10 bars)
    ema20_s = close.ewm(span=20, adjust=False).mean()
    if len(ema20_s) >= 10:
        slope_pct = ((_safe_float(ema20_s.iloc[-1]) - _safe_float(ema20_s.iloc[-10])) /
                     _safe_float(ema20_s.iloc[-10]) * 100 / 10)
    else:
        slope_pct = 0.0

    # Distance from EMA200 in ATR units
    dist_atr = (price - ema200) / atr_v if atr_v > 0 else 0

    # Market structure: count HH/HL (bullish) vs LH/LL (bearish) in last 30 bars
    # Use simple pivot detection: local max/min dengan window 3
    hh_count = 0
    hl_count = 0
    lh_count = 0
    ll_count = 0
    n = len(close)
    if n >= 30:
        seg_hi = high.iloc[-30:].values
        seg_lo = low.iloc[-30:].values
        pivots_hi = []
        pivots_lo = []
        for i in range(2, len(seg_hi) - 2):
            if (seg_hi[i] > seg_hi[i-1] and seg_hi[i] > seg_hi[i-2] and
                seg_hi[i] > seg_hi[i+1] and seg_hi[i] > seg_hi[i+2]):
                pivots_hi.append(float(seg_hi[i]))
            if (seg_lo[i] < seg_lo[i-1] and seg_lo[i] < seg_lo[i-2] and
                seg_lo[i] < seg_lo[i+1] and seg_lo[i] < seg_lo[i+2]):
                pivots_lo.append(float(seg_lo[i]))
        # Count HH / LH
        for i in range(1, len(pivots_hi)):
            if pivots_hi[i] > pivots_hi[i-1]:
                hh_count += 1
            else:
                lh_count += 1
        for i in range(1, len(pivots_lo)):
            if pivots_lo[i] > pivots_lo[i-1]:
                hl_count += 1
            else:
                ll_count += 1

    # Hitung berapa bar EMA200 dilewati ke atas (untuk deteksi "fresh trend")
    days_above_200 = 0
    if len(close) >= 60:
        ema200_s = close.ewm(span=200, adjust=False).mean()
        for i in range(1, min(60, len(close))):
            if _safe_float(close.iloc[-i]) > _safe_float(ema200_s.iloc[-i]):
                days_above_200 += 1
            else:
                break

    # EMA alignment checks
    ema_bull_stack = ema20 > ema50 > ema100
    ema_bear_stack = ema20 < ema50 < ema100
    above_200 = price > ema200
    below_200 = price < ema200

    # ── Classification ────────────────────────────────────────────────
    state = "RANGE"
    label = "↔️ RANGE / NO TREND"

    if adx_v < 18 and abs(slope_pct) < 0.15:
        state = "RANGE"
        label = "↔️ RANGE / NO TREND"
    elif ema_bull_stack and above_200 and slope_pct > 0 and adx_v >= 18:
        # Uptrend — classify stage
        if dist_atr > 6.0:
            state = "LATE_UPTREND"
            label = "⚠️ LATE UPTREND"
        elif days_above_200 <= 20 and dist_atr < 3.0:
            state = "EARLY_UPTREND"
            label = "📈 EARLY UPTREND"
        else:
            state = "STRONG_UPTREND"
            label = "💪 STRONG UPTREND"
    elif ema_bear_stack and below_200 and slope_pct < 0 and adx_v >= 18:
        # Downtrend
        abs_dist = abs(dist_atr)
        if abs_dist > 6.0:
            state = "LATE_DOWNTREND"
            label = "⚠️ LATE DOWNTREND"
        elif abs_dist < 3.0:
            state = "EARLY_DOWNTREND"
            label = "📉 EARLY DOWNTREND"
        else:
            state = "STRONG_DOWNTREND"
            label = "📉 STRONG DOWNTREND"
    elif above_200 and slope_pct > 0:
        # Mild bullish bias (but not strong enough)
        state = "WEAK_UPTREND"
        label = "🟡 WEAK UPTREND"
    elif below_200 and slope_pct < 0:
        state = "WEAK_DOWNTREND"
        label = "🟡 WEAK DOWNTREND"

    return {
        "state": state,
        "label": label,
        "slope_pct": round(slope_pct, 3),
        "dist_atr": round(dist_atr, 2),
        "hh_count": hh_count,
        "hl_count": hl_count,
        "lh_count": lh_count,
        "ll_count": ll_count,
        "days_above_200": days_above_200,
        "adx": adx_v,
    }


def _calc_trendiness_score(df, lookback=126):
    """
    Historical trendiness score 0-100 (per-emiten karakter).
    Kombinasi:
      - Kaufman Efficiency Ratio (net move / total path)
      - Avg trend episode duration (berapa bar konsisten satu arah EMA20 vs EMA50)
    Saham "trendy" (BBCA, TLKM) biasanya score > 60.
    Saham choppy/sideways score < 30.
    """
    if df is None or len(df) < 30:
        return {"score": 50, "label": "N/A",
                "efficiency": 0.0, "avg_trend_len": 0, "note": "data kurang"}

    close = df["Close"].squeeze()
    n = min(lookback, len(close))
    seg = close.iloc[-n:]
    if len(seg) < 20:
        return {"score": 50, "label": "N/A",
                "efficiency": 0.0, "avg_trend_len": 0, "note": "data kurang"}

    # Kaufman Efficiency Ratio
    net_move = abs(_safe_float(seg.iloc[-1]) - _safe_float(seg.iloc[0]))
    total_path = float(seg.diff().abs().sum())
    efficiency = net_move / total_path if total_path > 0 else 0

    # Avg trend length via EMA20 vs EMA50 crossover episodes
    ema20_s = seg.ewm(span=20, adjust=False).mean()
    ema50_s = seg.ewm(span=50, adjust=False).mean()
    bull_regime = (ema20_s > ema50_s).astype(int)
    transitions = int(bull_regime.diff().abs().sum())
    num_episodes = transitions + 1
    avg_trend_len = len(seg) / num_episodes if num_episodes > 0 else len(seg)

    # Score: weighted kombinasi
    # efficiency 0.35+ = highly trendy, 0.1 = choppy
    eff_score = min(100, efficiency * 250)   # 0.4 → 100
    # avg_trend_len 30+ bars = trendy, 10 bars = choppy
    dur_score = min(100, avg_trend_len * 3)  # 33 bars → 100
    score = round(eff_score * 0.6 + dur_score * 0.4)

    if score >= 60:
        label = "🟢 TRENDY"
        note = "cocok utk trend-following"
    elif score >= 35:
        label = "🟡 MIXED"
        note = "trend intermitten, reduce size"
    else:
        label = "🔴 CHOPPY"
        note = "sideways dominan, hindari TF"

    return {
        "score": score,
        "label": label,
        "efficiency": round(efficiency, 3),
        "avg_trend_len": int(avg_trend_len),
        "note": note,
    }


def _chandelier_trail(df, atr_v, trend_state, direction="bullish", lookback=22):
    """
    Chandelier Exit trailing stop — state-adaptive multiplier.
    Long:  trail = highest_high[N] - mult * ATR
    Short: trail = lowest_low[N]  + mult * ATR
    Multiplier:
      STRONG_UPTREND  → looser (3.5 / 3.0 / 2.5)
      EARLY_UPTREND   → medium (3.0 / 2.5 / 2.0)
      LATE_UPTREND    → tighter (2.0 / 1.5 / 1.2) — tightening to lock profit
      default         → (2.5 / 2.0 / 1.5)
    Return dict: konservatif, normal, agresif + multipliers used.
    """
    if df is None or "High" not in df.columns or "Low" not in df.columns:
        return None

    mults = {
        "STRONG_UPTREND":    (3.5, 3.0, 2.5),
        "EARLY_UPTREND":     (3.0, 2.5, 2.0),
        "LATE_UPTREND":      (2.0, 1.5, 1.2),
        "WEAK_UPTREND":      (2.5, 2.0, 1.5),
        "STRONG_DOWNTREND":  (3.5, 3.0, 2.5),
        "EARLY_DOWNTREND":   (3.0, 2.5, 2.0),
        "LATE_DOWNTREND":    (2.0, 1.5, 1.2),
        "WEAK_DOWNTREND":    (2.5, 2.0, 1.5),
        "RANGE":             (2.5, 2.0, 1.5),
    }
    mk, mn, ma = mults.get(trend_state, (2.5, 2.0, 1.5))

    if direction == "bullish":
        hh = float(df["High"].squeeze().iloc[-lookback:].max())
        return {
            "konservatif": round(hh - mk * atr_v, 0),
            "normal":      round(hh - mn * atr_v, 0),
            "agresif":     round(hh - ma * atr_v, 0),
            "anchor":      round(hh, 0),
            "mult_k": mk, "mult_n": mn, "mult_a": ma,
            "method": f"Chandelier {lookback}-bar HH",
        }
    else:
        ll = float(df["Low"].squeeze().iloc[-lookback:].min())
        return {
            "konservatif": round(ll + mk * atr_v, 0),
            "normal":      round(ll + mn * atr_v, 0),
            "agresif":     round(ll + ma * atr_v, 0),
            "anchor":      round(ll, 0),
            "mult_k": mk, "mult_n": mn, "mult_a": ma,
            "method": f"Chandelier {lookback}-bar LL",
        }


# ── SETUP-SPECIFIC SL/TP CALCULATOR ────────────────────────────────────────────

def _get_sl_caps() -> tuple[float, float]:
    """Baca (sl_max_atr_mult, sl_max_pct) dari prefs owner. Fallback (2.5, 6.0)."""
    try:
        from .prefs import get_owner_pref
        mult = float(get_owner_pref("sl_max_atr_mult", 2.5))
        pct  = float(get_owner_pref("sl_max_pct",      6.0))
        return mult, pct
    except Exception:
        return 2.5, 6.0


# ── TP1 sizing constants (hard-coded) ─────────────────────────────────────────
# Pakai resistance teknikal dulu (atau support buat bearish) dalam range ini.
# Di luar range: fallback ke R multiple.
_TP1_MIN_R       = 1.5   # Min R:R buat TP1. Di bawah ini = resistance dianggap noise
_TP1_MAX_R       = 6.0   # Max R:R via resistance. Di atas ini = resistance terlalu jauh
_TP1_FALLBACK_R  = 2.0   # Kalau resistance out of range, default TP1 = 2R
_TP1_FAR_FALLBACK_R = 3.0  # Kalau resistance terlalu jauh, pakai 3R (masih optimistic)


def _swing_sltp(setup_type, direction, entry, atr_v, support, resist,
                swing_lo=None, swing_hi=None, pattern_target=None,
                entry_zone_lo=None, entry_zone_hi=None):
    """
    Hitung SL/TP berdasarkan jenis setup (bukan generic).

    Args:
        entry_zone_lo/hi: Kalau ada (pullback setup), SL akan divalidasi
            di luar zone (bullish: SL < zone_lo - 0.3×ATR, bearish: SL > zone_hi + 0.3×ATR).
            Ini mencegah SL invalid di antara zone dan current price.

    Return: dict dengan sl, tp1, tp2, rr, sl_reason, tp1_reason, tp2_reason.
    """
    result = {"sl": entry, "tp1": entry, "tp2": entry, "rr": 0.0,
              "sl_reason": "", "tp1_reason": "", "tp2_reason": ""}

    supports_below = sorted([s for s in support if s < entry], reverse=True)
    resists_above = sorted([r for r in resist if r > entry])

    if direction == "bullish":
        # ── Stop Loss ──────────────────────────────────────────────────────
        if setup_type in ("Pullback-Uptrend", "EMA50-Pullback"):
            # Below swing low OR 1.5 ATR, whichever tighter
            sl_swing = (swing_lo - 0.5 * atr_v) if swing_lo else entry - 1.5 * atr_v
            sl_atr = entry - 1.5 * atr_v
            result["sl"] = round(max(sl_swing, sl_atr), 0)
            result["sl_reason"] = f"Swing low - 0.5 ATR" if sl_swing >= sl_atr else f"Entry - 1.5 ATR"
        elif setup_type == "Breakout-Volume":
            # Below breakout level (use nearest support or 2% below entry)
            brk_level = supports_below[0] if supports_below else entry * 0.98
            result["sl"] = round(brk_level * 0.995, 0)
            result["sl_reason"] = f"Breakout support Rp {brk_level:,.0f}"
        elif setup_type == "Donchian-Break":
            # Turtle rule: SL = 10-day Donchian low (diteruskan via swing_lo)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = f"10-day Donchian low - 0.3 ATR (Turtle)"
        elif setup_type == "Reversal-Support":
            # Below support - 1 ATR (tight, we are catching the bottom)
            base = supports_below[0] if supports_below else entry - atr_v
            result["sl"] = round(base - atr_v, 0)
            result["sl_reason"] = f"Support - 1 ATR (invalidation)"
        elif setup_type == "Weakness-Recovery":
            # SL = di bawah swing low selama fase weakness − 0.3 ATR
            # swing_lo = lowest low selama 20-bar koreksi
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = f"Weakness low - 0.3 ATR (Rp {base:,.0f})"
        elif setup_type == "Golden-Cross":
            # Below EMA50 (we need EMA50 passed via swing_lo or calc separately)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.5 * atr_v, 0)
            result["sl_reason"] = f"Below EMA50 - 0.5 ATR"
        elif setup_type == "Ichimoku-Break":
            # Below cloud bottom (use swing_lo as proxy)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.5 * atr_v, 0)
            result["sl_reason"] = f"Below Kumo cloud"
        elif setup_type in ("CupHandle", "Flag-Continuation"):
            # Below pattern low
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = f"Below pattern low"
        elif setup_type == "EMA200-Bounce":
            # SL di bawah EMA200 (invalidation jika break down)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below swing low EMA200 area - 0.3 ATR"
        elif setup_type == "Supertrend-Flip":
            # SL di bawah Supertrend line (swing_lo = st_line)
            base = swing_lo if swing_lo else entry - 1.5 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below Supertrend line - 0.3 ATR"
        elif setup_type == "BB-Squeeze-Break":
            # SL di bawah swing low saat squeeze
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below squeeze swing low - 0.3 ATR"
        elif setup_type == "52W-High-Break":
            # SL di bawah breakout level (swing_lo = 20-day low)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below pre-breakout swing low - 0.3 ATR"
        elif setup_type == "Inside-Bar-Break":
            # SL di bawah inside bar low (swing_lo = inside_lo)
            base = swing_lo if swing_lo else entry - 1.5 * atr_v
            result["sl"] = round(base - 0.2 * atr_v, 0)
            result["sl_reason"] = "Below inside bar low - 0.2 ATR"
        elif setup_type == "Accumulation-Zone":
            # SL di bawah zona akumulasi low
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below accumulation zone low - 0.3 ATR"
        elif setup_type == "VCP":
            # SL di bawah swing low kontraksi terakhir (10-bar low) - 0.2 ATR
            base = swing_lo if swing_lo else entry - 1.5 * atr_v
            result["sl"] = round(base - 0.2 * atr_v, 0)
            result["sl_reason"] = "Below VCP contraction low - 0.2 ATR"
        elif setup_type == "Flat-Base":
            # SL di bawah base low - 0.3 ATR (keluar base = invalidasi)
            base = swing_lo if swing_lo else entry - 2 * atr_v
            result["sl"] = round(base - 0.3 * atr_v, 0)
            result["sl_reason"] = "Below flat base low - 0.3 ATR"
        else:
            result["sl"] = round(entry - 1.5 * atr_v, 0)
            result["sl_reason"] = "Entry - 1.5 ATR"

        # ── Safety cap: SL max distance = tighter of (atr_mult×ATR, pct×entry) ──
        # Configurable via /prefs set sl_max_atr_mult / sl_max_pct
        _sl_atr_mult, _sl_pct = _get_sl_caps()
        max_dist = min(_sl_atr_mult * atr_v, entry * _sl_pct / 100.0)
        min_sl = entry - max_dist
        if result["sl"] < min_sl:
            _orig = result["sl"]
            result["sl"] = round(min_sl, 0)
            result["sl_reason"] += f" (capped from Rp {_orig:,.0f} — max {_sl_pct:.1f}%)"

        # ── Zone validation: SL wajib di bawah entry zone (kalau pullback setup) ──
        # Mencegah SL invalid "di dalam" entry zone yang bikin SL > entry kalau
        # user limit-buy di zone_hi.
        if entry_zone_lo is not None and entry_zone_lo > 0:
            zone_floor = entry_zone_lo - 0.3 * atr_v
            if result["sl"] >= zone_floor:
                _orig = result["sl"]
                result["sl"] = round(zone_floor, 0)
                result["sl_reason"] += (
                    f" (adjusted below entry zone Rp {entry_zone_lo:,.0f})"
                )

        risk = entry - result["sl"]
        if risk <= 0:
            risk = atr_v  # fallback

        # ── Take Profits ──────────────────────────────────────────────────
        if setup_type == "Weakness-Recovery":
            # TP1 = pre-weakness high (mean reversion penuh — harga sebelum koreksi)
            # swing_hi di-pass sebagai high_20 dari detector
            tp1_target = swing_hi if swing_hi and swing_hi > entry else entry + risk * 1.5
            result["tp1"] = round(tp1_target, 0)
            result["tp1_reason"] = f"Pre-weakness high Rp {tp1_target:,.0f} (mean reversion)"
            # TP2 = 1.5× measured move (dari weakness_lo ke high_20, diproyeksikan)
            tp2_target = pattern_target if pattern_target and pattern_target > result["tp1"] \
                         else round(entry + risk * 3.0, 0)
            result["tp2"] = round(tp2_target, 0)
            result["tp2_reason"] = "1.5× measured move dari depth koreksi"
        else:
            # Generic TP untuk setup lain
            # TP1: prioritize resistance teknikal dalam range [1.5R, 6R]
            # Di luar range → fallback R multiple (2R dekat / 3R jauh)
            if resists_above and risk > 0:
                candidate = resists_above[0] * 0.995   # 0.5% di bawah R1
                dist_r    = (candidate - entry) / risk
                if _TP1_MIN_R <= dist_r <= _TP1_MAX_R:
                    result["tp1"]        = round(candidate, 0)
                    result["tp1_reason"] = (
                        f"Resistance Rp {resists_above[0]:,.0f} ({dist_r:.1f}R)"
                    )
                elif dist_r > _TP1_MAX_R:
                    result["tp1"]        = round(entry + risk * _TP1_FAR_FALLBACK_R, 0)
                    result["tp1_reason"] = (
                        f"{_TP1_FAR_FALLBACK_R:.0f}R (resistance Rp {resists_above[0]:,.0f} "
                        f"terlalu jauh, {dist_r:.1f}R)"
                    )
                else:
                    # dist_r < 1.5R → resistance dianggap noise, pakai fallback 2R
                    result["tp1"]        = round(entry + risk * _TP1_FALLBACK_R, 0)
                    result["tp1_reason"] = (
                        f"{_TP1_FALLBACK_R:.0f}R (resistance Rp {resists_above[0]:,.0f} "
                        f"terlalu dekat, {dist_r:.1f}R)"
                    )
            else:
                result["tp1"]        = round(entry + risk * _TP1_FALLBACK_R, 0)
                result["tp1_reason"] = f"{_TP1_FALLBACK_R:.0f}R (no resistance detected)"

            # TP2: 2R OR measured move from pattern / next resistance
            if pattern_target and pattern_target > result["tp1"]:
                result["tp2"] = round(pattern_target, 0)
                result["tp2_reason"] = "Pattern measured move"
            elif swing_hi and swing_hi > result["tp1"]:
                result["tp2"] = round(swing_hi * 0.995, 0)
                result["tp2_reason"] = f"Prior swing high Rp {swing_hi:,.0f}"
            elif len(resists_above) >= 2 and resists_above[1] > result["tp1"]:
                result["tp2"] = round(resists_above[1] * 0.995, 0)
                result["tp2_reason"] = f"R2 Rp {resists_above[1]:,.0f}"
            else:
                result["tp2"] = round(entry + risk * 2.5, 0)
                result["tp2_reason"] = "2.5R (ATR-based)"

        result["rr"] = round((result["tp1"] - entry) / risk, 2) if risk > 0 else 0

    else:  # bearish
        # ── Stop Loss (above pivot/resistance) ───────────────────────────
        if setup_type in ("Rejection-Downtrend", "Reversal-Resistance"):
            base = swing_hi if swing_hi else entry + 1.5 * atr_v
            result["sl"] = round(base + 0.5 * atr_v, 0)
            result["sl_reason"] = "Above swing high + 0.5 ATR"
        elif setup_type == "Breakdown-Volume":
            base = resists_above[0] if resists_above else entry * 1.02
            result["sl"] = round(base * 1.005, 0)
            result["sl_reason"] = f"Breakdown resistance Rp {base:,.0f}"
        else:
            result["sl"] = round(entry + 1.5 * atr_v, 0)
            result["sl_reason"] = "Entry + 1.5 ATR"

        # ── Safety cap (bearish): SL max distance di atas entry ──
        _sl_atr_mult, _sl_pct = _get_sl_caps()
        max_dist = min(_sl_atr_mult * atr_v, entry * _sl_pct / 100.0)
        max_sl = entry + max_dist
        if result["sl"] > max_sl:
            _orig = result["sl"]
            result["sl"] = round(max_sl, 0)
            result["sl_reason"] += f" (capped from Rp {_orig:,.0f} — max {_sl_pct:.1f}%)"

        # ── Zone validation (bearish): SL wajib di atas entry zone ──
        if entry_zone_hi is not None and entry_zone_hi > 0:
            zone_ceil = entry_zone_hi + 0.3 * atr_v
            if result["sl"] <= zone_ceil:
                _orig = result["sl"]
                result["sl"] = round(zone_ceil, 0)
                result["sl_reason"] += (
                    f" (adjusted above entry zone Rp {entry_zone_hi:,.0f})"
                )

        risk = result["sl"] - entry
        if risk <= 0:
            risk = atr_v

        # TP1 (bearish): prioritize support teknikal dalam range [1.5R, 6R]
        if supports_below and risk > 0:
            candidate = supports_below[0] * 1.005   # 0.5% di atas S1
            dist_r    = (entry - candidate) / risk
            if _TP1_MIN_R <= dist_r <= _TP1_MAX_R:
                result["tp1"]        = round(candidate, 0)
                result["tp1_reason"] = (
                    f"Support Rp {supports_below[0]:,.0f} ({dist_r:.1f}R)"
                )
            elif dist_r > _TP1_MAX_R:
                result["tp1"]        = round(entry - risk * _TP1_FAR_FALLBACK_R, 0)
                result["tp1_reason"] = (
                    f"{_TP1_FAR_FALLBACK_R:.0f}R (support Rp {supports_below[0]:,.0f} "
                    f"terlalu jauh, {dist_r:.1f}R)"
                )
            else:
                result["tp1"]        = round(entry - risk * _TP1_FALLBACK_R, 0)
                result["tp1_reason"] = (
                    f"{_TP1_FALLBACK_R:.0f}R (support Rp {supports_below[0]:,.0f} "
                    f"terlalu dekat, {dist_r:.1f}R)"
                )
        else:
            result["tp1"]        = round(entry - risk * _TP1_FALLBACK_R, 0)
            result["tp1_reason"] = f"{_TP1_FALLBACK_R:.0f}R (no support)"

        if pattern_target and pattern_target < result["tp1"]:
            result["tp2"] = round(pattern_target, 0)
            result["tp2_reason"] = "Pattern measured move"
        elif swing_lo and swing_lo < result["tp1"]:
            result["tp2"] = round(swing_lo * 1.005, 0)
            result["tp2_reason"] = f"Prior swing low Rp {swing_lo:,.0f}"
        elif len(supports_below) >= 2 and supports_below[1] < result["tp1"]:
            result["tp2"] = round(supports_below[1] * 1.005, 0)
            result["tp2_reason"] = f"S2 Rp {supports_below[1]:,.0f}"
        else:
            result["tp2"] = round(entry - risk * 2.5, 0)
            result["tp2_reason"] = "2.5R"

        result["rr"] = round((entry - result["tp1"]) / risk, 2) if risk > 0 else 0

    return result


# ── SETUP DETECTORS ────────────────────────────────────────────────────────────
# Each detector receives ctx dict and returns setup dict or None.
# Setup dict: {setup_type, direction, quality, entry, swing_lo, swing_hi,
#              checklist, holding_days, pattern_target (optional)}

