from pathlib import Path
import pandas as pd
import lightgbm as lgb
import joblib
import os

ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT / "output" / "ml_dataset.parquet"
MODEL_DIR = ROOT / "output" / "models"
MODEL_DIR.mkdir(exist_ok=True)

HORIZONS = [5, 20, 60]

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

WINSOR_LOWER_PCT = 0.01
WINSOR_UPPER_PCT = 0.99


def winsorize(series):
    lo, hi = series.quantile([WINSOR_LOWER_PCT, WINSOR_UPPER_PCT])
    return series.clip(lo, hi)


def train_for_horizon(h):
    return_col = f"Label_return_{h}d"
    up_col = f"Label_up_{h}d"

    needed_cols = FEATURE_COLS + [return_col, up_col]
    df = pd.read_parquet(DATASET_PATH, columns=needed_cols)
    df = df.dropna(subset=needed_cols)
    print(f"\n[{h}d] Training on {len(df):,} rows")

    # Regressor: predicts expected % return (drives the ranking)
    y_reg = winsorize(df[return_col])
    regressor = lgb.LGBMRegressor(
        objective="huber", n_estimators=300, learning_rate=0.05,
        max_depth=6, num_leaves=31, subsample=0.8, colsample_bytree=0.8,
        random_state=42, verbosity=-1, n_jobs=max(1, os.cpu_count() - 1), max_bin=127,
    )
    regressor.fit(df[FEATURE_COLS], y_reg)

    # Classifier: predicts probability of beating the threshold ("Conviction %")
    y_clf = df[up_col]
    classifier = lgb.LGBMClassifier(
        n_estimators=300, learning_rate=0.05, max_depth=6, num_leaves=31,
        subsample=0.8, colsample_bytree=0.8, random_state=42, verbosity=-1,
        n_jobs=max(1, os.cpu_count() - 1), max_bin=127,
    )
    classifier.fit(df[FEATURE_COLS], y_clf)

    bundle = {
        "regressor": regressor, "classifier": classifier,
        "feature_cols": FEATURE_COLS, "horizon": h,
    }
    path = MODEL_DIR / f"model_{h}d_final.pkl"
    joblib.dump(bundle, path)
    print(f"[{h}d] Saved to {path}")

    imp = pd.Series(regressor.feature_importances_, index=FEATURE_COLS).sort_values(ascending=False)
    print(f"[{h}d] Top 5 features: {list(imp.head(5).index)}")


def main():
    for h in HORIZONS:
        train_for_horizon(h)


if __name__ == "__main__":
    main()