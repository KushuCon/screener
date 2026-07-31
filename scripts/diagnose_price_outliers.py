from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PARQUET_DIR = ROOT / "parquet"

rows = []
files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + list((PARQUET_DIR / "ETF").glob("*.parquet"))

for path in files:
    try:
        df = pd.read_parquet(path, columns=["Close"])
        if df.empty:
            continue
        rows.append({
            "Ticker": path.stem,
            "Type": "ETF" if path.parent.name == "ETF" else "STOCK",
            "Max_Close": df["Close"].max(),
            "Min_Close": df["Close"].min(),
            "Latest_Close": df["Close"].iloc[-1],
        })
    except Exception as e:
        print(f"Failed {path.name}: {e}")

summary = pd.DataFrame(rows).sort_values("Max_Close", ascending=False)

print("=== Top 30 tickers by max historical price ===")
print(summary.head(30).to_string(index=False))

print("\n=== Tickers where max price is 100x+ their latest price (likely bad data / bad split) ===")
suspicious = summary[summary["Max_Close"] > summary["Latest_Close"] * 100]
print(suspicious.to_string(index=False))

summary.to_csv(ROOT / "output" / "price_diagnostic.csv", index=False)
print(f"\nSaved full diagnostic to output/price_diagnostic.csv ({len(summary)} tickers)")