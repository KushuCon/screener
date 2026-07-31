from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
diag = pd.read_csv(ROOT / "output" / "price_diagnostic.csv")

# A healthy stock's all-time max is rarely more than ~50x its latest price,
# even after a real crash or genuine multi-year growth run. Anything beyond
# that is almost certainly an unadjusted reverse-split artifact.
RATIO_THRESHOLD = 50

diag["ratio"] = diag["Max_Close"] / diag["Latest_Close"].replace(0, pd.NA)
bad = diag[diag["ratio"] > RATIO_THRESHOLD]

print(f"Excluding {len(bad)} of {len(diag)} tickers ({len(bad)/len(diag)*100:.1f}%)")

exclusion_path = ROOT / "output" / "excluded_tickers.txt"
bad["Ticker"].to_csv(exclusion_path, index=False, header=False)
print(f"Saved exclusion list to {exclusion_path}")