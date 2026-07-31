from pathlib import Path
import pandas as pd
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent

matched = pd.read_parquet(ROOT / "output" / "matched_tickers.parquet")

records = []

for _, row in tqdm(
    matched.iterrows(),
    total=len(matched),
    desc="Building Universe"
):

    ticker = row["Ticker"]
    typ = row["Type"]

    if typ == "ETF":
        path = ROOT / "parquet" / "ETF" / f"{ticker}.parquet"
    else:
        path = ROOT / "parquet" / "STOCK" / f"{ticker}.parquet"

    if not path.exists():
        continue

    try:

        df = pd.read_parquet(path)

        records.append({
            "Ticker": ticker,
            "Type": typ,
            "Rows": len(df),
            "Start": df["Date"].iloc[0],
            "End": df["Date"].iloc[-1],
            "Path": str(path)
        })

    except:
        pass

universe = pd.DataFrame(records)

universe = universe.sort_values("Ticker")

universe.to_parquet(
    ROOT / "output" / "universe.parquet",
    index=False
)

print()
print(universe.head())
print()
print("Universe:", len(universe))
print("Saved -> output/universe.parquet")