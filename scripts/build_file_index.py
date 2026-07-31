from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

stooq_path = ROOT / "stooq" / "data"

records = []

print("Scanning files...")

for file in stooq_path.rglob("*.txt"):

    ticker = file.stem.upper()      # aapl.us

    if ticker.endswith(".US"):
        ticker = ticker[:-3]        # AAPL

    folder = file.parent.name.lower()

    if "etf" in folder:
        security_type = "ETF"
    else:
        security_type = "STOCK"

    records.append({
        "Ticker": ticker,
        "Type": security_type,
        "Path": str(file)
    })

index = pd.DataFrame(records)

index = index.sort_values("Ticker").reset_index(drop=True)

print(index.head())

print()

print("Files Found:", len(index))

index.to_parquet(ROOT / "output" / "file_index.parquet", index=False)

print("\nSaved -> output/file_index.parquet")