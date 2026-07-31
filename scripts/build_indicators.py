from pathlib import Path
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import os

ROOT = Path(__file__).resolve().parent.parent

universe = pd.read_parquet(ROOT / "output" / "universe.parquet")

workers = min(32, (os.cpu_count() or 4) * 2)


def add_indicators(path):

    try:

        df = pd.read_parquet(path)

        close = df["Close"]

        # ==========================
        # EMA 50 / 200
        # ==========================

        df["EMA50"] = close.ewm(span=50, adjust=False).mean()
        df["EMA200"] = close.ewm(span=200, adjust=False).mean()

        # ==========================
        # RSI 14
        # ==========================

        delta = close.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(alpha=1 / 14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / 14, adjust=False).mean()

        rs = avg_gain / avg_loss

        rsi = 100 - (100 / (1 + rs))
        rsi = rsi.where(avg_loss != 0, 100)   # no losses -> RSI 100
        rsi = rsi.fillna(50)                  # no data yet -> neutral

        df["RSI14"] = rsi

        # ==========================
        # MACD
        # ==========================

        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()

        df["MACD"] = ema12 - ema26
        df["MACD_SIGNAL"] = df["MACD"].ewm(span=9, adjust=False).mean()
        df["MACD_HIST"] = df["MACD"] - df["MACD_SIGNAL"]

        df.to_parquet(
            path,
            index=False,
            compression="snappy"
        )

        return True, None

    except Exception as e:

        return False, str(e)


success = 0
failed = 0

failed_rows = []

with ThreadPoolExecutor(max_workers=workers) as executor:

    futures = {
        executor.submit(add_indicators, row.Path): row
        for row in universe.itertuples(index=False)
    }

    for future in tqdm(
        as_completed(futures),
        total=len(futures),
        desc="Building Indicators",
        colour="green"
    ):

        row = futures[future]

        ok, err = future.result()

        if ok:
            success += 1
        else:
            failed += 1
            failed_rows.append({
                "Ticker": row.Ticker,
                "Path": row.Path,
                "Error": err
            })

print("\n" + "=" * 60)
print("INDICATOR BUILD COMPLETE")
print("=" * 60)

print(f"Universe : {len(universe):,}")
print(f"Success  : {success:,}")
print(f"Failed   : {failed:,}")

if failed_rows:

    pd.DataFrame(failed_rows).to_csv(
        ROOT / "output" / "failed_indicators.csv",
        index=False
    )

    print("\nSaved -> output/failed_indicators.csv")