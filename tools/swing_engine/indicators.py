"""core.indicators — Indikator teknikal & helper matematika

Semua indikator teknikal (RSI, MACD, BB, ATR, ADX, Supertrend, dll) serta
helper pattern detection sederhana (divergence, candlestick, S/R, peaks).

Dipakai oleh: signal, swing, patterns, charts, lab.
"""
import pandas as pd
import numpy as np
from .data import _safe_float

# ═══════════════════════════════════════════════════════════════════════════════
# INDIKATOR (sama seperti v1.3)
# ═══════════════════════════════════════════════════════════════════════════════
def calc_rsi(s, p=14):
    d=s.diff(); g=d.clip(lower=0); l=-d.clip(upper=0)
    return 100-(100/(1+g.ewm(com=p-1,min_periods=p).mean()/l.ewm(com=p-1,min_periods=p).mean()))

def calc_macd(s):
    m=s.ewm(span=12,adjust=False).mean()-s.ewm(span=26,adjust=False).mean()
    sg=m.ewm(span=9,adjust=False).mean(); return m,sg,m-sg

def calc_bb(s,w=20):
    sma=s.rolling(w).mean(); std=s.rolling(w).std()
    return sma+2*std, sma-2*std, sma

def calc_stoch(df,k=14):
    lo=df["Low"].rolling(k).min(); hi=df["High"].rolling(k).max()
    kv=100*(df["Close"]-lo)/(hi-lo); return kv, kv.rolling(3).mean()

def calc_adx(df,p=14):
    h,l,c=df["High"],df["Low"],df["Close"]
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/p,adjust=False).mean()
    pdm=((h.diff())>0)*(h.diff()).clip(lower=0)
    ndm=(((-l.diff()))>0)*(-l.diff()).clip(lower=0)
    pdi=100*pdm.ewm(alpha=1/p,adjust=False).mean()/atr
    ndi=100*ndm.ewm(alpha=1/p,adjust=False).mean()/atr
    dx=100*(pdi-ndi).abs()/(pdi+ndi)
    return dx.ewm(alpha=1/p,adjust=False).mean(), atr, pdi, ndi

def calc_atr(df,p=14):
    h,l,c=df["High"],df["Low"],df["Close"]
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/p,adjust=False).mean()

def calc_obv(df):
    obv=[0]
    for i in range(1,len(df)):
        if df["Close"].iloc[i]>df["Close"].iloc[i-1]: obv.append(obv[-1]+df["Volume"].iloc[i])
        elif df["Close"].iloc[i]<df["Close"].iloc[i-1]: obv.append(obv[-1]-df["Volume"].iloc[i])
        else: obv.append(obv[-1])
    return pd.Series(obv,index=df.index)

def calc_mfi(df,p=14):
    tp=(df["High"]+df["Low"]+df["Close"])/3
    rmf=tp*df["Volume"]
    pos=rmf.where(tp>tp.shift(1),0); neg=rmf.where(tp<tp.shift(1),0)
    mfr=pos.rolling(p).sum()/neg.rolling(p).sum().replace(0,np.nan)
    return 100-(100/(1+mfr))

def calc_cmf(df,p=20):
    mfv=((df["Close"]-df["Low"])-(df["High"]-df["Close"]))/(df["High"]-df["Low"]).replace(0,np.nan)*df["Volume"]
    return mfv.rolling(p).sum()/df["Volume"].rolling(p).sum()

def calc_supertrend(df,p=10,mult=3.0):
    atr=calc_atr(df,p); hl2=(df["High"]+df["Low"])/2
    ub=hl2+mult*atr; lb=hl2-mult*atr
    sup=lb.copy(); res=ub.copy()
    for i in range(1,len(df)):
        sup.iloc[i]=max(lb.iloc[i],sup.iloc[i-1]) if df["Close"].iloc[i-1]>sup.iloc[i-1] else lb.iloc[i]
        res.iloc[i]=min(ub.iloc[i],res.iloc[i-1]) if df["Close"].iloc[i-1]<res.iloc[i-1] else ub.iloc[i]
    trend=pd.Series(1,index=df.index)
    for i in range(1,len(df)):
        if trend.iloc[i-1]==1 and df["Close"].iloc[i]<sup.iloc[i]: trend.iloc[i]=-1
        elif trend.iloc[i-1]==-1 and df["Close"].iloc[i]>res.iloc[i]: trend.iloc[i]=1
        else: trend.iloc[i]=trend.iloc[i-1]
    return trend, sup, res

