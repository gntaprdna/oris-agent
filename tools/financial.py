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
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if not price or price == 0:
            return (
                f"⚠️ Data fundamental {kode_saham.upper()} tidak tersedia "
                f"(harga = 0 atau null dari yfinance). "
                f"Kemungkinan kode saham salah atau data belum tersedia."
            )
        result = f"=== FUNDAMENTAL: {kode_saham.upper()} ({ticker_sym}) === [{_now()}]\n"
        result += f"{'Nama':16s}: {nama}\n"
        mcap = info.get("marketCap")
        fields = {
            "Sektor":      info.get("sector") or "N/A",
            "Industri":    info.get("industry") or "N/A",
            "Harga":       f"Rp {price:,.0f}",
            "Market Cap":  f"Rp {mcap:,.0f}" if mcap else "N/A",
            "P/E Ratio":   info.get("trailingPE") or "N/A",
            "P/B Ratio":   info.get("priceToBook") or "N/A",
            "EPS":         info.get("trailingEps") or "N/A",
            "ROE":         f"{info.get('returnOnEquity')*100:.1f}%" if info.get("returnOnEquity") else "N/A",
            "ROA":         f"{info.get('returnOnAssets')*100:.1f}%" if info.get("returnOnAssets") else "N/A",
            "Debt/Equity": info.get("debtToEquity") or "N/A",
            "Div Yield":   f"{info.get('dividendYield')*100:.2f}%" if info.get("dividendYield") else "N/A",
            "52W High":    f"Rp {info.get('fiftyTwoWeekHigh'):,.0f}" if info.get("fiftyTwoWeekHigh") else "N/A",
            "52W Low":     f"Rp {info.get('fiftyTwoWeekLow'):,.0f}" if info.get("fiftyTwoWeekLow") else "N/A",
            "Beta":        info.get("beta") or "N/A",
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
            return f"⚠️ Tidak ada data harga untuk {kode_saham} ({ticker_sym}). Kemungkinan kode saham salah atau data belum tersedia."
        if df["Close"].iloc[-1] == 0:
            return f"⚠️ Data teknikal {kode_saham} tidak valid (harga terakhir = 0). JANGAN gunakan angka ini."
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
            price = info.get("currentPrice") or info.get("regularMarketPrice")
            if not price or price == 0:
                rows.append({"Kode": kode.upper(), "Error": "Harga tidak tersedia"})
                continue
            rows.append({
                "Kode":    kode.upper(),
                "Harga":   price,
                "P/E":     round(info["trailingPE"], 2) if info.get("trailingPE") else "N/A",
                "P/B":     round(info["priceToBook"], 2) if info.get("priceToBook") else "N/A",
                "ROE%":    round(info["returnOnEquity"] * 100, 1) if info.get("returnOnEquity") else "N/A",
                "DivYld%": round(info["dividendYield"] * 100, 2) if info.get("dividendYield") else "N/A",
                "Beta":    round(info["beta"], 2) if info.get("beta") else "N/A",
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
