# """
# Fast screening engine using DuckDB directly on the parquet files.
# No Python-side looping over 11k tickers — DuckDB scans the hive-partitioned
# parquet folder in one SQL query, using all CPU cores natively.

# Folder layout expected:
#   parquet/STOCK/*.parquet
#   parquet/ETF/*.parquet
# each file has columns: Date, Open, High, Low, Close, Volume, EMA50, EMA200,
# RSI14, MACD, MACD_SIGNAL, MACD_HIST  (added by build_indicators.py)
# """

# from pathlib import Path
# import duckdb
# import pandas as pd

# ROOT = Path(__file__).resolve().parent
# PARQUET_DIR = ROOT / "parquet"


# def run_screen(
#     start_date,
#     end_date,
#     security="ALL",          # "ALL" / "STOCK" / "ETF"
#     min_price=0.0,
#     max_price=None,          # None = no limit
#     min_return=None,
#     rsi_max=None,
#     rsi_min=None,
#     above_ema50=None,        # True / False / None
#     above_ema200=None,       # True / False / None
#     macd_bullish=None,       # True / False / None
#     top_n=50,
#     sort_by="Return %",      # "Return %" or "Dollar Volume"
# ):
#     """
#     Returns (gainers_df, losers_df, show_flags) where show_flags tells the
#     caller which indicator columns were actually requested (for display).
#     """

#     con = duckdb.connect()

#     glob_path = (PARQUET_DIR / "**" / "*.parquet").as_posix()

#     # Ticker + type come from folder name via hive-style partition trick:
#     # we add a filename() based Ticker column and a Type column from parent folder.
#     base_query = f"""
#     WITH raw AS (
#         SELECT
#             *,
#             regexp_extract(filename, '([^/\\\\]+)\\.parquet$', 1) AS Ticker,
#             CASE WHEN filename ILIKE '%/ETF/%' OR filename ILIKE '%\\ETF\\%' THEN 'ETF' ELSE 'STOCK' END AS Type
#         FROM read_parquet('{glob_path}', filename=true)
#     ),
#     -- last row on/before end_date, per ticker
#     end_rows AS (
#         SELECT *,
#                ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
#         FROM raw
#         WHERE Date <= DATE '{end_date}'
#     ),
#     end_pick AS (
#         SELECT * FROM end_rows WHERE rn = 1
#     ),
#     -- first row on/after start_date, per ticker
#     start_rows AS (
#         SELECT *,
#                ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date ASC) AS rn
#         FROM raw
#         WHERE Date >= DATE '{start_date}'
#     ),
#     start_pick AS (
#         SELECT * FROM start_rows WHERE rn = 1
#     )
#     SELECT
#         s.Ticker,
#         s.Type,
#         s.Date AS "Start Date",
#         e.Date AS "End Date",
#         s.Close AS "Start",
#         e.Close AS "End",
#         ROUND(((e.Close - s.Close) / s.Close) * 100, 2) AS "Return %",
#         ROUND(e.Close * e.Volume, 0) AS "Dollar Volume",
#         e.RSI14 AS "RSI14",
#         e.EMA50 AS "EMA50",
#         e.EMA200 AS "EMA200",
#         e.MACD_HIST AS "MACD_HIST"
#     FROM start_pick s
#     JOIN end_pick e ON s.Ticker = e.Ticker
#     WHERE 1=1
#     """

#     if security != "ALL":
#         base_query += f" AND s.Type = '{security}'\n"

#     if min_price:
#         base_query += f" AND s.Close >= {min_price}\n"

#     if max_price is not None:
#         base_query += f" AND s.Close <= {max_price}\n"

#     if min_return is not None:
#         base_query += f" AND ((e.Close - s.Close) / s.Close) * 100 >= {min_return}\n"

#     if rsi_max is not None:
#         base_query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 <= {rsi_max}\n"

#     if rsi_min is not None:
#         base_query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 >= {rsi_min}\n"

#     if above_ema50 is True:
#         base_query += " AND e.EMA50 IS NOT NULL AND e.Close > e.EMA50\n"
#     elif above_ema50 is False:
#         base_query += " AND e.EMA50 IS NOT NULL AND e.Close <= e.EMA50\n"

#     if above_ema200 is True:
#         base_query += " AND e.EMA200 IS NOT NULL AND e.Close > e.EMA200\n"
#     elif above_ema200 is False:
#         base_query += " AND e.EMA200 IS NOT NULL AND e.Close <= e.EMA200\n"

