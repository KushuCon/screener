from pathlib import Path
import pandas as pd
import numpy as np
import lightgbm as lgb
import gc
import os

ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT / "output" / "ml_dataset.parquet"

HORIZON = 20
RETURN_LABEL_COL = f"Label_return_{HORIZON}d"

YEAR_MIN = 2018
ROLLING_TRAIN_YEARS = 3
TOP_K = 50

# Liquidity floor for picks — filters out illiquid names AT INFERENCE ONLY.
# Training data is untouched, so the model still learns from the full universe.
MIN_DOLLAR_VOLUME = 1_000_000

# Clip training targets at these percentiles before fitting — stops a handful
# of freak outlier returns (data glitches, halts, extreme spikes) from
# dominating the loss and dragging the model toward chasing them.
WINSOR_LOWER_PCT = 0.01
WINSOR_UPPER_PCT = 0.99

FEATURE_COLS = [
    "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
    "Return_5d", "Return_20d", "Return_60d", "Volume_vs_avg",
    "Dist_to_resistance_20d", "Dist_to_support_20d",
    "Dist_to_resistance_50d", "Dist_to_support_50d",
    "Dist_to_resistance_100d", "Dist_to_support_100d",
    "ATR14_pct", "Volatility_20d", "BB_width_pct",
    "RelStrength_5d", "RelStrength_20d", "RelStrength_60d",
    "Consensus_Score",
]


def load_data():
    needed_cols = FEATURE_COLS + [RETURN_LABEL_COL, "Date", "Ticker", "Close", "Volume", "Volatility_20d"]
    needed_cols = list(dict.fromkeys(needed_cols))  # dedupe (Volatility_20d already in FEATURE_COLS)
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


def winsorize(series):
    lo, hi = series.quantile([WINSOR_LOWER_PCT, WINSOR_UPPER_PCT])
    return series.clip(lo, hi)


def evaluate_topk_for_year(model, test_df, sample_dates):
    rows = []
    for d in sample_dates:
        day_df = test_df[test_df["Date"] == d]
        if len(day_df) < TOP_K:
            continue

        X = day_df[FEATURE_COLS]
        pred_return = model.predict(X)
        day_df = day_df.assign(pred_return=pred_return)

        # Only consider liquid names as real, tradable candidates
        candidates = day_df[day_df["Dollar_Volume"] >= MIN_DOLLAR_VOLUME]
        if len(candidates) < TOP_K:
            candidates = day_df  # fallback if liquidity filter is too strict for this date

        # Risk-adjusted ranking: reward return, penalize volatility, instead of
        # chasing raw predicted return regardless of how bumpy the ride is.
        candidates = candidates.assign(
            risk_adj_score=candidates["pred_return"] / (candidates["Volatility_20d"] + 1.0)
        )
        top_picks = candidates.sort_values("risk_adj_score", ascending=False).head(TOP_K)

        universe_avg_return = day_df[RETURN_LABEL_COL].mean()
        topk_avg_return = top_picks[RETURN_LABEL_COL].mean()

        spy_row = day_df[day_df["Ticker"] == "SPY"]
        spy_return = spy_row[RETURN_LABEL_COL].iloc[0] if not spy_row.empty else np.nan

        rows.append({
            "Date": d,
            "TopK_avg_return": topk_avg_return,
            "Universe_avg_return": universe_avg_return,
            "SPY_return": spy_return,
            "TopK_avg_price": top_picks["Close"].mean(),
            "Universe_avg_price": day_df["Close"].mean(),
            "TopK_avg_volatility": top_picks["Volatility_20d"].mean(),
            "Universe_avg_volatility": day_df["Volatility_20d"].mean(),
            "TopK_avg_dollar_vol": top_picks["Dollar_Volume"].mean(),
            "n_universe": len(day_df),
        })

    return pd.DataFrame(rows)


