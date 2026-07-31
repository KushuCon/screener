from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

master = pd.read_parquet(ROOT / "output" / "master_clean.parquet")
index = pd.read_parquet(ROOT / "output" / "file_index.parquet")

# Keep only needed columns
master = master[["Ticker", "Type"]]
index = index[["Ticker", "Path"]]

# Merge
matched = master.merge(index, on="Ticker", how="left")

print("=" * 50)
print("MATCH SUMMARY")
print("=" * 50)

print(f"Master Tickers : {len(master):,}")
print(f"Matched        : {matched['Path'].notna().sum():,}")
print(f"Missing        : {matched['Path'].isna().sum():,}")

print("\nSample Missing:\n")

print(
    matched[matched["Path"].isna()]
    .head(20)
)

matched.to_parquet(
    ROOT / "output" / "matched_tickers.parquet",
    index=False
)

print("\nSaved -> output/matched_tickers.parquet")