#     if macd_bullish is True:
#         base_query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST > 0\n"
#     elif macd_bullish is False:
#         base_query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST <= 0\n"

#     df = con.execute(base_query).fetchdf()
#     con.close()

#     if df.empty:
#         return df, df, {}

#     show_flags = {
#         "RSI14": rsi_max is not None or rsi_min is not None,
#         "EMA50": above_ema50 is not None,
#         "EMA200": above_ema200 is not None,
#         "MACD_HIST": macd_bullish is not None,
#     }

#     keep_cols = ["Ticker", "Type", "Start Date", "End Date", "Start", "End", "Return %", "Dollar Volume"]
#     keep_cols += [c for c, show in show_flags.items() if show]

#     df = df[keep_cols]

#     gainers = df.sort_values(sort_by, ascending=False).head(top_n).reset_index(drop=True)
#     losers = df.sort_values(sort_by, ascending=True).head(top_n).reset_index(drop=True)

#     gainers.index = gainers.index + 1
#     losers.index = losers.index + 1

#     return gainers, losers, show_flags


# def run_screen_trading_days(
#     lookback_trading_days,
#     security="ALL",
#     min_price=0.0,
#     max_price=None,
#     min_return=None,
#     rsi_max=None,
#     rsi_min=None,
#     above_ema50=None,
#     above_ema200=None,
#     macd_bullish=None,
#     top_n=25,
#     sort_by="Return %",
# ):
#     """
#     Same as run_screen, but the 'start' point is exactly N trading days back
#     (the Nth-most-recent row per ticker), not a calendar-date subtraction.
#     This correctly means "N trading days ago" regardless of weekends/holidays.
#     """

#     con = duckdb.connect()

#     glob_path = (PARQUET_DIR / "**" / "*.parquet").as_posix()

#     # rn=1 is most recent row (End), rn = lookback_trading_days+1 is the Start row
#     # (so lookback_trading_days=25 means 25 trading days have passed since Start)
#     base_query = f"""
#     WITH raw AS (
#         SELECT
#             *,
#             regexp_extract(filename, '([^/\\\\]+)\\.parquet$', 1) AS Ticker,
#             CASE WHEN filename ILIKE '%/ETF/%' OR filename ILIKE '%\\ETF\\%' THEN 'ETF' ELSE 'STOCK' END AS Type
#         FROM read_parquet('{glob_path}', filename=true)
#     ),
#     ranked AS (
#         SELECT *,
#                ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
#         FROM raw
#     ),
#     end_pick AS (
#         SELECT * FROM ranked WHERE rn = 1
#     ),
#     start_pick AS (
#         SELECT * FROM ranked WHERE rn = {lookback_trading_days} + 1
#     )
#     SELECT
#         s.Ticker,
#         s.Type,
#         s.Date AS "Start Date",
#         e.Date AS "End Date",
#         s.Close AS "Start",
#         e.Close AS "End",
#         ROUND(((e.Close - s.Close) / s.Close) * 100, 2) AS "Return %",
#         ROUND(e.Close * e.Volume, 0) AS "Dollar Volume",
#         e.RSI14 AS "RSI14",
#         e.EMA50 AS "EMA50",
#         e.EMA200 AS "EMA200",
#         e.MACD_HIST AS "MACD_HIST"
#     FROM start_pick s
#     JOIN end_pick e ON s.Ticker = e.Ticker
#     WHERE 1=1
#     """

#     if security != "ALL":
#         base_query += f" AND s.Type = '{security}'\n"

#     if min_price:
#         base_query += f" AND s.Close >= {min_price}\n"

#     if max_price is not None:
#         base_query += f" AND s.Close <= {max_price}\n"

#     if min_return is not None:
#         base_query += f" AND ((e.Close - s.Close) / s.Close) * 100 >= {min_return}\n"

#     if rsi_max is not None:
#         base_query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 <= {rsi_max}\n"

#     if rsi_min is not None:
#         base_query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 >= {rsi_min}\n"

#     if above_ema50 is True:
#         base_query += " AND e.EMA50 IS NOT NULL AND e.Close > e.EMA50\n"
#     elif above_ema50 is False:
#         base_query += " AND e.EMA50 IS NOT NULL AND e.Close <= e.EMA50\n"

#     if above_ema200 is True:
#         base_query += " AND e.EMA200 IS NOT NULL AND e.Close > e.EMA200\n"
#     elif above_ema200 is False:
#         base_query += " AND e.EMA200 IS NOT NULL AND e.Close <= e.EMA200\n"

