# from pathlib import Path
# import pandas as pd
# import numpy as np
# import lightgbm as lgb
# from sklearn.metrics import roc_auc_score, precision_score, recall_score, accuracy_score
# import joblib

# ROOT = Path(__file__).resolve().parent.parent
# DATASET_PATH = ROOT / "output" / "ml_dataset.parquet"
# MODEL_DIR = ROOT / "output" / "models"
# MODEL_DIR.mkdir(exist_ok=True)

# HORIZON = 20  # change to 5 or 60 to run the other horizons later
# LABEL_COL = f"Label_up_{HORIZON}d"
# RETURN_LABEL_COL = f"Label_return_{HORIZON}d"

# FEATURE_COLS = [
#     "RSI14", "EMA50_dist", "EMA200_dist", "MACD_HIST",
#     "Return_5d", "Return_20d", "Return_60d", "Volume_vs_avg",
#     "Dist_to_resistance_20d", "Dist_to_support_20d",
#     "Dist_to_resistance_50d", "Dist_to_support_50d",
#     "Dist_to_resistance_100d", "Dist_to_support_100d",
#     "ATR14_pct", "Volatility_20d", "BB_width_pct",
#     "RelStrength_5d", "RelStrength_20d", "RelStrength_60d",
#     "Consensus_Score",
# ]


# def load_data():
#     df = pd.read_parquet(DATASET_PATH)
#     df["Date"] = pd.to_datetime(df["Date"])
#     df["Year"] = df["Date"].dt.year
#     df = df.dropna(subset=FEATURE_COLS + [LABEL_COL, RETURN_LABEL_COL])
#     return df


# def walk_forward_eval(df):
#     years = sorted(df["Year"].unique())
#     results = []

#     # need at least 3 years of training history before we test the 4th
#     for i in range(3, len(years)):
#         test_year = years[i]
#         train_years = years[:i]

#         train = df[df["Year"].isin(train_years)]
#         test = df[df["Year"] == test_year]

#         if len(test) < 1000:
#             continue

#         X_train, y_train = train[FEATURE_COLS], train[LABEL_COL]
#         X_test, y_test = test[FEATURE_COLS], test[LABEL_COL]

#         model = lgb.LGBMClassifier(
#             n_estimators=300,
#             learning_rate=0.05,
#             max_depth=6,
#             num_leaves=31,
#             subsample=0.8,
#             colsample_bytree=0.8,
#             random_state=42,
#             verbosity=-1,
#         )
#         model.fit(X_train, y_train)

#         pred_proba = model.predict_proba(X_test)[:, 1]
#         pred_label = (pred_proba >= 0.5).astype(int)

#         auc = roc_auc_score(y_test, pred_proba)
#         acc = accuracy_score(y_test, pred_label)
#         prec = precision_score(y_test, pred_label, zero_division=0)
#         rec = recall_score(y_test, pred_label, zero_division=0)
#         baseline_rate = y_test.mean()  # naive "always predict majority" comparison

#         results.append({
#             "test_year": test_year, "train_years": f"{train_years[0]}-{train_years[-1]}",
#             "n_train": len(train), "n_test": len(test),
#             "auc": round(auc, 3), "accuracy": round(acc, 3),
#             "precision": round(prec, 3), "recall": round(rec, 3),
#             "positive_rate": round(baseline_rate, 3),
#         })

#         print(f"Test {test_year} (trained on {train_years[0]}-{train_years[-1]}): "
#               f"AUC={auc:.3f} | Precision={prec:.3f} | Recall={rec:.3f} | "
#               f"Base rate={baseline_rate:.3f}")

#     return pd.DataFrame(results), model  # returns the LAST trained model


# def main():
#     print(f"Loading dataset for {HORIZON}-day horizon...")
#     df = load_data()
#     print(f"Rows after dropna: {len(df):,}")
#     print(f"Years available: {sorted(df['Year'].unique())}\n")

#     results, final_model = walk_forward_eval(df)

#     print("\n=== Walk-forward summary ===")
#     print(results.to_string(index=False))
#     print(f"\nMean AUC across test years: {results['auc'].mean():.3f}")
#     print("(AUC 0.5 = coin flip, 1.0 = perfect. Above ~0.55-0.60 is meaningful for this kind of noisy data.)")

#     print("\n=== Feature importance (from final model) ===")
#     importance = pd.Series(final_model.feature_importances_, index=FEATURE_COLS).sort_values(ascending=False)
#     print(importance.to_string())

