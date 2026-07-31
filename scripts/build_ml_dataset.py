# from pathlib import Path
# import pandas as pd
# from concurrent.futures import ThreadPoolExecutor, as_completed
# from tqdm import tqdm
# import os

# ROOT = Path(__file__).resolve().parent.parent
# PARQUET_DIR = ROOT / "parquet"
# OUTPUT_PATH = ROOT / "output" / "ml_dataset.parquet"

# MIN_HISTORY_DAYS = 210          # EMA200 needs ~200 days to be meaningful
# HORIZONS = [5, 20, 60]          # trading days forward
# THRESHOLDS = {5: 3.0, 20: 6.0, 60: 12.0}   # % gain thresholds for classification labels

# workers = min(32, (os.cpu_count() or 4) * 2)


# def build_features(path):
#     try:
#         df = pd.read_parquet(path)
#         if len(df) < MIN_HISTORY_DAYS:
#             return None

#         df = df.sort_values("Date").reset_index(drop=True)
#         ticker = path.stem
#         sec_type = "ETF" if path.parent.name == "ETF" else "STOCK"

#         # ---------- Features (only using data up to that row — no look-ahead) ----------
#         df["EMA50_dist"] = (df["Close"] - df["EMA50"]) / df["EMA50"] * 100
#         df["EMA200_dist"] = (df["Close"] - df["EMA200"]) / df["EMA200"] * 100
#         df["Return_5d"] = df["Close"].pct_change(5) * 100
#         df["Return_20d"] = df["Close"].pct_change(20) * 100
#         df["Return_60d"] = df["Close"].pct_change(60) * 100
#         df["Volume_avg20"] = df["Volume"].rolling(20).mean()
#         df["Volume_vs_avg"] = df["Volume"] / df["Volume_avg20"]

#         df["Ticker"] = ticker
#         df["Type"] = sec_type

#         # ---------- Labels (forward-looking — these use FUTURE data on purpose) ----------
#         for h in HORIZONS:
#             fwd_return = (df["Close"].shift(-h) / df["Close"] - 1) * 100
#             df[f"Label_return_{h}d"] = fwd_return
#             df[f"Label_up_{h}d"] = (fwd_return > THRESHOLDS[h]).astype("Int64")

#         feature_cols = [
#             "Ticker", "Type", "Date", "Close", "Volume",
#             "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
#             "Return_5d", "Return_20d", "Return_60d", "Volume_vs_avg",
#         ]
#         label_cols = [c for c in df.columns if c.startswith("Label_")]

#         out = df[feature_cols + label_cols].copy()

#         # Drop rows with no history yet, or no forward window yet (last `max(HORIZONS)` rows)
#         out = out.iloc[MIN_HISTORY_DAYS - 1 : -max(HORIZONS)]

#         return out if not out.empty else None

#     except Exception as e:
#         print(f"Failed {path.name}: {e}")
#         return None


# def main():
#     files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + list((PARQUET_DIR / "ETF").glob("*.parquet"))
#     print(f"Found {len(files)} tickers")

#     results = []
#     with ThreadPoolExecutor(max_workers=workers) as ex:
#         futures = {ex.submit(build_features, p): p for p in files}
#         for fut in tqdm(as_completed(futures), total=len(futures), desc="Building dataset"):
#             r = fut.result()
#             if r is not None:
#                 results.append(r)

#     print(f"Tickers with usable rows: {len(results)}")
#     full = pd.concat(results, ignore_index=True)
#     print(f"Total rows: {len(full):,}")

#     full.to_parquet(OUTPUT_PATH, index=False)
#     print(f"Saved to {OUTPUT_PATH}")

#     for h in HORIZONS:
#         rate = full[f"Label_up_{h}d"].mean() * 100
#         print(f"  {h}d: {rate:.1f}% of historical rows beat +{THRESHOLDS[h]}%")


# if __name__ == "__main__":
#     main()


# # """
# # build_ml_dataset_v2_light.py  —  Enhanced but laptop-safe feature engineering

# # Same rich features as v2, but:
# #   • No cross-sectional groupby (the RAM killer on 23M rows)
# #   • No interaction terms
# #   • float32 everywhere (halves memory)
# #   • ATR computed without pd.concat
# #   • Market context merged efficiently
# #   • ~25 features instead of 60+, but the BEST 25
# # """

# # from pathlib import Path
# # import pandas as pd
# # import numpy as np
# # from concurrent.futures import ThreadPoolExecutor, as_completed
# # from tqdm import tqdm
# # import os
# # import gc
# # import warnings
# # warnings.filterwarnings("ignore")