#     if macd_bullish is True:
#         base_query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST > 0\n"
#     elif macd_bullish is False:
#         base_query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST <= 0\n"

#     df = con.execute(base_query).fetchdf()
#     con.close()

#     if df.empty:
#         return df, df, {}

#     show_flags = {
#         "RSI14": rsi_max is not None or rsi_min is not None,
#         "EMA50": above_ema50 is not None,
#         "EMA200": above_ema200 is not None,
#         "MACD_HIST": macd_bullish is not None,
#     }

#     keep_cols = ["Ticker", "Type", "Start Date", "End Date", "Start", "End", "Return %", "Dollar Volume"]
#     keep_cols += [c for c, show in show_flags.items() if show]

#     df = df[keep_cols]

#     gainers = df.sort_values(sort_by, ascending=False).head(top_n).reset_index(drop=True)
#     losers = df.sort_values(sort_by, ascending=True).head(top_n).reset_index(drop=True)

#     gainers.index = gainers.index + 1
#     losers.index = losers.index + 1

#     return gainers, losers, show_flags


from pathlib import Path
import duckdb
import pandas as pd
import streamlit as st
import joblib

ROOT = Path(__file__).resolve().parent
PARQUET_DIR = ROOT / "parquet"
MODEL_DIR = ROOT / "output" / "models"
LIVE_FEATURES_PATH = ROOT / "output" / "live_features.parquet"


@st.cache_resource
def get_connection():
    con = duckdb.connect()
    glob_path = (PARQUET_DIR / "**" / "*.parquet").as_posix()

    con.execute(f"""
        CREATE VIEW all_data AS
        SELECT
            *,
            regexp_extract(filename, '([^/\\\\]+)\\.parquet$', 1) AS Ticker,
            CASE WHEN filename ILIKE '%/ETF/%' OR filename ILIKE '%\\ETF\\%' THEN 'ETF' ELSE 'STOCK' END AS Type
        FROM read_parquet('{glob_path}', filename=true)
    """)
    return con

SECTOR_ETFS = {
    "SPY": "S&P 500", "QQQ": "Nasdaq-100", "DIA": "Dow Jones", "IWM": "Russell 2000", "MDY": "Mid Cap 400",
    "XLK": "Technology", "SMH": "Semiconductors", "SOXX": "Semiconductors", "IGV": "Software",
    "XLF": "Financials", "KBE": "Banks", "KRE": "Regional Banks",
    "XLV": "Healthcare", "IBB": "Biotechnology", "XBI": "Small-cap Biotech",
    "XLE": "Energy", "OIH": "Oil Services", "XOP": "Oil & Gas Exploration",
    "XLI": "Industrials", "ITA": "Aerospace & Defense", "PAVE": "Infrastructure",
    "XLY": "Consumer Discretionary", "XLP": "Consumer Staples",
    "XLC": "Communication Services",
    "XLRE": "Real Estate",
    "XLU": "Utilities",
    "XLB": "Materials",
    "ARKK": "Innovation/High Growth", "BOTZ": "Robotics & AI", "CIBR": "Cybersecurity",
    "HACK": "Cybersecurity", "TAN": "Solar Energy",
}

@st.cache_resource
def load_horizon_model(horizon):
    path = MODEL_DIR / f"model_{horizon}d_final.pkl"
    if not path.exists():
        return None
    return joblib.load(path)