def calc_psar(df,af0=0.02,af_step=0.02,af_max=0.2):
    close=df["Close"].values; high=df["High"].values; low=df["Low"].values
    n=len(close); psar=close.copy(); bull=True; af=af0; ep=low[0]
    for i in range(2,n):
        if bull:
            psar[i]=psar[i-1]+af*(ep-psar[i-1]); psar[i]=min(psar[i],low[i-1],low[i-2])
            if low[i]<psar[i]: bull=False; psar[i]=ep; ep=low[i]; af=af0
            else:
                if high[i]>ep: ep=high[i]; af=min(af+af_step,af_max)
        else:
            psar[i]=psar[i-1]+af*(ep-psar[i-1]); psar[i]=max(psar[i],high[i-1],high[i-2])
            if high[i]>psar[i]: bull=True; psar[i]=ep; ep=high[i]; af=af0
            else:
                if low[i]<ep: ep=low[i]; af=min(af+af_step,af_max)
    return pd.Series(psar,index=df.index), bull

def detect_rsi_divergence(close, rsi_series, window=20):
    if len(close)<window: return None
    c_r=close.iloc[-window:]; r_r=rsi_series.iloc[-window:]
    c_min_i=c_r.idxmin(); c_max_i=c_r.idxmax()
    bull_div=(_safe_float(c_r.iloc[-1])<=_safe_float(c_r.min())*1.02 and
              _safe_float(r_r.iloc[-1])>_safe_float(r_r.loc[c_min_i])+3)
    bear_div=(_safe_float(c_r.iloc[-1])>=_safe_float(c_r.max())*0.98 and
              _safe_float(r_r.iloc[-1])<_safe_float(r_r.loc[c_max_i])-3)
    if bull_div: return "🟢 BULLISH DIVERGENCE (harga turun, RSI naik → potensi reversal naik)"
    if bear_div: return "🔴 BEARISH DIVERGENCE (harga naik, RSI turun → potensi reversal turun)"
    return None

def detect_candle_pattern(df):
    if len(df)<3: return []
    if "Open" not in df.columns: df["Open"]=df["Close"].shift(1).fillna(df["Close"])
    o,h,l,c=df["Open"],df["High"],df["Low"],df["Close"]
    o1,h1,l1,c1=_safe_float(o.iloc[-1]),_safe_float(h.iloc[-1]),_safe_float(l.iloc[-1]),_safe_float(c.iloc[-1])
    o2,h2,l2,c2=_safe_float(o.iloc[-2]),_safe_float(h.iloc[-2]),_safe_float(l.iloc[-2]),_safe_float(c.iloc[-2])
    o3,h3,l3,c3=_safe_float(o.iloc[-3]),_safe_float(h.iloc[-3]),_safe_float(l.iloc[-3]),_safe_float(c.iloc[-3])
    body1=abs(c1-o1); rng1=h1-l1 if h1-l1>0 else 0.001
    body2=abs(c2-o2); rng2=h2-l2 if h2-l2>0 else 0.001
    patterns=[]
    if c1>o1 and body1<rng1*0.35 and (o1-l1)>body1*2 and (h1-c1)<body1*0.5:
        patterns.append("🔨 Hammer (bullish reversal)")
    if c1<o1 and body1<rng1*0.35 and (h1-o1)>body1*2 and (c1-l1)<body1*0.5:
        patterns.append("⭐ Shooting Star (bearish reversal)")
    if c2<o2 and c1>o1 and c1>o2 and o1<c2:
        patterns.append("🟢 Bullish Engulfing")
    if c2>o2 and c1<o1 and c1<o2 and o1>c2:
        patterns.append("🔴 Bearish Engulfing")
    if body1<rng1*0.1:
        patterns.append("⚖️ Doji (ketidakpastian / potensi reversal)")
    if c3<o3 and body2<rng2*0.3 and c1>o1 and c1>(o3+c3)/2:
        patterns.append("🌅 Morning Star (bullish reversal kuat)")
    if c3>o3 and body2<rng2*0.3 and c1<o1 and c1<(o3+c3)/2:
        patterns.append("🌆 Evening Star (bearish reversal kuat)")
    return patterns

