"""ORIS Tools — fetch data fundamental & teknikal IDX via yfinance.
Dipindahkan dari tools/stock_data.py → tools/financial.py
"""
import pandas as pd
from agents import function_tool
import yfinance as yf
import ta
import datetime

# Mapping kode khusus yang bukan format .JK biasa
_SPECIAL_TICKERS = {
    "IHSG":  "^JKSE",
    "^JKSE": "^JKSE",
    "JKSE":  "^JKSE",
    "IDX":   "^JKSE",
}


def _ticker(kode: str) -> str:
    kode = kode.upper().strip()
    if kode in _SPECIAL_TICKERS:
        return _SPECIAL_TICKERS[kode]
    if kode.startswith("^") or kode.endswith(".JK"):
        return kode
    return f"{kode}.JK"


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M WIB")


@function_tool
def get_stock_info(kode_saham: str) -> str:
    """
    Ambil info fundamental saham IDX secara REAL-TIME dari yfinance.
    WAJIB gunakan kode saham PERSIS seperti yang diminta user.
    Jangan gunakan kode saham lain selain yang diminta.
    Contoh: get_stock_info('UNVR') untuk UNVR, get_stock_info('BBCA') untuk BBCA.
    Untuk IHSG gunakan: get_stock_info('IHSG')
    """
    try:
        ticker_sym = _ticker(kode_saham)
        info = yf.Ticker(ticker_sym).info
        nama = info.get("longName") or info.get("shortName") or kode_saham.upper()
        result = f"=== FUNDAMENTAL: {kode_saham.upper()} ({ticker_sym}) === [{_now()}]\n"
        result += f"{'Nama':16s}: {nama}\n"
        fields = {
            "Sektor":      info.get("sector", "N/A"),
            "Industri":    info.get("industry", "N/A"),
            "Harga":       f"Rp {info.get('currentPrice', 0):,.0f}",
            "Market Cap":  f"Rp {info.get('marketCap', 0):,.0f}",
            "P/E Ratio":   info.get("trailingPE", "N/A"),
            "P/B Ratio":   info.get("priceToBook", "N/A"),
            "EPS":         info.get("trailingEps", "N/A"),
            "ROE":         f"{info.get('returnOnEquity', 0)*100:.1f}%" if info.get("returnOnEquity") else "N/A",
            "ROA":         f"{info.get('returnOnAssets', 0)*100:.1f}%" if info.get("returnOnAssets") else "N/A",
            "Debt/Equity": info.get("debtToEquity", "N/A"),
            "Div Yield":   f"{info.get('dividendYield', 0)*100:.2f}%" if info.get("dividendYield") else "N/A",
            "52W High":    f"Rp {info.get('fiftyTwoWeekHigh', 0):,.0f}",
            "52W Low":     f"Rp {info.get('fiftyTwoWeekLow', 0):,.0f}",
            "Beta":        info.get("beta", "N/A"),
            "Deskripsi":   (info.get("longBusinessSummary", "")[:400] + "...") if info.get("longBusinessSummary") else "N/A",
        }
        for k, v in fields.items():
            result += f"{k:16s}: {v}\n"
        return result
    except Exception as e:
        return f"Gagal fetch {kode_saham}: {e}"