# # # ── CONFIG ─────────────────────────────────────────────────────────────────
# # ROOT = Path(__file__).resolve().parent.parent
# # PARQUET_DIR = ROOT / "parquet"
# # OUTPUT_PATH = ROOT / "output" / "ml_dataset_v2_light.parquet"

# # MIN_HISTORY_DAYS = 210
# # HORIZONS = [5, 20, 60]
# # THRESHOLDS = {5: 3.0, 20: 6.0, 60: 12.0}

# # MARKET_TICKERS = {"SPY": "spy", "QQQ": "qqq", "VIX": "vix"}
# # workers = min(16, (os.cpu_count() or 4) + 2)   # cap workers to save RAM


# # # ── MARKET CONTEXT (pre-loaded once, lightweight) ──────────────────────────
# # def load_market_context():
# #     market = {}
# #     for ticker, prefix in MARKET_TICKERS.items():
# #         p = PARQUET_DIR / "ETF" / f"{ticker}.parquet"
# #         if not p.exists():
# #             continue
# #         df = pd.read_parquet(p, columns=["Date", "Close"])
# #         df["Date"] = pd.to_datetime(df["Date"])
# #         df = df.sort_values("Date").reset_index(drop=True)

# #         if prefix in ("spy", "qqq"):
# #             for h in [5, 20, 60]:
# #                 df[f"{prefix}_ret_{h}d"] = df["Close"].pct_change(h).astype("float32") * 100
# #             df[f"{prefix}_ret_1d"] = df["Close"].pct_change(1).astype("float32") * 100
# #         elif prefix == "vix":
# #             df["vix_level"] = df["Close"].astype("float32")
# #             df["vix_chg_5d"] = df["Close"].pct_change(5).astype("float32") * 100
# #             df["vix_chg_20d"] = df["Close"].pct_change(20).astype("float32") * 100

# #         keep = ["Date"] + [c for c in df.columns if c != "Date" and c != "Close"]
# #         market[prefix] = df[keep]

# #     if not market:
# #         return None
# #     merged = None
# #     for name, df in market.items():
# #         merged = df if merged is None else merged.merge(df, on="Date", how="outer")
# #     return merged.sort_values("Date").reset_index(drop=True)


# # # ── PER-TICKER (lightweight, no concat, float32) ───────────────────────────
# # def build_features(path):
# #     try:
# #         df = pd.read_parquet(path)
# #         if len(df) < MIN_HISTORY_DAYS:
# #             return None

# #         df = df.sort_values("Date").reset_index(drop=True)
# #         ticker = path.stem
# #         sec_type = "ETF" if path.parent.name == "ETF" else "STOCK"

# #         # Downcast to float32 immediately
# #         for col in ["Open", "High", "Low", "Close", "Volume", "RSI14", "EMA50", "EMA200", "MACD_HIST"]:
# #             if col in df.columns:
# #                 df[col] = df[col].astype("float32")

# #         c = df["Close"]
# #         o = df["Open"]
# #         h = df["High"]
# #         l = df["Low"]
# #         v = df["Volume"]

# #         # ── Trend ─────────────────────────────────────────────────────────
# #         df["EMA50_dist"]  = ((c - df["EMA50"]) / df["EMA50"] * 100).astype("float32")
# #         df["EMA200_dist"] = ((c - df["EMA200"]) / df["EMA200"] * 100).astype("float32")
# #         df["EMA50_200_spread"] = ((df["EMA50"] - df["EMA200"]) / df["EMA200"] * 100).astype("float32")
# #         df["above_EMA200"] = (c > df["EMA200"]).astype("int8")

# #         # ── Returns ───────────────────────────────────────────────────────
# #         for w in [5, 20, 60]:
# #             df[f"Return_{w}d"] = (c.pct_change(w) * 100).astype("float32")

# #         # ── Volatility ────────────────────────────────────────────────────
# #         df["volatility_20d"] = (c.pct_change(1).rolling(20).std() * 100).astype("float32")
# #         df["volatility_60d"] = (c.pct_change(1).rolling(60).std() * 100).astype("float32")

# #         # ATR14 — no concat, pure numpy
# #         tr1 = h - l
# #         tr2 = (h - c.shift(1)).abs()
# #         tr3 = (l - c.shift(1)).abs()
# #         tr = np.maximum(np.maximum(tr1, tr2), tr3)
# #         df["ATR14_pct"] = (pd.Series(tr).rolling(14).mean() / c * 100).astype("float32")
# #         del tr1, tr2, tr3, tr