def main():
    print(f"Loading dataset for {HORIZON}-day horizon (from {YEAR_MIN} onward)...")
    df = load_data()
    print(f"Rows after filtering: {len(df):,}\n")

    years = sorted(df["Year"].unique())
    all_period_results = []
    final_model = None

    for i in range(ROLLING_TRAIN_YEARS, len(years)):
        test_year = years[i]
        train_years = [y for y in years[:i] if y > test_year - ROLLING_TRAIN_YEARS - 1]
        if not train_years:
            continue

        train = df[df["Year"].isin(train_years)]
        test = df[df["Year"] == test_year]
        if len(test) < 1000:
            continue

        print(f"Training on {train_years[0]}-{train_years[-1]}, testing top-{TOP_K} on {test_year}...")

        y_train = winsorize(train[RETURN_LABEL_COL])

        model = lgb.LGBMRegressor(
            objective="huber",       # robust to outlier returns, unlike plain MSE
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
        model.fit(train[FEATURE_COLS], y_train)

        sample_dates = get_nonoverlapping_dates(test["Date"])
        year_results = evaluate_topk_for_year(model, test, sample_dates)
        year_results["test_year"] = test_year
        all_period_results.append(year_results)

        final_model = model  # keep the last one for feature importance / saving

        del train, test, y_train
        gc.collect()

    combined = pd.concat(all_period_results, ignore_index=True)

    print("\n=== Per-year Precision@K summary ===")
    yearly = combined.groupby("test_year").agg(
        TopK_avg_return=("TopK_avg_return", "mean"),
        Universe_avg_return=("Universe_avg_return", "mean"),
        SPY_avg_return=("SPY_return", "mean"),
        TopK_avg_price=("TopK_avg_price", "mean"),
        Universe_avg_price=("Universe_avg_price", "mean"),
        TopK_avg_volatility=("TopK_avg_volatility", "mean"),
        Universe_avg_volatility=("Universe_avg_volatility", "mean"),
        n_periods=("Date", "count"),
    ).round(2)
    print(yearly.to_string())

    print("\n=== Overall (all non-overlapping periods, all years) ===")
    print(f"Avg Top-{TOP_K} return per {HORIZON}d period: {combined['TopK_avg_return'].mean():.2f}%")
    print(f"Avg universe (random pick) return per period: {combined['Universe_avg_return'].mean():.2f}%")
    print(f"Avg SPY return per period:                    {combined['SPY_return'].mean():.2f}%")

    print("\n=== Pick profile: is the model chasing risky/illiquid names? ===")
    print(f"Top-{TOP_K} avg price:      ${combined['TopK_avg_price'].mean():.2f}  "
          f"(universe avg: ${combined['Universe_avg_price'].mean():.2f})")
    print(f"Top-{TOP_K} avg volatility: {combined['TopK_avg_volatility'].mean():.2f}%  "
          f"(universe avg: {combined['Universe_avg_volatility'].mean():.2f}%)")
    print(f"Top-{TOP_K} avg $ volume:   ${combined['TopK_avg_dollar_vol'].mean():,.0f}")

    combined_sorted = combined.sort_values("Date")
    cap_topk, cap_universe, cap_spy = 100.0, 100.0, 100.0
    for _, row in combined_sorted.iterrows():
        cap_topk *= (1 + row["TopK_avg_return"] / 100)
        cap_universe *= (1 + row["Universe_avg_return"] / 100)
        if not pd.isna(row["SPY_return"]):
            cap_spy *= (1 + row["SPY_return"] / 100)

    print(f"\n=== Compounded growth of ₹100, {years[ROLLING_TRAIN_YEARS]}-{years[-1]} ===")
    print(f"Top-{TOP_K} strategy (regression): {cap_topk:.2f}")
    print(f"Random universe pick:              {cap_universe:.2f}")
    print(f"Buy & hold SPY:                    {cap_spy:.2f}")

    print("\n=== Feature importance (from final fold's model) ===")
    importance = pd.Series(final_model.feature_importances_, index=FEATURE_COLS).sort_values(ascending=False)
    print(importance.to_string())

    combined.to_csv(ROOT / "output" / "backtest_topk_regression_results.csv", index=False)
    print(f"\nSaved detailed results to output/backtest_topk_regression_results.csv")


if __name__ == "__main__":
    main()