def run_stock_predictions(horizon=20, top_n=30, min_dollar_volume=10_000_000,
                            breakout_only=True, min_conviction=0.0):
    """
    horizon: 5 (short), 20 (medium), or 60 (long)
    breakout_only: if True, only considers stocks near a fresh N-day high
                   with above-average volume — i.e. actually breaking out,
                   not just "highest ranked among everything."
    min_conviction: filter out picks below this classifier probability (0-1)
    """
    bundle = load_horizon_model(horizon)
    if bundle is None or not LIVE_FEATURES_PATH.exists():
        return pd.DataFrame()

    regressor = bundle["regressor"]
    classifier = bundle["classifier"]
    feature_cols = bundle["feature_cols"]

    df = pd.read_parquet(LIVE_FEATURES_PATH)
    df = df.dropna(subset=feature_cols)
    df = df[df["Dollar_Volume"] >= min_dollar_volume]
    if df.empty:
        return df

    df["Predicted_Return"] = regressor.predict(df[feature_cols])
    df["Conviction"] = classifier.predict_proba(df[feature_cols])[:, 1]  # probability of beating threshold
    df["Risk_Adj_Score"] = df["Predicted_Return"] / (df["Volatility_20d"] + 1.0)

    # Breakout gate: near/at a fresh 20-day high (within 1%) + volume confirming interest
    is_breakout = (df["Dist_to_resistance_20d"] <= 1.0) & (df["Volume_vs_avg"] >= 1.2)
    if breakout_only:
        df = df[is_breakout]
    else:
        df["Is_Breakout"] = is_breakout  # keep visible even when not enforced

    df = df[df["Conviction"] >= min_conviction]
    if df.empty:
        return df

    # Final ranking: risk-adjusted return weighted by how confident the model is
    df["Combined_Score"] = df["Risk_Adj_Score"] * df["Conviction"]

    df = attach_sector_info(df)
    df["Conviction"] = (df["Conviction"] * 100).round(1)
    df["Predicted_Return"] = df["Predicted_Return"].round(2)

    keep_cols = ["Ticker", "Type", "Sector", "Close", "Predicted_Return", "Conviction",
                 "RSI14", "Volatility_20d", "Dollar_Volume"]
    keep_cols = [c for c in keep_cols if c in df.columns]

    top = df.sort_values("Combined_Score", ascending=False).head(top_n)[keep_cols].reset_index(drop=True)
    top.index = top.index + 1
    return top

@st.cache_data
def load_market_caps():
    path = ROOT / "output" / "market_caps.parquet"
    if not path.exists():
        return pd.DataFrame(columns=["Ticker", "Company", "MarketCap", "Sector", "Industry"])
    return pd.read_parquet(path)


def attach_sector_info(df):
    if df.empty or "Ticker" not in df.columns:
        return df
    caps = load_market_caps()
    if caps.empty:
        return df
    sector_map = caps.set_index("Ticker")[["Sector", "Industry"]]
    return df.join(sector_map, on="Ticker")

def run_sector_breadth(lookback_trading_days=1, top_n_pool=200, min_price=5.0):
    """
    Real breadth-based sector rotation: takes the top N gainers by return
    over the lookback window, then counts how many belong to each Sector.
    Shows which sectors institutions are rotating into, based on how many
    of their stocks are moving, not just one ETF's price.
    """
    gainers, losers, _ = run_screen_trading_days(
        lookback_trading_days, min_price=min_price, top_n=top_n_pool, sort_by="Return %"
    )

    if gainers.empty:
        return pd.DataFrame()

    gainers = gainers[gainers["Sector"].notna()]

    breadth = gainers.groupby("Sector").agg(
        Stocks_In_Top_Gainers=("Ticker", "count"),
        Avg_Return_Pct=("Return %", "mean"),
    ).reset_index()

    breadth = breadth.sort_values("Stocks_In_Top_Gainers", ascending=False).reset_index(drop=True)
    breadth["Avg_Return_Pct"] = breadth["Avg_Return_Pct"].round(2)
    breadth.index = breadth.index + 1

    breadth = breadth.rename(columns={
        "Stocks_In_Top_Gainers": "Stocks in Top Gainers",
        "Avg_Return_Pct": "Avg % Gain",
    })

    return breadth

def _finalize(df, top_n, sort_by, show_flags):
    if df.empty:
        return df, df, {}

    df = attach_sector_info(df)

    keep_cols = ["Ticker", "Type", "Sector", "Industry", "Start Date", "End Date", "Start", "End", "Return %", "Dollar Volume"]
    keep_cols = [c for c in keep_cols if c in df.columns]
    keep_cols += [c for c, show in show_flags.items() if show]
    df = df[keep_cols]

    gainers = df.sort_values(sort_by, ascending=False).head(top_n).reset_index(drop=True)
    losers = df.sort_values(sort_by, ascending=True).head(top_n).reset_index(drop=True)

    gainers.index = gainers.index + 1
    losers.index = losers.index + 1

    return gainers, losers, show_flags