# #         # ── Bollinger ─────────────────────────────────────────────────────
# #         sma20 = c.rolling(20).mean()
# #         std20 = c.rolling(20).std()
# #         bb_width = (2 * std20) / (sma20 + 1e-9) * 100
# #         df["BB_position"] = ((c - sma20 + 2*std20) / (4*std20 + 1e-9)).astype("float32")
# #         df["BB_width"] = bb_width.astype("float32")
# #         del sma20, std20, bb_width

# #         # ── Stochastic K only (skip D to save cols) ───────────────────────
# #         low_14 = l.rolling(14).min()
# #         high_14 = h.rolling(14).max()
# #         df["Stoch_K"] = ((c - low_14) / (high_14 - low_14 + 1e-9) * 100).astype("float32")
# #         del low_14, high_14

# #         # ── 52-week distance ──────────────────────────────────────────────
# #         df["dist_52w_high"] = ((c - c.rolling(252).max()) / c.rolling(252).max() * 100).astype("float32")

# #         # ── Gap & range ───────────────────────────────────────────────────
# #         df["gap_pct"] = ((o - c.shift(1)) / c.shift(1) * 100).astype("float32")
# #         df["intraday_range_pct"] = ((h - l) / c * 100).astype("float32")

# #         # ── Volume ────────────────────────────────────────────────────────
# #         vol_avg20 = v.rolling(20).mean()
# #         df["Volume_vs_avg20"] = (v / (vol_avg20 + 1e-9)).astype("float32")
# #         df["Volume_trend"] = (v.rolling(5).mean() / (vol_avg20 + 1e-9)).astype("float32")
# #         del vol_avg20

# #         # ── Vol-adjusted momentum ─────────────────────────────────────────
# #         df["Ret20d_vol_adj"] = (df["Return_20d"] / (df["volatility_20d"] + 1e-9)).astype("float32")

# #         # ── Momentum acceleration ─────────────────────────────────────────
# #         df["mom_accel_5_20"] = (df["Return_5d"] - df["Return_20d"]).astype("float32")

# #         # ── Mean reversion z ──────────────────────────────────────────────
# #         sma20 = c.rolling(20).mean()
# #         std20 = c.rolling(20).std()
# #         df["dist_SMA20_z"] = ((c - sma20) / (std20 + 1e-9)).astype("float32")
# #         del sma20, std20

# #         # ── Seasonality (int8 to save memory) ─────────────────────────────
# #         df["Date"] = pd.to_datetime(df["Date"])
# #         df["month"] = df["Date"].dt.month.astype("int8")
# #         df["quarter"] = df["Date"].dt.quarter.astype("int8")
# #         df["dayofweek"] = df["Date"].dt.dayofweek.astype("int8")

# #         # ── Metadata ──────────────────────────────────────────────────────
# #         df["Ticker"] = ticker
# #         df["Type"] = sec_type

# #         # ── Labels ────────────────────────────────────────────────────────
# #         for h in HORIZONS:
# #             fwd = (c.shift(-h) / c - 1) * 100
# #             df[f"Label_return_{h}d"] = fwd.astype("float32")
# #             df[f"Label_up_{h}d"] = (fwd > THRESHOLDS[h]).astype("int8")

# #         # ── Select & trim ─────────────────────────────────────────────────
# #         feature_cols = [
# #             "Ticker", "Type", "Date", "Close", "Volume",
# #             "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
# #             "EMA50_200_spread", "above_EMA200",
# #             "Return_5d", "Return_20d", "Return_60d",
# #             "volatility_20d", "volatility_60d", "ATR14_pct",
# #             "BB_position", "BB_width", "Stoch_K",
# #             "dist_52w_high", "gap_pct", "intraday_range_pct",
# #             "Volume_vs_avg20", "Volume_trend",
# #             "Ret20d_vol_adj", "mom_accel_5_20", "dist_SMA20_z",
# #             "month", "quarter", "dayofweek",
# #         ]
# #         label_cols = [c for c in df.columns if c.startswith("Label_")]

# #         out = df[feature_cols + label_cols].copy()
# #         out = out.iloc[MIN_HISTORY_DAYS - 1 : -max(HORIZONS)]

# #         # Force garbage collection before returning
# #         gc.collect()
# #         return out if not out.empty else None

# #     except Exception as e:
# #         print(f"Failed {path.name}: {e}")
# #         return None


# # # ── MAIN ───────────────────────────────────────────────────────────────────
# # def main():
# #     files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + list((PARQUET_DIR / "ETF").glob("*.parquet"))
# #     print(f"Found {len(files)} tickers  |  Workers: {workers}")

# #     market_df = load_market_context()