#     model_path = MODEL_DIR / f"model_{HORIZON}d.pkl"
#     joblib.dump(final_model, model_path)
#     print(f"\nSaved final model to {model_path}")


# if __name__ == "__main__":
#     main()



from pathlib import Path
import pandas as pd
import numpy as np
import lightgbm as lgb
from sklearn.metrics import roc_auc_score, precision_score, recall_score, accuracy_score
import joblib
import gc
import os

ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT / "output" / "ml_dataset.parquet"
MODEL_DIR = ROOT / "output" / "models"
MODEL_DIR.mkdir(exist_ok=True)

HORIZON = 20
LABEL_COL = f"Label_up_{HORIZON}d"
RETURN_LABEL_COL = f"Label_return_{HORIZON}d"

YEAR_MIN = 2018          # covers COVID crash + recovery, keeps row count manageable
ROLLING_TRAIN_YEARS = 3  # each fold trains on the 4 years before the test year, not "all history"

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
    needed_cols = FEATURE_COLS + [LABEL_COL, RETURN_LABEL_COL, "Date"]
    df = pd.read_parquet(DATASET_PATH, columns=needed_cols)

    df["Date"] = pd.to_datetime(df["Date"])
    df["Year"] = df["Date"].dt.year
    df = df[df["Year"] >= YEAR_MIN]  # <-- the main memory fix
    df = df.dropna(subset=FEATURE_COLS + [LABEL_COL, RETURN_LABEL_COL])

    float_cols = df.select_dtypes(include="float64").columns
    df[float_cols] = df[float_cols].astype("float32")

    return df


def walk_forward_eval(df):
    years = sorted(df["Year"].unique())
    results = []
    final_model = None

    min_folds_needed = 3
    for i in range(min_folds_needed, len(years)):
        test_year = years[i]

        # Rolling window: only the last ROLLING_TRAIN_YEARS before test_year
        train_years = [y for y in years[:i] if y > test_year - ROLLING_TRAIN_YEARS - 1]
        if not train_years:
            continue

        train = df[df["Year"].isin(train_years)]
        test = df[df["Year"] == test_year]

        if len(test) < 1000:
            continue

        X_train, y_train = train[FEATURE_COLS], train[LABEL_COL]
        X_test, y_test = test[FEATURE_COLS], test[LABEL_COL]

        model = lgb.LGBMClassifier(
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
        model.fit(X_train, y_train)

        pred_proba = model.predict_proba(X_test)[:, 1]
        pred_label = (pred_proba >= 0.5).astype(int)

        auc = roc_auc_score(y_test, pred_proba)
        acc = accuracy_score(y_test, pred_label)
        prec = precision_score(y_test, pred_label, zero_division=0)
        rec = recall_score(y_test, pred_label, zero_division=0)
        baseline_rate = y_test.mean()

        results.append({
            "test_year": test_year, "train_years": f"{train_years[0]}-{train_years[-1]}",
            "n_train": len(train), "n_test": len(test),
            "auc": round(auc, 3), "accuracy": round(acc, 3),
            "precision": round(prec, 3), "recall": round(rec, 3),
            "positive_rate": round(baseline_rate, 3),
        })

        print(f"Test {test_year} (trained on {train_years[0]}-{train_years[-1]}): "
              f"AUC={auc:.3f} | Precision={prec:.3f} | Recall={rec:.3f} | "
              f"Base rate={baseline_rate:.3f}")

        del X_train, X_test, y_train, y_test, train, test
        if i < len(years) - 1:
            del model
        else:
            final_model = model
        gc.collect()

    return pd.DataFrame(results), final_model


def main():
    print(f"Loading dataset for {HORIZON}-day horizon (from {YEAR_MIN} onward)...")
    df = load_data()
    print(f"Rows after filtering: {len(df):,}")
    print(f"Years available: {sorted(df['Year'].unique())}\n")

    results, final_model = walk_forward_eval(df)

    print("\n=== Walk-forward summary ===")
    print(results.to_string(index=False))
    print(f"\nMean AUC across test years: {results['auc'].mean():.3f}")
    print("(AUC 0.5 = coin flip, 1.0 = perfect. Above ~0.55-0.60 is meaningful for this kind of noisy data.)")

    print("\n=== Feature importance (from final model) ===")
    importance = pd.Series(final_model.feature_importances_, index=FEATURE_COLS).sort_values(ascending=False)
    print(importance.to_string())

    model_path = MODEL_DIR / f"model_{HORIZON}d.pkl"
    joblib.dump(final_model, model_path)
    print(f"\nSaved final model to {model_path}")


if __name__ == "__main__":
    main()