def _apply_filters(query, security, min_price, max_price, min_return,
                    rsi_max, rsi_min, above_ema50, above_ema200, macd_bullish, tickers):

    if tickers:
        ticker_list = ",".join(f"'{t.upper()}'" for t in tickers)
        query += f" AND s.Ticker IN ({ticker_list})\n"

    if security != "ALL":
        query += f" AND s.Type = '{security}'\n"
    if min_price:
        query += f" AND s.Close >= {min_price}\n"
    if max_price is not None:
        query += f" AND s.Close <= {max_price}\n"
    if min_return is not None:
        query += f" AND ((e.Close - s.Close) / s.Close) * 100 >= {min_return}\n"
    if rsi_max is not None:
        query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 <= {rsi_max}\n"
    if rsi_min is not None:
        query += f" AND e.RSI14 IS NOT NULL AND e.RSI14 >= {rsi_min}\n"
    if above_ema50 is True:
        query += " AND e.EMA50 IS NOT NULL AND e.Close > e.EMA50\n"
    elif above_ema50 is False:
        query += " AND e.EMA50 IS NOT NULL AND e.Close <= e.EMA50\n"
    if above_ema200 is True:
        query += " AND e.EMA200 IS NOT NULL AND e.Close > e.EMA200\n"
    elif above_ema200 is False:
        query += " AND e.EMA200 IS NOT NULL AND e.Close <= e.EMA200\n"
    if macd_bullish is True:
        query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST > 0\n"
    elif macd_bullish is False:
        query += " AND e.MACD_HIST IS NOT NULL AND e.MACD_HIST <= 0\n"

    return query


def run_screen(start_date, end_date, security="ALL", min_price=0.0, max_price=None,
               min_return=None, rsi_max=None, rsi_min=None, above_ema50=None,
               above_ema200=None, macd_bullish=None, top_n=50, sort_by="Return %", tickers=None):

    con = get_connection()

    query = f"""
    WITH end_rows AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
        FROM all_data WHERE Date <= DATE '{end_date}'
    ),
    end_pick AS (SELECT * FROM end_rows WHERE rn = 1),
    start_rows AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date ASC) AS rn
        FROM all_data WHERE Date >= DATE '{start_date}'
    ),
    start_pick AS (SELECT * FROM start_rows WHERE rn = 1)
    SELECT
        s.Ticker, s.Type,
        s.Date AS "Start Date", e.Date AS "End Date",
        s.Close AS "Start", e.Close AS "End",
        ROUND(((e.Close - s.Close) / s.Close) * 100, 2) AS "Return %",
        ROUND(e.Close * e.Volume, 0) AS "Dollar Volume",
        e.RSI14 AS "RSI14", e.EMA50 AS "EMA50", e.EMA200 AS "EMA200", e.MACD_HIST AS "MACD_HIST"
    FROM start_pick s
    JOIN end_pick e ON s.Ticker = e.Ticker
    WHERE 1=1
    """

    query = _apply_filters(query, security, min_price, max_price, min_return,
                            rsi_max, rsi_min, above_ema50, above_ema200, macd_bullish, tickers)

    df = con.execute(query).fetchdf()

    show_flags = {
        "RSI14": rsi_max is not None or rsi_min is not None,
        "EMA50": above_ema50 is not None,
        "EMA200": above_ema200 is not None,
        "MACD_HIST": macd_bullish is not None,
    }

    return _finalize(df, top_n, sort_by, show_flags)

def run_screen_trading_days(lookback_trading_days, security="ALL", min_price=0.0, max_price=None,
                             min_return=None, rsi_max=None, rsi_min=None, above_ema50=None,
                             above_ema200=None, macd_bullish=None, top_n=25, sort_by="Return %", tickers=None):

    con = get_connection()

    query = f"""
    WITH ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
        FROM all_data
    ),
    end_pick AS (SELECT * FROM ranked WHERE rn = 1),
    start_pick AS (SELECT * FROM ranked WHERE rn = {lookback_trading_days} + 1)
    SELECT
        s.Ticker, s.Type,
        s.Date AS "Start Date", e.Date AS "End Date",
        s.Close AS "Start", e.Close AS "End",
        ROUND(((e.Close - s.Close) / s.Close) * 100, 2) AS "Return %",
        ROUND(e.Close * e.Volume, 0) AS "Dollar Volume",
        e.RSI14 AS "RSI14", e.EMA50 AS "EMA50", e.EMA200 AS "EMA200", e.MACD_HIST AS "MACD_HIST"
    FROM start_pick s
    JOIN end_pick e ON s.Ticker = e.Ticker
    WHERE 1=1
    """

    query = _apply_filters(query, security, min_price, max_price, min_return,
                            rsi_max, rsi_min, above_ema50, above_ema200, macd_bullish, tickers)

    df = con.execute(query).fetchdf()

    show_flags = {
        "RSI14": rsi_max is not None or rsi_min is not None,
        "EMA50": above_ema50 is not None,
        "EMA200": above_ema200 is not None,
        "MACD_HIST": macd_bullish is not None,
    }

    return _finalize(df, top_n, sort_by, show_flags)


