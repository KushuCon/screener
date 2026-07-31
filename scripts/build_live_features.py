from pathlib import Path
import pandas as pd
import numpy as np
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import os

ROOT = Path(__file__).resolve().parent.parent
PARQUET_DIR = ROOT / "parquet"
OUTPUT_PATH = ROOT / "output" / "live_features.parquet"
MIN_HISTORY_DAYS = 210
MIN_PRICE = 5.0

workers = min(32, (os.cpu_count() or 4) * 2)


def load_spy_returns():
    spy_path = PARQUET_DIR / "ETF" / "SPY.parquet"
    spy = pd.read_parquet(spy_path).sort_values("Date").reset_index(drop=True)
    spy["SPY_Return_5d"] = spy["Close"].pct_change(5) * 100
    spy["SPY_Return_20d"] = spy["Close"].pct_change(20) * 100
    spy["SPY_Return_60d"] = spy["Close"].pct_change(60) * 100
    return spy[["Date", "SPY_Return_5d", "SPY_Return_20d", "SPY_Return_60d"]]


def build_latest_row(path, spy_returns):
    try:
        df = pd.read_parquet(path)
        if len(df) < MIN_HISTORY_DAYS:
            return None

        df = df.sort_values("Date").reset_index(drop=True)
        ticker = path.stem
        sec_type = "ETF" if path.parent.name == "ETF" else "STOCK"

        if df["Close"].iloc[-1] < MIN_PRICE:
            return None

        df["EMA50_dist"] = (df["Close"] - df["EMA50"]) / df["EMA50"] * 100
        df["EMA200_dist"] = (df["Close"] - df["EMA200"]) / df["EMA200"] * 100
        df["Return_5d"] = df["Close"].pct_change(5) * 100
        df["Return_20d"] = df["Close"].pct_change(20) * 100
        df["Return_60d"] = df["Close"].pct_change(60) * 100
        df["Volume_avg20"] = df["Volume"].rolling(20).mean()
        df["Volume_vs_avg"] = df["Volume"] / df["Volume_avg20"]

        for w in (20, 50, 100):
            roll_high = df["Close"].rolling(w).max()
            roll_low = df["Close"].rolling(w).min()
            df[f"Dist_to_resistance_{w}d"] = (roll_high - df["Close"]) / df["Close"] * 100
            df[f"Dist_to_support_{w}d"] = (df["Close"] - roll_low) / df["Close"] * 100

        prev_close = df["Close"].shift(1)
        true_range = pd.concat([
            df["High"] - df["Low"],
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ], axis=1).max(axis=1)
        df["ATR14"] = true_range.rolling(14).mean()
        df["ATR14_pct"] = df["ATR14"] / df["Close"] * 100

        daily_ret = df["Close"].pct_change()
        df["Volatility_20d"] = daily_ret.rolling(20).std() * 100

        sma20 = df["Close"].rolling(20).mean()
        std20 = df["Close"].rolling(20).std()
        bb_upper = sma20 + 2 * std20
        bb_lower = sma20 - 2 * std20
        df["BB_width_pct"] = (bb_upper - bb_lower) / sma20 * 100

        df = df.merge(spy_returns, on="Date", how="left")
        df["RelStrength_5d"] = df["Return_5d"] - df["SPY_Return_5d"]
        df["RelStrength_20d"] = df["Return_20d"] - df["SPY_Return_20d"]
        df["RelStrength_60d"] = df["Return_60d"] - df["SPY_Return_60d"]

        vote_ema50 = np.where(df["Close"] > df["EMA50"], 1, -1)
        vote_ema200 = np.where(df["Close"] > df["EMA200"], 1, -1)
        vote_macd = np.where(df["MACD_HIST"] > 0, 1, -1)
        vote_rsi = np.select(
            [df["RSI14"] > 70, df["RSI14"] < 30, df["RSI14"].between(40, 65)],
            [-1, -1, 1], default=0
        )
        df["Consensus_Score"] = vote_ema50 + vote_ema200 + vote_macd + vote_rsi

        df["Ticker"] = ticker
        df["Type"] = sec_type
        df["Dollar_Volume"] = df["Close"] * df["Volume"]

        latest = df.iloc[[-1]].copy()  # only the most recent row — this is a LIVE snapshot, not training data
        return latest

    except Exception as e:
        print(f"Failed {path.name}: {e}")
        return None


def main():
    print("Loading SPY reference data...")
    spy_returns = load_spy_returns()

    files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + list((PARQUET_DIR / "ETF").glob("*.parquet"))
    print(f"Found {len(files)} tickers")

    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(build_latest_row, p, spy_returns): p for p in files}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Building live snapshot"):
            r = fut.result()
            if r is not None:
                results.append(r)

    full = pd.concat(results, ignore_index=True)
    full.to_parquet(OUTPUT_PATH, index=False)
    print(f"\nSaved {len(full):,} tickers' live features to {OUTPUT_PATH}")
    print(f"As of latest date: {full['Date'].max()}")


if __name__ == "__main__":
    main()