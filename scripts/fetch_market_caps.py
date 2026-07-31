"""
Fetches market cap for a fixed list of ~200 well-known large-cap tickers
using FMP's per-symbol Profile endpoint (free tier), one call per ticker.
This avoids the paid Stock Screener endpoint (402 error) entirely.

~200 calls total, well under the 250 calls/day free limit.
Run this occasionally (e.g. weekly) — large-cap rankings barely move day to day.

Usage:
  python scripts/fetch_market_caps.py
"""

from pathlib import Path
import time
import requests
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "output" / "market_caps.parquet"

API_KEY = "mps6JSasQno20f8GmnBxQVevH5AxI4mn"   # paste your key here

PROFILE_URL = "https://financialmodelingprep.com/stable/profile"

DELAY_SECONDS = 0.3

# Static list of large-cap tickers to track (edit/extend freely, stay under ~200-230)
TICKERS = [
    "AAPL","MSFT","GOOGL","GOOG","AMZN","NVDA","META","BRK.B","TSLA","AVGO",
    "LLY","JPM","V","WMT","UNH","XOM","MA","PG","JNJ","HD",
    "COST","ORCL","MRK","ABBV","CVX","BAC","KO","PEP","ADBE","CRM",
    "NFLX","AMD","TMO","LIN","MCD","CSCO","ABT","WFC","DIS","ACN",
    "DHR","VZ","INTU","PM","IBM","CAT","GE","QCOM","TXN","AXP",
    "NOW","AMGN","SPGI","NEE","UNP","BKNG","LOW","HON","PFE","RTX",
    "COP","ELV","T","SYK","ISRG","MS","LMT","BLK","SCHW","BA",
    "GS","MDT","PLD","DE","ADI","BMY","VRTX","MMC","C","CB",
    "TJX","AMAT","GILD","REGN","MU","ADP","SBUX","CI","PANW","SO",
    "PYPL","LRCX","ZTS","MO","BSX","CME","DUK","APD","SLB","EOG",
    "ETN","KLAC","SHW","ICE","AON","CL","ITW","FI","WM","MCK",
    "EQIX","SNPS","CSX","CDNS","APH","EMR","MCO","MAR","PSA","FDX",
    "TGT","GD","NSC","ORLY","ROP","PXD","AJG","PSX","AZO","TFC",
    "MSI","MPC","TRV","CMG","PCAR","OXY","AEP","SRE","NXPI","AFL",
    "CTAS","MET","D","ADSK","DXCM","CHTR","EW","MNST","HUM","O",
    "PAYX","KMB","AIG","CARR","ROST","IDXX","EXC","YUM","PRU","VLO",
    "CTVA","ODFL","A","GWW","BK","XEL","OTIS","CNC","EA","PPG",
    "KDP","HLT","DOW","IQV","ANSS","CTSH","VICI","ED","WEC","GEHC",
    "FTNT","FAST","VRSK","MTD","EBAY","RSG","ON","GIS","ES","DLTR",
    "ALL","AMP","WBD","STZ","BIIB","LEN","DD","HAL","EIX","PEG",
]


def fetch_one(symbol):
    try:
        resp = requests.get(
            PROFILE_URL,
            params={"symbol": symbol, "apikey": API_KEY},
            timeout=10,
        )

        if resp.status_code != 200:
            return None

        data = resp.json()

        if not data:
            return None

        row = data[0] if isinstance(data, list) else data

        return {
            "Ticker": row.get("symbol", symbol),
            "Company": row.get("companyName"),
            "MarketCap": row.get("marketCap"),
            "Sector": row.get("sector"),
            "Industry": row.get("industry"),
        }

    except Exception:
        return None


def main():
    results = []
    failed = []

    print(f"Fetching market cap for {len(TICKERS)} tickers...")

    for i, symbol in enumerate(TICKERS, 1):

        row = fetch_one(symbol)

        if row and row.get("MarketCap"):
            results.append(row)
        else:
            failed.append(symbol)

        if i % 20 == 0:
            print(f"  {i}/{len(TICKERS)} done...")

        time.sleep(DELAY_SECONDS)

    df = pd.DataFrame(results)

    if df.empty:
        print("No data fetched. Check your API key and network access.")
        return

    df = df.sort_values("MarketCap", ascending=False).reset_index(drop=True)
    df.to_parquet(OUTPUT_PATH, index=False)

    print(f"\nSaved {len(df)} companies -> {OUTPUT_PATH}")
    if failed:
        print(f"Failed/skipped ({len(failed)}): {failed}")

    print(df.head(10))


if __name__ == "__main__":
    main()