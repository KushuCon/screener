from pathlib import Path
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import os

ROOT = Path(__file__).resolve().parent.parent

universe = pd.read_parquet(ROOT / "output" / "universe.parquet")

workers = min(32, (os.cpu_count() or 4) * 2)

# ===========================
# USER INPUT
# ===========================

START_DATE = input("Start Date (YYYY-MM-DD): ").strip()
END_DATE = input("End Date   (YYYY-MM-DD): ").strip()

SECURITY = input("STOCK / ETF / ALL : ").strip().upper()

MIN_PRICE = float(input("Minimum Start Price: ") or 0)
MAX_PRICE = float(input("Maximum Start Price (0 = no limit): ") or 0)
if MAX_PRICE == 0:
    MAX_PRICE = float("inf")

MIN_RETURN = input("Minimum Return % (blank = no filter): ").strip()
MIN_RETURN = float(MIN_RETURN) if MIN_RETURN else None

RSI_MAX = input("RSI14 below (e.g. 30, blank = skip): ").strip()
RSI_MAX = float(RSI_MAX) if RSI_MAX else None

RSI_MIN = input("RSI14 above (e.g. 70, blank = skip): ").strip()
RSI_MIN = float(RSI_MIN) if RSI_MIN else None

ABOVE_EMA50 = input("Price above EMA50? (y/n/skip): ").strip().lower()
ABOVE_EMA200 = input("Price above EMA200? (y/n/skip): ").strip().lower()
MACD_BULLISH = input("MACD_HIST > 0 (bullish)? (y/n/skip): ").strip().lower()

TOP = int(input("Top N Results: ") or 50)

# ===========================


def passes(flag_val, condition_true):
    if flag_val == "y":
        return bool(condition_true)
    if flag_val == "n":
        return not bool(condition_true)
    return True


def process(row):

    if SECURITY != "ALL" and row.Type != SECURITY:
        return None

    try:
        df = pd.read_parquet(row.Path)

        start_rows = df[df["Date"] >= START_DATE]
        if start_rows.empty:
            return None

        end_rows = df[df["Date"] <= END_DATE]
        if end_rows.empty:
            return None

        start = start_rows.iloc[0]
        end = end_rows.iloc[-1]

        start_price = start["Close"]
        end_price = end["Close"]

        if start_price < MIN_PRICE or start_price > MAX_PRICE:
            return None

        ret = ((end_price - start_price) / start_price) * 100

        if MIN_RETURN is not None and ret < MIN_RETURN:
            return None

        # indicator values as of END date row
        rsi = end.get("RSI14")
        ema50 = end.get("EMA50")
        ema200 = end.get("EMA200")
        macd_hist = end.get("MACD_HIST")

        if RSI_MAX is not None and (pd.isna(rsi) or rsi > RSI_MAX):
            return None

        if RSI_MIN is not None and (pd.isna(rsi) or rsi < RSI_MIN):
            return None

        if not passes(ABOVE_EMA50, pd.notna(ema50) and end_price > ema50):
            return None

        if not passes(ABOVE_EMA200, pd.notna(ema200) and end_price > ema200):
            return None

        if not passes(MACD_BULLISH, pd.notna(macd_hist) and macd_hist > 0):
            return None

        return {
            "Ticker": row.Ticker,
            "Type": row.Type,
            "Start Date": start["Date"],
            "End Date": end["Date"],
            "Start": round(float(start_price), 4),
            "End": round(float(end_price), 4),
            "Return %": round(float(ret), 2),
            "RSI14": round(float(rsi), 2) if pd.notna(rsi) else None,
            "EMA50": round(float(ema50), 4) if pd.notna(ema50) else None,
            "EMA200": round(float(ema200), 4) if pd.notna(ema200) else None,
            "MACD_HIST": round(float(macd_hist), 4) if pd.notna(macd_hist) else None,
        }

    except Exception:
        return None


results = []

with ThreadPoolExecutor(max_workers=workers) as executor:

    futures = [executor.submit(process, row) for row in universe.itertuples(index=False)]

    for future in tqdm(as_completed(futures), total=len(futures), desc="Scanning"):
        result = future.result()
        if result:
            results.append(result)

results = pd.DataFrame(results)

if results.empty:
    print("\nNo matches. Loosen your filters or check indicators were built.")
else:
    gainers = results.sort_values("Return %", ascending=False)
    losers = results.sort_values("Return %", ascending=True)

    print("\nTOP GAINERS\n")
    print(gainers.head(TOP))

    print("\nTOP LOSERS\n")
    print(losers.head(TOP))

    output_excel = ROOT / "output" / "Screen_Result.xlsx"

    with pd.ExcelWriter(output_excel, engine="openpyxl") as writer:
        gainers.to_excel(writer, sheet_name="Top Gainers", index=False)
        losers.to_excel(writer, sheet_name="Top Losers", index=False)

    print("\nSaved:", output_excel)