# #     results = []
# #     with ThreadPoolExecutor(max_workers=workers) as ex:
# #         futures = {ex.submit(build_features, p): p for p in files}
# #         for fut in tqdm(as_completed(futures), total=len(futures), desc="Building features"):
# #             r = fut.result()
# #             if r is not None:
# #                 results.append(r)

# #     print(f"Tickers with usable rows: {len(results)}")
# #     if not results:
# #         return

# #     print("Concatenating...")
# #     full = pd.concat(results, ignore_index=True)
# #     del results
# #     gc.collect()
# #     print(f"Total rows: {len(full):,}  |  Columns: {full.shape[1]}")

# #     # Merge market context (left join, lightweight)
# #     if market_df is not None and not market_df.empty:
# #         print("Merging market context...")
# #         full["Date"] = pd.to_datetime(full["Date"])
# #         mkt_cols = [c for c in market_df.columns if c != "Close"]
# #         full = full.merge(market_df[mkt_cols], on="Date", how="left")

# #         # Light interactions computed on the fly (no extra cols stored)
# #         if "spy_ret_20d" in full.columns:
# #             full["rel_momentum_20d"] = (full["Return_20d"] - full["spy_ret_20d"]).astype("float32")
# #         if "vix_level" in full.columns:
# #             full["Return_20d_vs_VIX"] = (full["Return_20d"] / (full["vix_level"] + 1e-9)).astype("float32")

# #     print("Saving...")
# #     full.to_parquet(OUTPUT_PATH, index=False, compression="zstd")
# #     print(f"Saved to {OUTPUT_PATH}")
# #     print(f"Final: {full.shape[0]:,} rows × {full.shape[1]} columns")

# #     for h in HORIZONS:
# #         rate = full[f"Label_up_{h}d"].mean() * 100
# #         print(f"  {h}d: {rate:.1f}% beat +{THRESHOLDS[h]}%")

# #     # Memory report
# #     mem_mb = full.memory_usage(deep=True).sum() / 1024**2
# #     print(f"Dataset memory: {mem_mb:.0f} MB")


# # if __name__ == "__main__":
# #     main()



from pathlib import Path
import pandas as pd
import numpy as np
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import os

ROOT = Path(__file__).resolve().parent.parent
PARQUET_DIR = ROOT / "parquet"
OUTPUT_PATH = ROOT / "output" / "ml_dataset.parquet"

MIN_HISTORY_DAYS = 210
HORIZONS = [5, 20, 60]
THRESHOLDS = {5: 3.0, 20: 6.0, 60: 12.0}
MIN_PRICE = 5.0  # matches your Path 1 screener floor

workers = min(32, (os.cpu_count() or 4) * 2)


def load_spy_returns():
    """Load SPY once, compute its rolling returns — used for relative strength."""
    spy_path = PARQUET_DIR / "ETF" / "SPY.parquet"
    spy = pd.read_parquet(spy_path).sort_values("Date").reset_index(drop=True)
    spy["SPY_Return_5d"] = spy["Close"].pct_change(5) * 100
    spy["SPY_Return_20d"] = spy["Close"].pct_change(20) * 100
    spy["SPY_Return_60d"] = spy["Close"].pct_change(60) * 100
    return spy[["Date", "SPY_Return_5d", "SPY_Return_20d", "SPY_Return_60d"]]