def find_sr_levels(df, window=10, n=5):
    highs,lows=[],[]
    high=df["High"].squeeze(); low=df["Low"].squeeze()
    for i in range(window,len(df)-window):
        if _safe_float(high.iloc[i])==_safe_float(high.iloc[i-window:i+window+1].max()): highs.append(_safe_float(high.iloc[i]))
        if _safe_float(low.iloc[i])==_safe_float(low.iloc[i-window:i+window+1].min()): lows.append(_safe_float(low.iloc[i]))
    def cluster(lvls):
        if not lvls: return []
        lvls=sorted(set(lvls),reverse=True); cls,cur=[],[lvls[0]]
        for v in lvls[1:]:
            if abs(v-cur[-1])/cur[-1]<0.015: cur.append(v)
            else: cls.append(round(float(np.mean(cur)),0)); cur=[v]
        cls.append(round(float(np.mean(cur)),0)); return cls
    return cluster(highs)[:n], cluster(lows)[:n]

def calc_stoch_rsi_series(close, period=14, smooth_k=3, smooth_d=3):
    """Stochastic RSI — return full Series (k, d) untuk backtest loop."""
    rsi = calc_rsi(close, period)
    rsi_min = rsi.rolling(period).min()
    rsi_max = rsi.rolling(period).max()
    rng = (rsi_max - rsi_min).replace(0, np.nan)
    stoch = (rsi - rsi_min) / rng
    k = stoch.rolling(smooth_k).mean() * 100
    d = k.rolling(smooth_d).mean()
    return k.fillna(50.0), d.fillna(50.0)

def calc_stoch_rsi(close, period=14, smooth_k=3, smooth_d=3):
    """Stochastic RSI — return scalar (kv, dv) untuk pemakaian titik terakhir."""
    k, d = calc_stoch_rsi_series(close, period, smooth_k, smooth_d)
    kv = _safe_float(k.iloc[-1]) if not pd.isna(k.iloc[-1]) else 50.0
    dv = _safe_float(d.iloc[-1]) if not pd.isna(d.iloc[-1]) else 50.0
    return round(kv, 2), round(dv, 2)

def calc_ichimoku(df):
    """Ichimoku Cloud — trend, support/resistance, momentum dalam satu indikator."""
    high = df["High"]; low = df["Low"]; close = df["Close"]
    tenkan  = (high.rolling(9).max()  + low.rolling(9).min())  / 2
    kijun   = (high.rolling(26).max() + low.rolling(26).min()) / 2
    senkou_a = ((tenkan + kijun) / 2).shift(26)
    senkou_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)
    price = _safe_float(close.iloc[-1])
    t  = _safe_float(tenkan.iloc[-1])
    k  = _safe_float(kijun.iloc[-1])
    sa = _safe_float(senkou_a.iloc[-1]) if len(senkou_a.dropna()) > 0 and not pd.isna(senkou_a.iloc[-1]) else None
    sb = _safe_float(senkou_b.iloc[-1]) if len(senkou_b.dropna()) > 0 and not pd.isna(senkou_b.iloc[-1]) else None
    cloud_top = max(sa, sb) if sa and sb else None
    cloud_bot = min(sa, sb) if sa and sb else None
    above_cloud = (price > cloud_top) if cloud_top else None
    in_cloud    = (cloud_bot <= price <= cloud_top) if (cloud_top and cloud_bot) else None
    return {
        "tenkan":      round(t, 0),
        "kijun":       round(k, 0),
        "senkou_a":    round(sa, 0) if sa else None,
        "senkou_b":    round(sb, 0) if sb else None,
        "cloud_top":   round(cloud_top, 0) if cloud_top else None,
        "cloud_bot":   round(cloud_bot, 0) if cloud_bot else None,
        "above_cloud": above_cloud,
        "in_cloud":    in_cloud,
        "tk_bull":     t > k,          # Tenkan di atas Kijun = bullish
    }

