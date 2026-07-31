"""
Incrementally update existing parquet files with new daily rows from Stooq's
per-ticker CSV endpoint.

IMPORTANT - read before running on all 11k tickers:
  Stooq WILL rate-limit / block you if you hit it too fast or too often.
  This script is deliberately slow and defensive:
    - small delay between requests (adjustable)
    - retries with backoff on failure
    - test on a small batch first with LIMIT below

Recommended real-world usage:
  1. Run with LIMIT = 20 first, confirm it works and doesn't get blocked.
  2. If it works, raise LIMIT gradually (200, 1000...) monitoring for errors.
  3. Consider running this only for tickers you actually care about
     (e.g. a watchlist), not blindly all 11k every day.
  4. For the full universe, re-downloading the stooq bulk zip weekly is
     more reliable than daily-scraping 11k endpoints.
"""

from pathlib import Path
import time
import random
import io
import requests
import pandas as pd
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent

PARQUET_DIR = ROOT / "parquet"
LOG_PATH = ROOT / "output" / "update_log.csv"

# ===========================
# SETTINGS - tune these
# ===========================

LIMIT = 20                 # how many tickers to update this run (None = all)
DELAY_SECONDS = 1.0        # base delay between requests
MAX_RETRIES = 3
TIMEOUT = 10

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

STOOQ_URL = "https://stooq.com/q/d/l/?s={ticker}&i=d"


def fetch_ticker_csv(ticker_lower):
    """ticker_lower like 'aapl.us' -- returns DataFrame or None"""

    url = STOOQ_URL.format(ticker=ticker_lower)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)

            if resp.status_code != 200:
                time.sleep(DELAY_SECONDS * attempt)
                continue

            text = resp.text.strip()

            if not text or "Not Found" in text or text.startswith("<"):
                return None

            df = pd.read_csv(io.StringIO(text))

            if df.empty or "Date" not in df.columns:
                return None

            return df

        except requests.RequestException:
            time.sleep(DELAY_SECONDS * attempt)

    return None


def update_one(path: Path, ticker: str):

    try:
        existing = pd.read_parquet(path)
        existing["Date"] = pd.to_datetime(existing["Date"])

        last_date = existing["Date"].max()

        fresh = fetch_ticker_csv(f"{ticker.lower()}.us")

        if fresh is None:
            return "no_data"

        fresh["Date"] = pd.to_datetime(fresh["Date"])

        new_rows = fresh[fresh["Date"] > last_date]

        if new_rows.empty:
            return "up_to_date"

        new_rows = new_rows[["Date", "Open", "High", "Low", "Close", "Volume"]]

        combined = pd.concat([existing, new_rows], ignore_index=True)
        combined = combined.sort_values("Date").drop_duplicates(subset="Date", keep="last")

        combined.to_parquet(path, index=False, compression="snappy")

        return f"updated_{len(new_rows)}_rows"

    except Exception as e:
        return f"error: {e}"


def main():

    files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + \
            list((PARQUET_DIR / "ETF").glob("*.parquet"))

    if LIMIT:
        files = files[:LIMIT]

    print(f"Updating {len(files)} tickers (LIMIT={LIMIT})")
    print(f"Delay between requests: {DELAY_SECONDS}s (+ jitter)\n")

    log_rows = []

    for path in tqdm(files, desc="Updating"):

        ticker = path.stem

        status = update_one(path, ticker)

        log_rows.append({"Ticker": ticker, "Status": status})

        time.sleep(DELAY_SECONDS + random.uniform(0, 0.5))

    log_df = pd.DataFrame(log_rows)
    log_df.to_csv(LOG_PATH, index=False)

    print("\n" + "=" * 50)
    print("UPDATE COMPLETE")
    print("=" * 50)
    print(log_df["Status"].value_counts())
    print(f"\nLog saved -> {LOG_PATH}")
    print("\nRemember to rerun build_universe.py and build_indicators.py")
    print("after updating, so date ranges and indicators reflect new data.")


if __name__ == "__main__":
    main()