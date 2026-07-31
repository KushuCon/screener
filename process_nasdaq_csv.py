"""
Reads the NASDAQ screener CSV (Symbol, Name, Market Cap, Sector, Industry, etc.),
keeps only the columns we need, cleans them up, and saves a clean parquet file
mapped to your ticker universe. No API calls needed.

Looks for a CSV in common locations/names. If not found automatically, set
CSV_PATH manually at the top.

Usage:
  python scripts/process_nasdaq_csv.py
"""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUTPUT_PATH = ROOT / "output" / "market_caps.parquet"

# If auto-detection fails, set this manually, e.g.:
# CSV_PATH = ROOT / "nasdaq_screener.csv"
CSV_PATH = None

SEARCH_NAMES = [
    "*screener*.csv",
]

SEARCH_DIRS = [
    ROOT,
    ROOT / "data",
    ROOT / "output",
    Path.home() / "Downloads",
]


def find_csv():
    if CSV_PATH and CSV_PATH.exists():
        return CSV_PATH

    for directory in SEARCH_DIRS:
        if not directory.exists():
            continue
        for pattern in SEARCH_NAMES:
            matches = list(directory.glob(pattern))
            if matches:
                return matches[0]

    return None


def clean_market_cap(val):
    try:
        val = float(val)
        return val if val > 0 else None
    except (ValueError, TypeError):
        return None


def main():
    csv_path = find_csv()

    if csv_path is None:
        print("Could not find the NASDAQ screener CSV automatically.")
        print("Set CSV_PATH manually at the top of this script and rerun.")
        print(f"Searched in: {[str(d) for d in SEARCH_DIRS]}")
        return

    print(f"Using CSV: {csv_path}")

    df = pd.read_csv(csv_path)

    keep_cols = ["Symbol", "Name", "Market Cap", "Sector", "Industry"]
    missing = [c for c in keep_cols if c not in df.columns]
    if missing:
        print(f"Missing expected columns: {missing}")
        print(f"Columns found: {df.columns.tolist()}")
        return

    df = df[keep_cols].copy()

    df = df.rename(columns={
        "Symbol": "Ticker",
        "Name": "Company",
        "Market Cap": "MarketCap",
    })

    df["MarketCap"] = df["MarketCap"].apply(clean_market_cap)

    before = len(df)
    after = df["MarketCap"].notna().sum()

    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()

    df = df.drop_duplicates(subset="Ticker", keep="first")

    df = df.sort_values("MarketCap", ascending=False, na_position="last").reset_index(drop=True)

    df.to_parquet(OUTPUT_PATH, index=False)

    print(f"\nOriginal rows: {before}")
    print(f"Rows with valid market cap (> 0): {after}")
    print(f"Final unique tickers saved: {len(df)}")
    print(f"Saved -> {OUTPUT_PATH}\n")
    print(df.head(10))


if __name__ == "__main__":
    main()