def calc_pivot_points(df):
    """Hitung Pivot Points (Standard/Classic) dari data daily & weekly.

    Return dict:
      daily:  {pp, r1, r2, r3, s1, s2, s3}
      weekly: {pp, r1, r2, r3, s1, s2, s3}
      zone:   label posisi harga terhadap pivot
    """
    def _calc(h, l, c):
        pp = (h + l + c) / 3
        r1 = 2 * pp - l
        s1 = 2 * pp - h
        r2 = pp + (h - l)
        s2 = pp - (h - l)
        r3 = h + 2 * (pp - l)
        s3 = l - 2 * (h - pp)
        return {k: round(v, 0) for k, v in
                {"pp": pp, "r1": r1, "r2": r2, "r3": r3,
                 "s1": s1, "s2": s2, "s3": s3}.items()}

    high = df["High"].squeeze()
    low = df["Low"].squeeze()
    close = df["Close"].squeeze()
    price = _safe_float(close.iloc[-1])

    # Daily pivot: pakai data hari sebelumnya
    d_h = _safe_float(high.iloc[-2]) if len(high) > 1 else _safe_float(high.iloc[-1])
    d_l = _safe_float(low.iloc[-2]) if len(low) > 1 else _safe_float(low.iloc[-1])
    d_c = _safe_float(close.iloc[-2]) if len(close) > 1 else price
    daily = _calc(d_h, d_l, d_c)

    # Weekly pivot: cari data minggu lalu
    weekly = None
    try:
        df_w = df.resample("W").agg({"High": "max", "Low": "min", "Close": "last"}).dropna()
        if len(df_w) >= 2:
            w_h = _safe_float(df_w["High"].iloc[-2])
            w_l = _safe_float(df_w["Low"].iloc[-2])
            w_c = _safe_float(df_w["Close"].iloc[-2])
            weekly = _calc(w_h, w_l, w_c)
    except Exception:
        pass

    # Zona harga terhadap daily pivot
    dp = daily
    if price >= dp["r2"]:
        zone = "🟢 Di atas R2 — sangat bullish"
    elif price >= dp["r1"]:
        zone = "🟢 Di atas R1 — bullish"
    elif price >= dp["pp"]:
        zone = "🟡 Di atas Pivot — netral bullish"
    elif price >= dp["s1"]:
        zone = "🟡 Di bawah Pivot — netral bearish"
    elif price >= dp["s2"]:
        zone = "🔴 Di bawah S1 — bearish"
    else:
        zone = "🔴 Di bawah S2 — sangat bearish"

    return {"daily": daily, "weekly": weekly, "zone": zone, "price": price}


# ── Chart Pattern Detection ───────────────────────────────────────────────────
def find_peaks_troughs(close, order=10):
    """Deteksi puncak (peak) dan lembah (trough) lokal pada series harga."""
    peaks, troughs = [], []
    vals = close.values if hasattr(close, 'values') else close
    for i in range(order, len(vals) - order):
        if all(vals[i] >= vals[i-j] for j in range(1, order+1)) and \
           all(vals[i] >= vals[i+j] for j in range(1, order+1)):
            peaks.append(i)
        if all(vals[i] <= vals[i-j] for j in range(1, order+1)) and \
           all(vals[i] <= vals[i+j] for j in range(1, order+1)):
            troughs.append(i)
    return peaks, troughs
