"""
Builds a precomputed table joining EVERY ticker in your OHLCV universe with
its real market cap (where available from the NASDAQ CSV via
process_nasdaq_csv.py). Saves to output/all_market_caps.parquet so the
Streamlit app can load it instantly instead of joining thousands of
tickers on every click.

Tickers with no market cap match are kept with MarketCap = NaN, so the
app can fall back to Dollar Volume for those.

Rerun this:
  - after rerunning process_nasdaq_csv.py (market cap refresh)
  - after updating your OHLCV data (new prices/indicators)

Usage:
  python build_all_marketcaps.py
"""

from pathlib import Path
import pandas as pd
from screen_engine import get_connection, load_market_caps

ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "output" / "all_market_caps.parquet"


def main():
    caps = load_market_caps()

    if caps.empty:
        print("No market cap data found. Run process_nasdaq_csv.py first.")
        return

    con = get_connection()

    query = """
    WITH ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
        FROM all_data
    )
    SELECT
        Ticker, Type, Date AS "Date", Close AS "Close", Volume AS "Volume",
        ROUND(Close * Volume, 0) AS "Dollar Volume",
        RSI14, EMA50, EMA200, MACD_HIST
    FROM ranked
    WHERE rn = 1
    """

    latest = con.execute(query).fetchdf()

    merged = latest.merge(
        caps[["Ticker", "Company", "MarketCap", "Sector", "Industry"]],
        on="Ticker", how="left"
    )

    merged = merged.sort_values("MarketCap", ascending=False, na_position="last").reset_index(drop=True)
    merged.index = merged.index + 1

    merged.to_parquet(OUTPUT_PATH, index=True)

    matched = merged["MarketCap"].notna().sum()
    total = len(merged)

    print(f"Total tickers in OHLCV universe: {total}")
    print(f"Matched with real market cap: {matched}")
    print(f"No market cap match (will fall back to Dollar Volume): {total - matched}")
    print(f"Saved -> {OUTPUT_PATH}")
    print(merged[["Ticker", "Company", "Sector", "MarketCap"]].head(10))


if __name__ == "__main__":
    main()