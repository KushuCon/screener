from pathlib import Path
import pandas as pd
import numpy as np
import lightgbm as lgb
import gc
import os

ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT / "output" / "ml_dataset_v2.parquet"

HORIZON = 20
RETURN_LABEL_COL = f"Label_return_{HORIZON}d"

YEAR_MIN = 2018
ROLLING_TRAIN_YEARS = 3
K_VALUES = [5, 10, 15, 20, 30] # compare precision at different pick counts
MIN_DOLLAR_VOLUME = 10_000_000

FEATURE_COLS = [
    "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
    "Return_5d", "Return_20d", "Return_60d", "Volume_vs_avg",
    "Dist_to_resistance_20d", "Dist_to_support_20d",
    "Dist_to_resistance_50d", "Dist_to_support_50d",
    "Dist_to_resistance_100d", "Dist_to_support_100d",
    "ATR14_pct", "Volatility_20d", "BB_width_pct",
    "RelStrength_5d", "RelStrength_20d", "RelStrength_60d",
    "SectorRelStrength_5d", "SectorRelStrength_20d", "SectorRelStrength_60d",
    "SectorMomentum_5d", "SectorMomentum_20d", "SectorMomentum_60d",
    "Consensus_Score",
]


def load_data():
    needed_cols = FEATURE_COLS + [RETURN_LABEL_COL, "Date", "Ticker", "Close", "Volume", "Volatility_20d"]
    needed_cols = list(dict.fromkeys(needed_cols))
    df = pd.read_parquet(DATASET_PATH, columns=needed_cols)
    df["Date"] = pd.to_datetime(df["Date"])
    df["Year"] = df["Date"].dt.year
    df = df[df["Year"] >= YEAR_MIN]
    df = df.dropna(subset=FEATURE_COLS + [RETURN_LABEL_COL])
    df["Dollar_Volume"] = df["Close"] * df["Volume"]
    float_cols = df.select_dtypes(include="float64").columns
    df[float_cols] = df[float_cols].astype("float32")
    return df


def get_nonoverlapping_dates(all_dates, step=HORIZON):
    uniq = sorted(all_dates.unique())
    return uniq[::step]


def make_relevance_label(returns):
    """LambdaRank needs integer relevance buckets, not raw floats.
    Bucket returns into 0-4 (worst to best) within each date via quantiles."""
    return pd.qcut(returns.rank(method="first"), 5, labels=False)


def main():
    print(f"Loading dataset for {HORIZON}-day horizon (from {YEAR_MIN} onward)...")
    df = load_data()
    print(f"Rows after filtering: {len(df):,}\n")

    years = sorted(df["Year"].unique())
    all_period_results = {k: [] for k in K_VALUES}

    for i in range(ROLLING_TRAIN_YEARS, len(years)):
        test_year = years[i]
        train_years = [y for y in years[:i] if y > test_year - ROLLING_TRAIN_YEARS - 1]
        if not train_years:
            continue

        train = df[df["Year"].isin(train_years)].sort_values("Date").reset_index(drop=True)
        test = df[df["Year"] == test_year]
        if len(test) < 1000:
            continue

        print(f"Training on {train_years[0]}-{train_years[-1]}, testing on {test_year}...")

        # LambdaRank needs a relevance label per row, grouped by Date
        train = train.groupby("Date", group_keys=False).apply(
            lambda g: g.assign(relevance=make_relevance_label(g[RETURN_LABEL_COL]))
        )
        group_sizes = train.groupby("Date").size().values

        model = lgb.LGBMRanker(
            objective="lambdarank",
            n_estimators=300,
            learning_rate=0.05,
            max_depth=6,
            num_leaves=31,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            verbosity=-1,
            n_jobs=max(1, os.cpu_count() - 1),
            max_bin=127,
        )
        model.fit(train[FEATURE_COLS], train["relevance"], group=group_sizes)

        sample_dates = get_nonoverlapping_dates(test["Date"])
        for d in sample_dates:
            day_df = test[test["Date"] == d]
            if len(day_df) < max(K_VALUES):
                continue

            X = day_df[FEATURE_COLS]
            score = model.predict(X)
            day_df = day_df.assign(rank_score=score)

            candidates = day_df[day_df["Dollar_Volume"] >= MIN_DOLLAR_VOLUME]
            if len(candidates) < max(K_VALUES):
                candidates = day_df

            ranked = candidates.sort_values("rank_score", ascending=False)
            universe_avg = day_df[RETURN_LABEL_COL].mean()
            spy_row = day_df[day_df["Ticker"] == "SPY"]
            spy_return = spy_row[RETURN_LABEL_COL].iloc[0] if not spy_row.empty else np.nan

            for k in K_VALUES:
                topk = ranked.head(k)
                all_period_results[k].append({
                    "Date": d, "test_year": test_year,
                    "TopK_avg_return": topk[RETURN_LABEL_COL].mean(),
                    "Universe_avg_return": universe_avg,
                    "SPY_return": spy_return,
                })

        del train, test, model
        gc.collect()

    print("\n" + "=" * 60)
    for k in K_VALUES:
        combined = pd.DataFrame(all_period_results[k])
        print(f"\n=== Top-{k} results ===")
        yearly = combined.groupby("test_year").agg(
            TopK_avg_return=("TopK_avg_return", "mean"),
            Universe_avg_return=("Universe_avg_return", "mean"),
            SPY_avg_return=("SPY_return", "mean"),
        ).round(2)
        print(yearly.to_string())

        combined_sorted = combined.sort_values("Date")
        cap_topk, cap_universe, cap_spy = 100.0, 100.0, 100.0
        for _, row in combined_sorted.iterrows():
            cap_topk *= (1 + row["TopK_avg_return"] / 100)
            cap_universe *= (1 + row["Universe_avg_return"] / 100)
            if not pd.isna(row["SPY_return"]):
                cap_spy *= (1 + row["SPY_return"] / 100)

        print(f"Compounded (₹100): Top-{k}={cap_topk:.2f} | Random={cap_universe:.2f} | SPY={cap_spy:.2f}")


if __name__ == "__main__":
    main()