@function_tool
def get_price_history(kode_saham: str, periode: str = "3mo") -> str:
    """
    Ambil histori harga + indikator teknikal REAL-TIME dari yfinance.
    WAJIB gunakan kode saham PERSIS seperti yang diminta user.
    Contoh: get_price_history('UNVR'), get_price_history('IHSG').
    periode: 1mo | 3mo | 6mo | 1y
    """
    try:
        ticker_sym = _ticker(kode_saham)
        df = yf.Ticker(ticker_sym).history(period=periode)
        if df.empty:
            return f"Tidak ada data untuk {kode_saham} ({ticker_sym}). Cek kode saham."
        df["RSI"]      = ta.momentum.RSIIndicator(df["Close"]).rsi()
        df["MACD"]     = ta.trend.MACD(df["Close"]).macd()
        df["MACD_Sig"] = ta.trend.MACD(df["Close"]).macd_signal()
        df["MACD_H"]   = ta.trend.MACD(df["Close"]).macd_diff()
        df["BB_U"]     = ta.volatility.BollingerBands(df["Close"]).bollinger_hband()
        df["BB_L"]     = ta.volatility.BollingerBands(df["Close"]).bollinger_lband()
        df["MA20"]     = df["Close"].rolling(20).mean()
        df["MA50"]     = df["Close"].rolling(50).mean()
        last = df.iloc[-1]; prev = df.iloc[-2]; start = df.iloc[0]
        pct_p = ((last["Close"] - start["Close"]) / start["Close"]) * 100
        pct_h = ((last["Close"] - prev["Close"])  / prev["Close"])  * 100
        r  = last["RSI"]
        rs = "OVERBOUGHT" if r > 70 else ("OVERSOLD" if r < 30 else "NORMAL")
        ms = "BULLISH" if last["MACD"] > last["MACD_Sig"] else "BEARISH"
        bs = ("Atas BB" if last["Close"] > last["BB_U"]
              else ("Bawah BB" if last["Close"] < last["BB_L"] else "Dalam Band"))
        last_date = df.index[-1].strftime("%Y-%m-%d") if hasattr(df.index[-1], "strftime") else str(df.index[-1])[:10]
        return f"""=== TEKNIKAL: {kode_saham.upper()} ({ticker_sym}) [{periode}] === [{_now()}]
Data terakhir : {last_date}
Harga         : Rp {last['Close']:,.0f} | Hari: {pct_h:+.2f}% | Periode: {pct_p:+.2f}%
Volume        : {last['Volume']:,.0f}
RSI (14)      : {r:.1f} → {rs}
MACD          : {last['MACD']:.2f} | Signal: {last['MACD_Sig']:.2f} → {ms}
MACD Hist     : {last['MACD_H']:.2f}
Bollinger     : {bs} (U: Rp {last['BB_U']:,.0f} | L: Rp {last['BB_L']:,.0f})
MA20          : Rp {last['MA20']:,.0f} | MA50: Rp {last['MA50']:,.0f}
High/Low      : Rp {df['High'].max():,.0f} / Rp {df['Low'].min():,.0f}"""
    except Exception as e:
        return f"Gagal teknikal {kode_saham}: {e}"


@function_tool
def compare_stocks(kode_list: str) -> str:
    """Bandingkan beberapa saham. Contoh: compare_stocks('BBCA,BMRI,BBRI')"""
    rows = []
    for kode in [k.strip() for k in kode_list.split(",")]:
        try:
            info = yf.Ticker(_ticker(kode)).info
            rows.append({
                "Kode":    kode.upper(),
                "Harga":   info.get("currentPrice", 0),
                "P/E":     round(info.get("trailingPE", 0), 2),
                "P/B":     round(info.get("priceToBook", 0), 2),
                "ROE%":    round(info.get("returnOnEquity", 0) * 100, 1),
                "DivYld%": round(info.get("dividendYield", 0) * 100, 2),
                "Beta":    round(info.get("beta", 0), 2),
            })
        except:
            rows.append({"Kode": kode.upper(), "Error": "N/A"})
    return f"=== PERBANDINGAN ===\n{pd.DataFrame(rows).to_string(index=False)}"


@function_tool
def get_sector_stocks(sektor: str) -> str:
    """Saham populer per sektor IDX. sektor: perbankan|consumer|energi|teknologi|tambang|properti|kesehatan"""
    m = {
        "perbankan":    ["BBCA", "BMRI", "BBRI", "BBNI", "BRIS"],
        "consumer":     ["UNVR", "ICBP", "INDF", "MYOR", "KLBF"],
        "energi":       ["ADRO", "PTBA", "ITMG", "PGAS", "MEDC"],
        "infrastruktur":["TLKM", "ISAT", "EXCL", "TOWR", "JSMR"],
        "teknologi":    ["EMTK", "DMMX", "BUKA", "GOTO", "MTDL"],
        "properti":     ["BSDE", "SMRA", "CTRA", "LPKR", "PWON"],
        "kesehatan":    ["KLBF", "SIDO", "MIKA", "SILO", "HEAL"],
        "tambang":      ["ANTM", "INCO", "MDKA", "VALE", "TINS"],
    }
    key   = sektor.lower()
    match = next((v for k, v in m.items() if key in k), None)
    return (
        f"Sektor {sektor.upper()}: {', '.join(match)}"
        if match
        else f"Sektor tidak dikenal. Pilih: {', '.join(m.keys())}"
    )
