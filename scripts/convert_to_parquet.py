from pathlib import Path
import time
import pandas as pd
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent

matched = pd.read_parquet(ROOT / "output" / "matched_tickers.parquet")

# ---------- TEST ----------
# Uncomment for testing
# matched = matched.head(10)

PARQUET_ROOT = ROOT / "parquet"
STOCK_DIR = PARQUET_ROOT / "STOCK"
ETF_DIR = PARQUET_ROOT / "ETF"

STOCK_DIR.mkdir(parents=True, exist_ok=True)
ETF_DIR.mkdir(parents=True, exist_ok=True)

success = 0
failed = 0
skipped = 0

failed_list = []

start = time.time()

for _, row in tqdm(
    matched.iterrows(),
    total=len(matched),
    desc="Converting",
    unit="ticker",
    colour="green"
):

    ticker = row["Ticker"]
    path = row["Path"]
    security_type = row["Type"]

    if security_type == "ETF":
        out_file = ETF_DIR / f"{ticker}.parquet"
    else:
        out_file = STOCK_DIR / f"{ticker}.parquet"

    # Resume support
    if out_file.exists():
        skipped += 1
        continue

    try:

        df = pd.read_csv(path)

        df.columns = df.columns.str.strip("<>")

        df = df.rename(columns={
            "DATE": "Date",
            "OPEN": "Open",
            "HIGH": "High",
            "LOW": "Low",
            "CLOSE": "Close",
            "VOL": "Volume"
        })

        df["Date"] = pd.to_datetime(
            df["Date"],
            format="%Y%m%d"
        )

        df = df[
            [
                "Date",
                "Open",
                "High",
                "Low",
                "Close",
                "Volume"
            ]
        ]

        # Keep oldest -> newest
        df = df.sort_values("Date")

        df.to_parquet(
            out_file,
            compression="snappy",
            index=False
        )

        success += 1

    except Exception as e:

        failed += 1

        failed_list.append({
            "Ticker": ticker,
            "Type": security_type,
            "Error": str(e)
        })

elapsed = time.time() - start

print("\n")
print("=" * 60)
print("CONVERSION COMPLETE")
print("=" * 60)

print(f"Processed : {len(matched):,}")
print(f"Success   : {success:,}")
print(f"Skipped   : {skipped:,}")
print(f"Failed    : {failed:,}")
print(f"Time      : {elapsed/60:.2f} minutes")

if failed_list:

    pd.DataFrame(failed_list).to_csv(
        ROOT / "output" / "failed_conversion.csv",
        index=False
    )

    print("\nFailed list saved to:")
    print("output/failed_conversion.csv")