def run_top_by_size(top_n=100, security="ALL", min_price=0.0, tickers=None):
    con = get_connection()

    query = """
    WITH ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
        FROM all_data
    ),
    latest AS (SELECT * FROM ranked WHERE rn = 1)
    SELECT
        Ticker, Type, Date AS "Date", Close AS "Close", Volume AS "Volume",
        ROUND(Close * Volume, 0) AS "Dollar Volume",
        RSI14, EMA50, EMA200, MACD_HIST
    FROM latest
    WHERE 1=1
    """

    if tickers:
        ticker_list = ",".join(f"'{t.upper()}'" for t in tickers)
        query += f" AND Ticker IN ({ticker_list})\n"
    if security != "ALL":
        query += f" AND Type = '{security}'\n"
    if min_price:
        query += f" AND Close >= {min_price}\n"

    df = con.execute(query).fetchdf()

    if df.empty:
        return df

    top = df.sort_values("Dollar Volume", ascending=False).head(top_n).reset_index(drop=True)
    top = attach_sector_info(top)
    top.index = top.index + 1
    return top

def run_technical_strength(top_n=50, security="ALL", min_price=5.0, tickers=None):
    """
    Rule-based Technical Strength Score (0-100) — NOT a prediction, just a
    weighted snapshot of current indicator alignment:
      +25 if Close > EMA50
      +25 if Close > EMA200
      +25 if MACD_HIST > 0
      +25 scaled, peaking when RSI14 is 50-60, tapering toward 0 at extremes
    """
    con = get_connection()

    query = """
    WITH ranked AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY Ticker ORDER BY Date DESC) AS rn
        FROM all_data
    ),
    latest AS (SELECT * FROM ranked WHERE rn = 1),
    scored AS (
        SELECT
            Ticker, Type, Date, Close, Volume,
            RSI14, EMA50, EMA200, MACD_HIST,
            (CASE WHEN EMA50  IS NOT NULL AND Close > EMA50  THEN 25 ELSE 0 END) +
            (CASE WHEN EMA200 IS NOT NULL AND Close > EMA200 THEN 25 ELSE 0 END) +
            (CASE WHEN MACD_HIST IS NOT NULL AND MACD_HIST > 0 THEN 25 ELSE 0 END) +
            (CASE WHEN RSI14 IS NOT NULL
                  THEN GREATEST(0, 25 * (1 - ABS(RSI14 - 55) / 45.0))
                  ELSE 0 END) AS "Strength Score"
        FROM latest
        WHERE 1=1
    """

    if tickers:
        ticker_list = ",".join(f"'{t.upper()}'" for t in tickers)
        query += f" AND Ticker IN ({ticker_list})\n"
    if security != "ALL":
        query += f" AND Type = '{security}'\n"
    if min_price:
        query += f" AND Close >= {min_price}\n"

    query += """
    )
    SELECT * FROM scored
    """

    df = con.execute(query).fetchdf()
    if df.empty:
        return df

    df["Strength Score"] = df["Strength Score"].round(1)
    df = attach_sector_info(df)

    top = df.sort_values("Strength Score", ascending=False).head(top_n).reset_index(drop=True)
    top.index = top.index + 1
    return top

def run_top_by_market_cap(top_n=100, security="ALL"):
    path = ROOT / "output" / "all_market_caps.parquet"
    if not path.exists():
        return pd.DataFrame()

    df = pd.read_parquet(path)

    if security != "ALL":
        df = df[df["Type"] == security]

    df = df.sort_values("MarketCap", ascending=False, na_position="last").reset_index(drop=True)
    df.index = df.index + 1

    return df.head(top_n)

def run_sector_scan(lookback_trading_days):
    """
    Gainers/losers restricted to the predefined sector ETF list, ranked by return.
    Adds a Sector name column next to each ticker.
    """
    tickers = list(SECTOR_ETFS.keys())
    gainers, losers, _ = run_screen_trading_days(
        lookback_trading_days, security="ALL", min_price=0.0, top_n=len(tickers), tickers=tickers
    )

    for df in (gainers, losers):
        if not df.empty:
                df["Sector"] = df["Ticker"].map(SECTOR_ETFS)

    return gainers, losers


def get_ticker_data(ticker):
    con = get_connection()
    query = f"""
    SELECT Ticker, Type, Date, Open, High, Low, Close, Volume, RSI14, EMA50, EMA200, MACD_HIST
    FROM all_data
    WHERE Ticker = '{ticker.upper()}'
    ORDER BY Date ASC
    """
    return con.execute(query).fetchdf()

