"""swing_engine/data.py — patched version for oris-agent (yfinance, no SQLite)

Replaces signalbot-idx/core/data.py.
Only implements get_df() and _safe_float() needed by swing analysis.
"""
import logging
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

_PERIOD_MAP = {
    "1mo": "1mo", "3mo": "3mo", "6mo": "6mo",
    "1y": "1y",   "2y": "2y",  "5y": "5y",
}


def _safe_float(val, default: float = 0.0) -> float:
    """Safely convert value to float."""
    try:
        v = float(val)
        return v if np.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def get_df(code: str, period: str = "6mo", interval: str = "1d") -> pd.DataFrame | None:
    """
    Fetch OHLCV data for an IDX stock via yfinance.
    Returns DataFrame with columns: Open, High, Low, Close, Volume
    Returns None if data unavailable.
    """
    try:
        import yfinance as yf
        ticker_code = f"{code.upper().strip()}.JK"
        df = yf.Ticker(ticker_code).history(
            period=_PERIOD_MAP.get(period, period),
            interval=interval,
            auto_adjust=True,
        )
        if df is None or df.empty:
            logger.warning(f"[swing_engine] No data for {ticker_code}")
            return None
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.dropna(subset=["Close"], inplace=True)
        return df
    except Exception as e:
        logger.warning(f"[swing_engine] get_df({code}) error: {e}")
        return None