def build_features(path, spy_returns):
    try:
        df = pd.read_parquet(path)
        if len(df) < MIN_HISTORY_DAYS:
            return None

        df = df.sort_values("Date").reset_index(drop=True)
        ticker = path.stem
        sec_type = "ETF" if path.parent.name == "ETF" else "STOCK"

        # ---------- Existing indicator-based features ----------
        df["EMA50_dist"] = (df["Close"] - df["EMA50"]) / df["EMA50"] * 100
        df["EMA200_dist"] = (df["Close"] - df["EMA200"]) / df["EMA200"] * 100
        df["Return_5d"] = df["Close"].pct_change(5) * 100
        df["Return_20d"] = df["Close"].pct_change(20) * 100
        df["Return_60d"] = df["Close"].pct_change(60) * 100
        df["Volume_avg20"] = df["Volume"].rolling(20).mean()
        df["Volume_vs_avg"] = df["Volume"] / df["Volume_avg20"]

        # ---------- Support / Resistance ----------
        for w in (20, 50, 100):
            roll_high = df["Close"].rolling(w).max()
            roll_low = df["Close"].rolling(w).min()
            df[f"Dist_to_resistance_{w}d"] = (roll_high - df["Close"]) / df["Close"] * 100
            df[f"Dist_to_support_{w}d"] = (df["Close"] - roll_low) / df["Close"] * 100

        # ---------- Volatility ----------
        prev_close = df["Close"].shift(1)
        true_range = pd.concat([
            df["High"] - df["Low"],
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ], axis=1).max(axis=1)
        df["ATR14"] = true_range.rolling(14).mean()
        df["ATR14_pct"] = df["ATR14"] / df["Close"] * 100  # normalized, comparable across price levels

        daily_ret = df["Close"].pct_change()
        df["Volatility_20d"] = daily_ret.rolling(20).std() * 100

        sma20 = df["Close"].rolling(20).mean()
        std20 = df["Close"].rolling(20).std()
        bb_upper = sma20 + 2 * std20
        bb_lower = sma20 - 2 * std20
        df["BB_width_pct"] = (bb_upper - bb_lower) / sma20 * 100

        # ---------- Relative strength vs SPY ----------
        df = df.merge(spy_returns, on="Date", how="left")
        df["RelStrength_5d"] = df["Return_5d"] - df["SPY_Return_5d"]
        df["RelStrength_20d"] = df["Return_20d"] - df["SPY_Return_20d"]
        df["RelStrength_60d"] = df["Return_60d"] - df["SPY_Return_60d"]

        # ---------- Internal buy/sell consensus (signed vote, -4 to +4) ----------
        vote_ema50 = np.where(df["Close"] > df["EMA50"], 1, -1)
        vote_ema200 = np.where(df["Close"] > df["EMA200"], 1, -1)
        vote_macd = np.where(df["MACD_HIST"] > 0, 1, -1)
        vote_rsi = np.select(
            [df["RSI14"] > 70, df["RSI14"] < 30, df["RSI14"].between(40, 65)],
            [-1, -1, 1],
            default=0
        )
        df["Consensus_Score"] = vote_ema50 + vote_ema200 + vote_macd + vote_rsi

        df["Ticker"] = ticker
        df["Type"] = sec_type

        # ---------- Labels ----------
        for h in HORIZONS:
            fwd_return = (df["Close"].shift(-h) / df["Close"] - 1) * 100
            df[f"Label_return_{h}d"] = fwd_return
            df[f"Label_up_{h}d"] = (fwd_return > THRESHOLDS[h]).astype("Int64")

        feature_cols = [
            "Ticker", "Type", "Date", "Close", "Volume",
            "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
            "Return_5d", "Return_20d", "Return_60d", "Volume_vs_avg",
            "Dist_to_resistance_20d", "Dist_to_support_20d",
            "Dist_to_resistance_50d", "Dist_to_support_50d",
            "Dist_to_resistance_100d", "Dist_to_support_100d",
            "ATR14_pct", "Volatility_20d", "BB_width_pct",
            "RelStrength_5d", "RelStrength_20d", "RelStrength_60d",
            "Consensus_Score",
        ]
        label_cols = [c for c in df.columns if c.startswith("Label_")]

        out = df[feature_cols + label_cols].copy()

        # Drop warm-up rows (need 100d rolling + MIN_HISTORY_DAYS) and no-forward-window rows
        start_idx = max(MIN_HISTORY_DAYS, 100) - 1
        out = out.iloc[start_idx: -max(HORIZONS)]

        # Apply price floor — matches your live screener's usable universe
        out = out[out["Close"] >= MIN_PRICE]

        return out if not out.empty else None

    except Exception as e:
        print(f"Failed {path.name}: {e}")
        return None


def main():
    print("Loading SPY reference data...")
    spy_returns = load_spy_returns()

    exclusion_path = ROOT / "output" / "excluded_tickers.txt"
    excluded = set()
    if exclusion_path.exists():
        excluded = set(pd.read_csv(exclusion_path, header=None)[0].str.strip())
        print(f"Loaded {len(excluded)} tickers to exclude (bad/unadjusted price data)")

    files = list((PARQUET_DIR / "STOCK").glob("*.parquet")) + list((PARQUET_DIR / "ETF").glob("*.parquet"))
    files = [f for f in files if f.stem not in excluded]
    print(f"Found {len(files)} tickers after exclusion")

    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(build_features, p, spy_returns): p for p in files}
        for fut in tqdm(as_completed(futures), total=len(futures), desc="Building dataset"):
            r = fut.result()
            if r is not None:
                results.append(r)

    print(f"Tickers with usable rows: {len(results)}")
    full = pd.concat(results, ignore_index=True)
    print(f"Total rows: {len(full):,}")

    full.to_parquet(OUTPUT_PATH, index=False)
    print(f"Saved to {OUTPUT_PATH}")

    for h in HORIZONS:
        rate = full[f"Label_up_{h}d"].mean() * 100
        print(f"  {h}d: {rate:.1f}% of historical rows beat threshold")


if __name__ == "__main__":
    main()