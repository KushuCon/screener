# # # # import streamlit as st
# # # # import pandas as pd
# # # # from pathlib import Path
# # # # from concurrent.futures import ThreadPoolExecutor, as_completed
# # # # import os

# # # # ROOT = Path(__file__).resolve().parent

# # # # st.set_page_config(page_title="Stock Screener", layout="wide")

# # # # st.title("Stock / ETF Screener")

# # # # # ===========================
# # # # # Load universe (cached so it's fast on reruns)
# # # # # ===========================

# # # # @st.cache_data
# # # # def load_universe():
# # # #     return pd.read_parquet(ROOT / "output" / "universe.parquet")

# # # # universe = load_universe()

# # # # st.caption(f"Universe loaded: {len(universe):,} tickers")

# # # # # ===========================
# # # # # Sidebar inputs
# # # # # ===========================

# # # # st.sidebar.header("Filters")

# # # # col1, col2 = st.sidebar.columns(2)
# # # # start_date = col1.date_input("Start Date", value=pd.to_datetime("2024-01-01"))
# # # # end_date = col2.date_input("End Date", value=pd.to_datetime("today"))

# # # # security = st.sidebar.selectbox("Security Type", ["ALL", "STOCK", "ETF"])

# # # # min_price = st.sidebar.number_input("Minimum Start Price", value=0.0, step=1.0)
# # # # max_price = st.sidebar.number_input("Maximum Start Price (0 = no limit)", value=0.0, step=1.0)
# # # # if max_price == 0:
# # # #     max_price = float("inf")

# # # # min_return = st.sidebar.text_input("Minimum Return % (blank = no filter)", value="")
# # # # min_return = float(min_return) if min_return.strip() else None

# # # # st.sidebar.markdown("---")
# # # # st.sidebar.subheader("Indicators")

# # # # rsi_max = st.sidebar.text_input("RSI14 below (e.g. 30 = oversold)", value="")
# # # # rsi_max = float(rsi_max) if rsi_max.strip() else None

# # # # rsi_min = st.sidebar.text_input("RSI14 above (e.g. 70 = overbought)", value="")
# # # # rsi_min = float(rsi_min) if rsi_min.strip() else None

# # # # above_ema50 = st.sidebar.selectbox("Price above EMA50?", ["Any", "Yes", "No"])
# # # # above_ema200 = st.sidebar.selectbox("Price above EMA200?", ["Any", "Yes", "No"])
# # # # macd_bullish = st.sidebar.selectbox("MACD_HIST > 0 (bullish)?", ["Any", "Yes", "No"])

# # # # top_n = st.sidebar.number_input("Top N Results", value=50, step=10, min_value=1)

# # # # run_button = st.sidebar.button("Run Screen", type="primary")

# # # # # ===========================
# # # # # Screening logic
# # # # # ===========================

# # # # def passes(flag_val, condition_true):
# # # #     if flag_val == "Yes":
# # # #         return bool(condition_true)
# # # #     if flag_val == "No":
# # # #         return not bool(condition_true)
# # # #     return True


# # # # def process(row, start_date, end_date):

# # # #     if security != "ALL" and row.Type != security:
# # # #         return None

# # # #     try:
# # # #         df = pd.read_parquet(row.Path)

# # # #         start_rows = df[df["Date"] >= pd.Timestamp(start_date)]
# # # #         if start_rows.empty:
# # # #             return None

# # # #         end_rows = df[df["Date"] <= pd.Timestamp(end_date)]
# # # #         if end_rows.empty:
# # # #             return None

# # # #         start = start_rows.iloc[0]
# # # #         end = end_rows.iloc[-1]

# # # #         start_price = start["Close"]
# # # #         end_price = end["Close"]

# # # #         if start_price < min_price or start_price > max_price:
# # # #             return None

# # # #         ret = ((end_price - start_price) / start_price) * 100

# # # #         if min_return is not None and ret < min_return:
# # # #             return None

# # # #         rsi = end.get("RSI14")
# # # #         ema50 = end.get("EMA50")
# # # #         ema200 = end.get("EMA200")
# # # #         macd_hist = end.get("MACD_HIST")

# # # #         if rsi_max is not None and (pd.isna(rsi) or rsi > rsi_max):
# # # #             return None

# # # #         if rsi_min is not None and (pd.isna(rsi) or rsi < rsi_min):
# # # #             return None

# # # #         if not passes(above_ema50, pd.notna(ema50) and end_price > ema50):
# # # #             return None

# # # #         if not passes(above_ema200, pd.notna(ema200) and end_price > ema200):
# # # #             return None

# # # #         if not passes(macd_bullish, pd.notna(macd_hist) and macd_hist > 0):
# # # #             return None

# # # #         return {
# # # #             "Ticker": row.Ticker,
# # # #             "Type": row.Type,
# # # #             "Start Date": start["Date"].date(),
# # # #             "End Date": end["Date"].date(),
# # # #             "Start": round(float(start_price), 4),
# # # #             "End": round(float(end_price), 4),
# # # #             "Return %": round(float(ret), 2),
# # # #             "RSI14": round(float(rsi), 2) if pd.notna(rsi) else None,
# # # #             "EMA50": round(float(ema50), 4) if pd.notna(ema50) else None,
# # # #             "EMA200": round(float(ema200), 4) if pd.notna(ema200) else None,
# # # #             "MACD_HIST": round(float(macd_hist), 4) if pd.notna(macd_hist) else None,
# # # #         }

# # # #     except Exception:
# # # #         return None


# # # # if run_button:

# # # #     workers = min(32, (os.cpu_count() or 4) * 2)
# # # #     results = []

# # # #     progress = st.progress(0, text="Scanning...")
# # # #     total = len(universe)
# # # #     done = 0

# # # #     with ThreadPoolExecutor(max_workers=workers) as executor:

# # # #         futures = [
# # # #             executor.submit(process, row, start_date, end_date)
# # # #             for row in universe.itertuples(index=False)
# # # #         ]

# # # #         for future in as_completed(futures):
# # # #             done += 1
# # # #             if done % 200 == 0 or done == total:
# # # #                 progress.progress(done / total, text=f"Scanning... {done}/{total}")

# # # #             result = future.result()
# # # #             if result:
# # # #                 results.append(result)

# # # #     progress.empty()

# # # #     results_df = pd.DataFrame(results)

# # # #     if results_df.empty:
# # # #         st.warning("No matches. Try loosening your filters, or check indicators were built (run build_indicators.py).")
# # # #     else:
# # # #         gainers = results_df.sort_values("Return %", ascending=False).reset_index(drop=True)
# # # #         losers = results_df.sort_values("Return %", ascending=True).reset_index(drop=True)

# # # #         st.success(f"Found {len(results_df)} matches")

# # # #         tab1, tab2 = st.tabs(["Top Gainers", "Top Losers"])

# # # #         with tab1:
# # # #             st.dataframe(gainers.head(top_n), use_container_width=True)

# # # #         with tab2:
# # # #             st.dataframe(losers.head(top_n), use_container_width=True)

# # # #         # Download buttons
# # # #         col_a, col_b = st.columns(2)
# # # #         col_a.download_button(
# # # #             "Download Gainers CSV",
# # # #             gainers.to_csv(index=False).encode("utf-8"),
# # # #             "top_gainers.csv",
# # # #             "text/csv",
# # # #         )
# # # #         col_b.download_button(
# # # #             "Download Losers CSV",
# # # #             losers.to_csv(index=False).encode("utf-8"),
# # # #             "top_losers.csv",
# # # #             "text/csv",
# # # #         )
# # # # else:
# # # #     st.info("Set your filters in the sidebar and click **Run Screen**.")

# # # import streamlit as st
# # # import pandas as pd
# # # from pathlib import Path
# # # from concurrent.futures import ThreadPoolExecutor, as_completed
# # # import os
# # # from fpdf import FPDF

# # # ROOT = Path(__file__).resolve().parent

# # # st.set_page_config(page_title="Stock Screener", layout="wide")

# # # st.title("Stock / ETF Screener")

# # # # ===========================
# # # # Load universe (cached so it's fast on reruns)
# # # # ===========================

# # # @st.cache_data
# # # def load_universe():
# # #     return pd.read_parquet(ROOT / "output" / "universe.parquet")

# # # universe = load_universe()

# # # st.caption(f"Universe loaded: {len(universe):,} tickers")

# # # # ===========================
# # # # Sidebar inputs
# # # # ===========================

# # # st.sidebar.header("Filters")

# # # col1, col2 = st.sidebar.columns(2)
# # # start_date = col1.date_input("Start Date", value=pd.to_datetime("2024-01-01"))
# # # end_date = col2.date_input("End Date", value=pd.to_datetime("today"))

# # # security = st.sidebar.selectbox("Security Type", ["ALL", "STOCK", "ETF"])

# # # min_price = st.sidebar.number_input("Minimum Start Price", value=0.0, step=1.0)
# # # max_price = st.sidebar.number_input("Maximum Start Price (0 = no limit)", value=0.0, step=1.0)
# # # if max_price == 0:
# # #     max_price = float("inf")

# # # min_return = st.sidebar.text_input("Minimum Return % (blank = no filter)", value="")
# # # min_return = float(min_return) if min_return.strip() else None

# # # st.sidebar.markdown("---")
# # # st.sidebar.subheader("Indicators (optional)")

# # # rsi_max = st.sidebar.text_input("RSI14 below (e.g. 30 = oversold)", value="")
# # # rsi_max = float(rsi_max) if rsi_max.strip() else None

# # # rsi_min = st.sidebar.text_input("RSI14 above (e.g. 70 = overbought)", value="")
# # # rsi_min = float(rsi_min) if rsi_min.strip() else None

# # # above_ema50 = st.sidebar.selectbox("Price above EMA50?", ["Any", "Yes", "No"])
# # # above_ema200 = st.sidebar.selectbox("Price above EMA200?", ["Any", "Yes", "No"])
# # # macd_bullish = st.sidebar.selectbox("MACD_HIST > 0 (bullish)?", ["Any", "Yes", "No"])

# # # top_n = st.sidebar.number_input("Top N Results", value=50, step=10, min_value=1)

# # # run_button = st.sidebar.button("Run Screen", type="primary")

# # # # Which indicator columns the user actually asked to filter on -> only these get shown
# # # show_rsi = rsi_max is not None or rsi_min is not None
# # # show_ema50 = above_ema50 != "Any"
# # # show_ema200 = above_ema200 != "Any"
# # # show_macd = macd_bullish != "Any"

# # # # ===========================
# # # # Screening logic
# # # # ===========================

# # # def passes(flag_val, condition_true):
# # #     if flag_val == "Yes":
# # #         return bool(condition_true)
# # #     if flag_val == "No":
# # #         return not bool(condition_true)
# # #     return True


# # # def process(row, start_date, end_date):

# # #     if security != "ALL" and row.Type != security:
# # #         return None

# # #     try:
# # #         df = pd.read_parquet(row.Path)

# # #         start_rows = df[df["Date"] >= pd.Timestamp(start_date)]
# # #         if start_rows.empty:
# # #             return None

# # #         end_rows = df[df["Date"] <= pd.Timestamp(end_date)]
# # #         if end_rows.empty:
# # #             return None

# # #         start = start_rows.iloc[0]
# # #         end = end_rows.iloc[-1]

# # #         start_price = start["Close"]
# # #         end_price = end["Close"]

# # #         if start_price < min_price or start_price > max_price:
# # #             return None

# # #         ret = ((end_price - start_price) / start_price) * 100

# # #         if min_return is not None and ret < min_return:
# # #             return None

# # #         rsi = end.get("RSI14")
# # #         ema50 = end.get("EMA50")
# # #         ema200 = end.get("EMA200")
# # #         macd_hist = end.get("MACD_HIST")

# # #         if rsi_max is not None and (pd.isna(rsi) or rsi > rsi_max):
# # #             return None

# # #         if rsi_min is not None and (pd.isna(rsi) or rsi < rsi_min):
# # #             return None

# # #         if not passes(above_ema50, pd.notna(ema50) and end_price > ema50):
# # #             return None

# # #         if not passes(above_ema200, pd.notna(ema200) and end_price > ema200):
# # #             return None

# # #         if not passes(macd_bullish, pd.notna(macd_hist) and macd_hist > 0):
# # #             return None

# # #         result = {
# # #             "Ticker": row.Ticker,
# # #             "Type": row.Type,
# # #             "Start Date": start["Date"].date(),
# # #             "End Date": end["Date"].date(),
# # #             "Start": round(float(start_price), 4),
# # #             "End": round(float(end_price), 4),
# # #             "Return %": round(float(ret), 2),
# # #         }

# # #         # Only include indicator columns the user actually filtered on
# # #         if show_rsi:
# # #             result["RSI14"] = round(float(rsi), 2) if pd.notna(rsi) else None
# # #         if show_ema50:
# # #             result["EMA50"] = round(float(ema50), 4) if pd.notna(ema50) else None
# # #         if show_ema200:
# # #             result["EMA200"] = round(float(ema200), 4) if pd.notna(ema200) else None
# # #         if show_macd:
# # #             result["MACD_HIST"] = round(float(macd_hist), 4) if pd.notna(macd_hist) else None

# # #         return result

# # #     except Exception:
# # #         return None


# # # def make_pdf(df, title):
# # #     """Build a simple landscape PDF table from a dataframe."""
# # #     pdf = FPDF(orientation="L", unit="mm", format="A4")
# # #     pdf.add_page()
# # #     pdf.set_font("Helvetica", "B", 14)
# # #     pdf.cell(0, 10, title, ln=True)
# # #     pdf.set_font("Helvetica", "", 8)

# # #     cols = list(df.columns)
# # #     page_width = pdf.w - 20
# # #     col_width = page_width / len(cols)
# # #     row_height = 6

# # #     # Header
# # #     pdf.set_font("Helvetica", "B", 8)
# # #     for col in cols:
# # #         pdf.cell(col_width, row_height, str(col), border=1)
# # #     pdf.ln(row_height)

# # #     # Rows
# # #     pdf.set_font("Helvetica", "", 8)
# # #     for _, row in df.iterrows():
# # #         for col in cols:
# # #             val = row[col]
# # #             text = "" if pd.isna(val) else str(val)
# # #             pdf.cell(col_width, row_height, text, border=1)
# # #         pdf.ln(row_height)

# # #     return bytes(pdf.output(dest="S"))


# # # if run_button:

# # #     workers = min(32, (os.cpu_count() or 4) * 2)
# # #     results = []

# # #     progress = st.progress(0, text="Scanning...")
# # #     total = len(universe)
# # #     done = 0

# # #     with ThreadPoolExecutor(max_workers=workers) as executor:

# # #         futures = [
# # #             executor.submit(process, row, start_date, end_date)
# # #             for row in universe.itertuples(index=False)
# # #         ]

# # #         for future in as_completed(futures):
# # #             done += 1
# # #             if done % 200 == 0 or done == total:
# # #                 progress.progress(done / total, text=f"Scanning... {done}/{total}")

# # #             result = future.result()
# # #             if result:
# # #                 results.append(result)

# # #     progress.empty()

# # #     results_df = pd.DataFrame(results)

# # #     if results_df.empty:
# # #         st.warning("No matches. Try loosening your filters, or check indicators were built (run build_indicators.py).")
# # #     else:
# # #         gainers = results_df.sort_values("Return %", ascending=False).reset_index(drop=True)
# # #         losers = results_df.sort_values("Return %", ascending=True).reset_index(drop=True)

# # #         gainers.index = gainers.index + 1
# # #         losers.index = losers.index + 1

# # #         st.success(f"Found {len(results_df)} matches")

# # #         tab1, tab2 = st.tabs(["Top Gainers", "Top Losers"])

# # #         gainers_top = gainers.head(top_n)
# # #         losers_top = losers.head(top_n)

# # #         # height is generous so the page scrolls instead of an inner table scrollbar
# # #         table_height = min(35 + 35 * len(gainers_top), 3000)

# # #         with tab1:
# # #             st.dataframe(gainers_top, width="stretch", height=table_height)

# # #         table_height_l = min(35 + 35 * len(losers_top), 3000)

# # #         with tab2:
# # #             st.dataframe(losers_top, width="stretch", height=table_height_l)

# # #         # Download buttons
# # #         col_a, col_b, col_c, col_d = st.columns(4)

# # #         col_a.download_button(
# # #             "Download Gainers CSV",
# # #             gainers.to_csv(index=False).encode("utf-8"),
# # #             "top_gainers.csv",
# # #             "text/csv",
# # #         )
# # #         col_b.download_button(
# # #             "Download Losers CSV",
# # #             losers.to_csv(index=False).encode("utf-8"),
# # #             "top_losers.csv",
# # #             "text/csv",
# # #         )
# # #         col_c.download_button(
# # #             "Download Gainers PDF",
# # #             make_pdf(gainers_top, "Top Gainers"),
# # #             "top_gainers.pdf",
# # #             "application/pdf",
# # #         )
# # #         col_d.download_button(
# # #             "Download Losers PDF",
# # #             make_pdf(losers_top, "Top Losers"),
# # #             "top_losers.pdf",
# # #             "application/pdf",
# # #         )
# # # else:
# # #     st.info("Set your filters in the sidebar and click **Run Screen**.")

# # import streamlit as st
# # import pandas as pd
# # import time
# # from datetime import date, timedelta
# # from fpdf import FPDF

# # from screen_engine import run_screen, run_screen_trading_days

# # st.set_page_config(page_title="Stock Screener", layout="wide")

# # st.title("Stock / ETF Screener")

# # # ===========================
# # # Quick presets
# # # ===========================

# # st.subheader("Quick Scan")

# # preset_cols = st.columns(2)

# # preset_clicked = None

# # if preset_cols[0].button("Top 25 Gainers/Losers — Last 25 Days", width="stretch"):
# #     preset_clicked = "25d"

# # if preset_cols[1].button("Top 25 Gainers/Losers — Last 50 Days", width="stretch"):
# #     preset_clicked = "50d"

# # st.markdown("---")

# # # ===========================
# # # Sidebar inputs (manual mode)
# # # ===========================

# # st.sidebar.header("Custom Filters")

# # col1, col2 = st.sidebar.columns(2)
# # start_date = col1.date_input("Start Date", value=pd.to_datetime("2024-01-01"))
# # end_date = col2.date_input("End Date", value=pd.to_datetime("today"))

# # security = st.sidebar.selectbox("Security Type", ["ALL", "STOCK", "ETF"])

# # min_price = st.sidebar.number_input("Minimum Start Price", value=0.0, step=1.0)
# # max_price_input = st.sidebar.number_input("Maximum Start Price (0 = no limit)", value=0.0, step=1.0)
# # max_price = None if max_price_input == 0 else max_price_input

# # min_return = st.sidebar.text_input("Minimum Return % (blank = no filter)", value="")
# # min_return = float(min_return) if min_return.strip() else None

# # st.sidebar.markdown("---")
# # st.sidebar.subheader("Indicators (optional)")

# # rsi_max = st.sidebar.text_input("RSI14 below (e.g. 30 = oversold)", value="")
# # rsi_max = float(rsi_max) if rsi_max.strip() else None

# # rsi_min = st.sidebar.text_input("RSI14 above (e.g. 70 = overbought)", value="")
# # rsi_min = float(rsi_min) if rsi_min.strip() else None

# # above_ema50_sel = st.sidebar.selectbox("Price above EMA50?", ["Any", "Yes", "No"])
# # above_ema200_sel = st.sidebar.selectbox("Price above EMA200?", ["Any", "Yes", "No"])
# # macd_bullish_sel = st.sidebar.selectbox("MACD_HIST > 0 (bullish)?", ["Any", "Yes", "No"])

# # top_n = st.sidebar.number_input("Top N Results", value=50, step=10, min_value=1)

# # sort_by = st.sidebar.selectbox("Sort By", ["Return %", "Dollar Volume"])

# # manual_run = st.sidebar.button("Run Custom Screen", type="primary")


# # def sel_to_bool(sel):
# #     if sel == "Yes":
# #         return True
# #     if sel == "No":
# #         return False
# #     return None


# # def format_dollar_volume(val):
# #     if pd.isna(val):
# #         return ""
# #     val = float(val)
# #     if val >= 1_000_000_000_000:
# #         return f"${val/1_000_000_000_000:.2f}T"
# #     elif val >= 1_000_000_000:
# #         return f"${val/1_000_000_000:.2f}B"
# #     elif val >= 1_000_000:
# #         return f"${val/1_000_000:.2f}M"
# #     else:
# #         return f"${val:,.0f}"


# # def make_pdf(df, title):
# #     pdf = FPDF(orientation="L", unit="mm", format="A4")
# #     pdf.add_page()
# #     pdf.set_font("Helvetica", "B", 14)
# #     pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")

# #     cols = list(df.columns)
# #     page_width = pdf.w - 20
# #     col_width = page_width / len(cols)
# #     row_height = 6

# #     pdf.set_font("Helvetica", "B", 8)
# #     for col in cols:
# #         pdf.cell(col_width, row_height, str(col), border=1)
# #     pdf.ln(row_height)

# #     pdf.set_font("Helvetica", "", 8)
# #     for _, row in df.iterrows():
# #         for col in cols:
# #             val = row[col]
# #             text = "" if pd.isna(val) else str(val)
# #             pdf.cell(col_width, row_height, text, border=1)
# #         pdf.ln(row_height)

# #     return bytes(pdf.output())


# # def display_results(gainers, losers, elapsed, show_gainers=True, show_losers=True):

# #     if gainers.empty and losers.empty:
# #         st.warning("No matches. Try loosening filters, or confirm build_indicators.py has been run.")
# #         return

# #     st.caption(f"Fetched results in {elapsed:.2f} seconds")

# #     tabs_labels = []
# #     if show_gainers:
# #         tabs_labels.append("Top Gainers")
# #     if show_losers:
# #         tabs_labels.append("Top Losers")

# #     tabs = st.tabs(tabs_labels)
# #     idx = 0

# #     if show_gainers:
# #         with tabs[idx]:
# #             gainers_display = gainers.copy()
# #             if "Dollar Volume" in gainers_display.columns:
# #                 gainers_display["Dollar Volume"] = gainers_display["Dollar Volume"].apply(format_dollar_volume)
# #             height = min(35 + 35 * len(gainers_display), 3000)
# #             st.dataframe(gainers_display, width="stretch", height=height)
# #             st.download_button(
# #                 "Download Gainers CSV",
# #                 gainers.to_csv(index=False).encode("utf-8"),
# #                 "top_gainers.csv", "text/csv", key="csv_g"
# #             )
# #             st.download_button(
# #                 "Download Gainers PDF",
# #                 make_pdf(gainers, "Top Gainers"),
# #                 "top_gainers.pdf", "application/pdf", key="pdf_g"
# #             )
# #         idx += 1

# #     if show_losers:
# #         with tabs[idx]:
# #             losers_display = losers.copy()
# #             if "Dollar Volume" in losers_display.columns:
# #                 losers_display["Dollar Volume"] = losers_display["Dollar Volume"].apply(format_dollar_volume)
# #             height = min(35 + 35 * len(losers_display), 3000)
# #             st.dataframe(losers_display, width="stretch", height=height)
# #             st.download_button(
# #                 "Download Losers CSV",
# #                 losers.to_csv(index=False).encode("utf-8"),
# #                 "top_losers.csv", "text/csv", key="csv_l"
# #             )
# #             st.download_button(
# #                 "Download Losers PDF",
# #                 make_pdf(losers, "Top Losers"),
# #                 "top_losers.pdf", "application/pdf", key="pdf_l"
# #             )


# # # ===========================
# # # Handle preset buttons
# # # ===========================

# # if preset_clicked:

# #     if preset_clicked == "25d":
# #         t0 = time.time()
# #         with st.spinner("Scanning last 25 trading days..."):
# #             gainers, losers, _ = run_screen_trading_days(25, min_price=15.0, top_n=25)
# #         elapsed = time.time() - t0
# #         st.subheader("Top 25 Gainers & Losers — Last 25 Trading Days (min price $15)")
# #         display_results(gainers, losers, elapsed)

# #     elif preset_clicked == "50d":
# #         t0 = time.time()
# #         with st.spinner("Scanning last 50 trading days..."):
# #             gainers, losers, _ = run_screen_trading_days(50, min_price=15.0, top_n=25)
# #         elapsed = time.time() - t0
# #         st.subheader("Top 25 Gainers & Losers — Last 50 Trading Days (min price $15)")
# #         display_results(gainers, losers, elapsed)

# # elif manual_run:

# #     t0 = time.time()
# #     with st.spinner("Running custom screen..."):
# #         gainers, losers, _ = run_screen(
# #             start_date=start_date,
# #             end_date=end_date,
# #             security=security,
# #             min_price=min_price,
# #             max_price=max_price,
# #             min_return=min_return,
# #             rsi_max=rsi_max,
# #             rsi_min=rsi_min,
# #             above_ema50=sel_to_bool(above_ema50_sel),
# #             above_ema200=sel_to_bool(above_ema200_sel),
# #             macd_bullish=sel_to_bool(macd_bullish_sel),
# #             top_n=top_n,
# #             sort_by=sort_by,
# #         )
# #     elapsed = time.time() - t0

# #     st.subheader("Custom Screen Results")
# #     display_results(gainers, losers, elapsed)

# # else:
# #     st.info("Click a Quick Scan button above, or set custom filters in the sidebar and click **Run Custom Screen**.")


# import streamlit as st
# import pandas as pd
# import time
# from fpdf import FPDF

# from screen_engine import run_screen, run_screen_trading_days, run_top_by_size

# st.set_page_config(page_title="Stock Screener", layout="wide")

# st.title("Stock / ETF Screener")

# # ===========================
# # Quick presets
# # ===========================

# st.subheader("Quick Scan")

# preset_cols = st.columns(3)

# preset_clicked = None

# if preset_cols[0].button("Top 25 Gainers/Losers — Last 25 Days", width="stretch"):
#     preset_clicked = "25d"

# if preset_cols[1].button("Top 25 Gainers/Losers — Last 50 Days", width="stretch"):
#     preset_clicked = "50d"

# if preset_cols[2].button("Top 100 by Dollar Volume (Most Traded)", width="stretch"):
#     preset_clicked = "top100"

# st.markdown("---")

# # ===========================
# # Sidebar inputs (manual mode)
# # ===========================

# st.sidebar.header("Custom Filters")

# col1, col2 = st.sidebar.columns(2)
# start_date = col1.date_input("Start Date", value=pd.to_datetime("2024-01-01"))
# end_date = col2.date_input("End Date", value=pd.to_datetime("today"))

# security = st.sidebar.selectbox("Security Type", ["ALL", "STOCK", "ETF"])

# min_price = st.sidebar.number_input("Minimum Start Price", value=0.0, step=1.0)
# max_price_input = st.sidebar.number_input("Maximum Start Price (0 = no limit)", value=0.0, step=1.0)
# max_price = None if max_price_input == 0 else max_price_input

# min_return = st.sidebar.text_input("Minimum Return % (blank = no filter)", value="")
# min_return = float(min_return) if min_return.strip() else None

# st.sidebar.markdown("---")
# st.sidebar.subheader("Indicators (optional)")

# rsi_max = st.sidebar.text_input("RSI14 below (e.g. 30 = oversold)", value="")
# rsi_max = float(rsi_max) if rsi_max.strip() else None

# rsi_min = st.sidebar.text_input("RSI14 above (e.g. 70 = overbought)", value="")
# rsi_min = float(rsi_min) if rsi_min.strip() else None

# above_ema50_sel = st.sidebar.selectbox("Price above EMA50?", ["Any", "Yes", "No"])
# above_ema200_sel = st.sidebar.selectbox("Price above EMA200?", ["Any", "Yes", "No"])
# macd_bullish_sel = st.sidebar.selectbox("MACD_HIST > 0 (bullish)?", ["Any", "Yes", "No"])

# top_n = st.sidebar.number_input("Top N Results", value=50, step=10, min_value=1)

# sort_by = st.sidebar.selectbox("Sort By", ["Return %", "Dollar Volume"])

# manual_run = st.sidebar.button("Run Custom Screen", type="primary")


# def sel_to_bool(sel):
#     if sel == "Yes":
#         return True
#     if sel == "No":
#         return False
#     return None


# def format_dollar_volume(val):
#     if pd.isna(val):
#         return ""
#     val = float(val)
#     if val >= 1_000_000_000_000:
#         return f"${val/1_000_000_000_000:.2f}T"
#     elif val >= 1_000_000_000:
#         return f"${val/1_000_000_000:.2f}B"
#     elif val >= 1_000_000:
#         return f"${val/1_000_000:.2f}M"
#     else:
#         return f"${val:,.0f}"


# def make_pdf(df, title):
#     pdf = FPDF(orientation="L", unit="mm", format="A4")
#     pdf.add_page()
#     pdf.set_font("Helvetica", "B", 14)
#     pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")

#     cols = list(df.columns)
#     page_width = pdf.w - 20
#     col_width = page_width / len(cols)
#     row_height = 6

#     pdf.set_font("Helvetica", "B", 8)
#     for col in cols:
#         pdf.cell(col_width, row_height, str(col), border=1)
#     pdf.ln(row_height)

#     pdf.set_font("Helvetica", "", 8)
#     for _, row in df.iterrows():
#         for col in cols:
#             val = row[col]
#             text = "" if pd.isna(val) else str(val)
#             pdf.cell(col_width, row_height, text, border=1)
#         pdf.ln(row_height)

#     return bytes(pdf.output())


# def display_results(gainers, losers, elapsed, show_gainers=True, show_losers=True):

#     if gainers.empty and losers.empty:
#         st.warning("No matches. Try loosening filters, or confirm build_indicators.py has been run.")
#         return

#     st.caption(f"Fetched results in {elapsed:.2f} seconds")

#     tabs_labels = []
#     if show_gainers:
#         tabs_labels.append("Top Gainers")
#     if show_losers:
#         tabs_labels.append("Top Losers")

#     tabs = st.tabs(tabs_labels)
#     idx = 0

#     if show_gainers:
#         with tabs[idx]:
#             g = gainers.copy()
#             if "Dollar Volume" in g.columns:
#                 g["Dollar Volume"] = g["Dollar Volume"].apply(format_dollar_volume)
#             height = min(35 + 35 * len(g), 3000)
#             st.dataframe(g, width="stretch", height=height)
#             st.download_button(
#                 "Download Gainers CSV",
#                 gainers.to_csv(index=False).encode("utf-8"),
#                 "top_gainers.csv", "text/csv", key="csv_g"
#             )
#             st.download_button(
#                 "Download Gainers PDF",
#                 make_pdf(gainers, "Top Gainers"),
#                 "top_gainers.pdf", "application/pdf", key="pdf_g"
#             )
#         idx += 1

#     if show_losers:
#         with tabs[idx]:
#             l = losers.copy()
#             if "Dollar Volume" in l.columns:
#                 l["Dollar Volume"] = l["Dollar Volume"].apply(format_dollar_volume)
#             height = min(35 + 35 * len(l), 3000)
#             st.dataframe(l, width="stretch", height=height)
#             st.download_button(
#                 "Download Losers CSV",
#                 losers.to_csv(index=False).encode("utf-8"),
#                 "top_losers.csv", "text/csv", key="csv_l"
#             )
#             st.download_button(
#                 "Download Losers PDF",
#                 make_pdf(losers, "Top Losers"),
#                 "top_losers.pdf", "application/pdf", key="pdf_l"
#             )


# # ===========================
# # Handle preset buttons
# # ===========================

# if preset_clicked == "25d":
#     t0 = time.time()
#     with st.spinner("Scanning last 25 trading days..."):
#         gainers, losers, _ = run_screen_trading_days(25, min_price=15.0, top_n=25)
#     elapsed = time.time() - t0
#     st.subheader("Top 25 Gainers & Losers — Last 25 Trading Days (min price $15)")
#     display_results(gainers, losers, elapsed)

# elif preset_clicked == "50d":
#     t0 = time.time()
#     with st.spinner("Scanning last 50 trading days..."):
#         gainers, losers, _ = run_screen_trading_days(50, min_price=15.0, top_n=25)
#     elapsed = time.time() - t0
#     st.subheader("Top 25 Gainers & Losers — Last 50 Trading Days (min price $15)")
#     display_results(gainers, losers, elapsed)

# elif preset_clicked == "top100":
#     t0 = time.time()
#     with st.spinner("Ranking by dollar volume..."):
#         top = run_top_by_size(top_n=100, min_price=15.0)
#     elapsed = time.time() - t0

#     st.subheader("Top 100 by Dollar Volume — Most Traded (min price $15)")
#     st.caption(f"Fetched results in {elapsed:.2f} seconds")
#     st.caption("Note: Dollar Volume = Close price x shares traded that day. This is a liquidity/activity measure, not true market cap (real market cap needs shares outstanding, which isn't in this data).")

#     if top.empty:
#         st.warning("No matches. Try lowering the minimum price filter.")
#     else:
#         top_display = top.copy()
#         if "Dollar Volume" in top_display.columns:
#             top_display["Dollar Volume"] = top_display["Dollar Volume"].apply(format_dollar_volume)

#         height = min(35 + 35 * len(top_display), 3000)
#         st.dataframe(top_display, width="stretch", height=height)

#         st.download_button(
#             "Download CSV",
#             top.to_csv(index=False).encode("utf-8"),
#             "top_100_by_dollar_volume.csv", "text/csv", key="csv_top100"
#         )
#         st.download_button(
#             "Download PDF",
#             make_pdf(top, "Top 100 by Dollar Volume"),
#             "top_100_by_dollar_volume.pdf", "application/pdf", key="pdf_top100"
#         )

# elif manual_run:
#     t0 = time.time()
#     with st.spinner("Running custom screen..."):
#         gainers, losers, _ = run_screen(
#             start_date=start_date,
#             end_date=end_date,
#             security=security,
#             min_price=min_price,
#             max_price=max_price,
#             min_return=min_return,
#             rsi_max=rsi_max,
#             rsi_min=rsi_min,
#             above_ema50=sel_to_bool(above_ema50_sel),
#             above_ema200=sel_to_bool(above_ema200_sel),
#             macd_bullish=sel_to_bool(macd_bullish_sel),
#             top_n=top_n,
#             sort_by=sort_by,
#         )
#     elapsed = time.time() - t0

#     st.subheader("Custom Screen Results")
#     display_results(gainers, losers, elapsed)

# else:
#     st.info("Click a Quick Scan button above, or set custom filters in the sidebar and click **Run Custom Screen**.")


import streamlit as st
import pandas as pd
import time
from fpdf import FPDF
import plotly.graph_objects as go

from screen_engine import (
    run_screen, run_screen_trading_days, run_top_by_size,
    run_sector_scan, run_top_by_market_cap, run_sector_breadth, run_technical_strength,
    run_stock_predictions, SECTOR_ETFS, get_ticker_data
)


st.set_page_config(page_title="Stock Screener", layout="wide")
st.title("Stock / ETF Screener")

st.subheader("Quick Scan")

row1 = st.columns(3)
row2 = st.columns(2)
row3 = st.columns(1)
row4 = st.columns(1)
row5 = st.columns(1)
row6 = st.columns(1)

if "preset_clicked" not in st.session_state:
    st.session_state.preset_clicked = None

clicked_this_run = None
if row1[0].button("Top 25 Gainers/Losers — Last 25 Days", width="stretch"):
    clicked_this_run = "25d"
if row1[1].button("Top 25 Gainers/Losers — Last 50 Days", width="stretch"):
    clicked_this_run = "50d"
if row1[2].button("Top 100 by Dollar Volume (Most Traded)", width="stretch"):
    clicked_this_run = "top100"
if row2[0].button("Sector Gainers/Losers — Last Week", width="stretch"):
    clicked_this_run = "sector_week"
if row2[1].button("Sector Gainers/Losers — Last Month", width="stretch"):
    clicked_this_run = "sector_month"
if row3[0].button("Top 100 by Real Market Cap", width="stretch"):
    clicked_this_run = "top100_marketcap"
if row4[0].button("Sector Breadth — Today's Top 200 Gainers by Sector", width="stretch"):
    clicked_this_run = "sector_breadth"
if row5[0].button("Top 50 by Technical Strength Score", width="stretch"):
    clicked_this_run = "strength"
if row6[0].button("Top Picks — Prediction Model (Short/Medium/Long)", width="stretch"):
    clicked_this_run = "momentum_shortlist"

# Only overwrite the active view if a button was actually clicked THIS run.
# Otherwise keep whatever was active — this is what stops the table from
# vanishing when you touch the selectbox/checkbox/slider inside a view.
if clicked_this_run is not None:
    st.session_state.preset_clicked = clicked_this_run

preset_clicked = st.session_state.preset_clicked

st.markdown("---")

st.sidebar.header("Custom Filters")

custom_tickers_input = st.sidebar.text_input(
    "Custom Tickers (comma separated, blank = all)",
    value="",
    placeholder="e.g. NVDA, AMD, BE"
)
custom_tickers = [t.strip() for t in custom_tickers_input.split(",") if t.strip()] or None

col1, col2 = st.sidebar.columns(2)
start_date = col1.date_input("Start Date", value=pd.to_datetime("2024-01-01"))
end_date = col2.date_input("End Date", value=pd.to_datetime("today"))

security = st.sidebar.selectbox("Security Type", ["ALL", "STOCK", "ETF"])

min_price = st.sidebar.number_input("Minimum Start Price", value=0.0, step=1.0)
max_price_input = st.sidebar.number_input("Maximum Start Price (0 = no limit)", value=0.0, step=1.0)
max_price = None if max_price_input == 0 else max_price_input

min_return = st.sidebar.text_input("Minimum Return % (blank = no filter)", value="")
min_return = float(min_return) if min_return.strip() else None

st.sidebar.markdown("---")
st.sidebar.subheader("Indicators (optional)")

rsi_max = st.sidebar.text_input("RSI14 below (e.g. 30 = oversold)", value="")
rsi_max = float(rsi_max) if rsi_max.strip() else None

rsi_min = st.sidebar.text_input("RSI14 above (e.g. 70 = overbought)", value="")
rsi_min = float(rsi_min) if rsi_min.strip() else None

above_ema50_sel = st.sidebar.selectbox("Price above EMA50?", ["Any", "Yes", "No"])
above_ema200_sel = st.sidebar.selectbox("Price above EMA200?", ["Any", "Yes", "No"])
macd_bullish_sel = st.sidebar.selectbox("MACD_HIST > 0 (bullish)?", ["Any", "Yes", "No"])

top_n = st.sidebar.number_input("Top N Results", value=50, step=10, min_value=1)
sort_by = st.sidebar.selectbox("Sort By", ["Return %", "Dollar Volume"])

manual_run = st.sidebar.button("Run Custom Screen", type="primary")



def sel_to_bool(sel):
    if sel == "Yes":
        return True
    if sel == "No":
        return False
    return None


def format_dollar_volume(val):
    if pd.isna(val):
        return ""
    val = float(val)
    if val >= 1_000_000_000_000:
        return f"${val/1_000_000_000_000:.2f}T"
    elif val >= 1_000_000_000:
        return f"${val/1_000_000_000:.2f}B"
    elif val >= 1_000_000:
        return f"${val/1_000_000:.2f}M"
    else:
        return f"${val:,.0f}"


def make_pdf(df, title):
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")

    cols = list(df.columns)
    page_width = pdf.w - 20
    col_width = page_width / len(cols)
    row_height = 6

    pdf.set_font("Helvetica", "B", 8)
    for col in cols:
        pdf.cell(col_width, row_height, str(col), border=1)
    pdf.ln(row_height)

    pdf.set_font("Helvetica", "", 8)
    for _, row in df.iterrows():
        for col in cols:
            val = row[col]
            text = "" if pd.isna(val) else str(val)
            pdf.cell(col_width, row_height, text, border=1)
        pdf.ln(row_height)

    return bytes(pdf.output())


def display_results(gainers, losers, elapsed, show_gainers=True, show_losers=True):

    if gainers.empty and losers.empty:
        st.warning("No matches. Try loosening filters, or confirm build_indicators.py has been run.")
        return

    st.caption(f"Fetched results in {elapsed:.2f} seconds")

    labels = []
    if show_gainers:
        labels.append("Top Gainers")
    if show_losers:
        labels.append("Top Losers")

    tabs = st.tabs(labels)
    idx = 0

    if show_gainers:
        with tabs[idx]:
            g = gainers.copy()
            if "Dollar Volume" in g.columns:
                g["Dollar Volume"] = g["Dollar Volume"].apply(format_dollar_volume)
            height = min(35 + 35 * len(g), 3000)
            st.dataframe(g, width="stretch", height=height)
            st.download_button("Download Gainers CSV", gainers.to_csv(index=False).encode("utf-8"),
                                "top_gainers.csv", "text/csv", key="csv_g")
            st.download_button("Download Gainers PDF", make_pdf(gainers, "Top Gainers"),
                                "top_gainers.pdf", "application/pdf", key="pdf_g")
        idx += 1

    if show_losers:
        with tabs[idx]:
            l = losers.copy()
            if "Dollar Volume" in l.columns:
                l["Dollar Volume"] = l["Dollar Volume"].apply(format_dollar_volume)
            height = min(35 + 35 * len(l), 3000)
            st.dataframe(l, width="stretch", height=height)
            st.download_button("Download Losers CSV", losers.to_csv(index=False).encode("utf-8"),
                                "top_losers.csv", "text/csv", key="csv_l")
            st.download_button("Download Losers PDF", make_pdf(losers, "Top Losers"),
                                "top_losers.pdf", "application/pdf", key="pdf_l")


if preset_clicked == "25d":
    t0 = time.time()
    with st.spinner("Scanning last 25 trading days..."):
        gainers, losers, _ = run_screen_trading_days(25, min_price=15.0, top_n=25)
    st.subheader("Top 25 Gainers & Losers — Last 25 Trading Days (min price $15)")
    display_results(gainers, losers, time.time() - t0)

elif preset_clicked == "50d":
    t0 = time.time()
    with st.spinner("Scanning last 50 trading days..."):
        gainers, losers, _ = run_screen_trading_days(50, min_price=15.0, top_n=25)
    st.subheader("Top 25 Gainers & Losers — Last 50 Trading Days (min price $15)")
    display_results(gainers, losers, time.time() - t0)

elif preset_clicked == "top100":
    t0 = time.time()
    with st.spinner("Ranking by dollar volume..."):
        top = run_top_by_size(top_n=100, min_price=15.0)
    elapsed = time.time() - t0

    st.subheader("Top 100 by Dollar Volume — Most Traded (min price $15)")
    st.caption(f"Fetched results in {elapsed:.2f} seconds")
    st.caption("Dollar Volume = Close x shares traded that day. This is a liquidity measure, not market cap.")

    if top.empty:
        st.warning("No matches. Try lowering the minimum price filter.")
    else:
        top_display = top.copy()
        top_display["Dollar Volume"] = top_display["Dollar Volume"].apply(format_dollar_volume)
        height = min(35 + 35 * len(top_display), 3000)
        st.dataframe(top_display, width="stretch", height=height)
        st.download_button("Download CSV", top.to_csv(index=False).encode("utf-8"),
                            "top_100_by_dollar_volume.csv", "text/csv", key="csv_top100")
        st.download_button("Download PDF", make_pdf(top, "Top 100 by Dollar Volume"),
                            "top_100_by_dollar_volume.pdf", "application/pdf", key="pdf_top100")

elif preset_clicked == "sector_week":
    t0 = time.time()
    with st.spinner("Scanning sector ETFs — last week..."):
        gainers, losers = run_sector_scan(5)
    st.subheader("Sector Gainers & Losers — Last Week")
    display_results(gainers, losers, time.time() - t0)

elif preset_clicked == "sector_month":
    t0 = time.time()
    with st.spinner("Scanning sector ETFs — last month..."):
        gainers, losers = run_sector_scan(21)
    st.subheader("Sector Gainers & Losers — Last Month")
    display_results(gainers, losers, time.time() - t0)

elif preset_clicked == "top100_marketcap":
    t0 = time.time()
    with st.spinner("Loading market cap rankings..."):
        top = run_top_by_market_cap(top_n=100)
    elapsed = time.time() - t0

    st.subheader("Top 100 by Real Market Cap")
    st.caption(f"Fetched results in {elapsed:.2f} seconds")
    st.caption("Market cap sourced from NASDAQ screener data, static snapshot — rerun process_nasdaq_csv.py with a fresh CSV to update.")

    if top.empty:
        st.warning("No market cap data found. Run build_all_marketcaps.py first.")
    else:
        top_display = top[["Ticker", "Type", "Date", "Company", "Sector", "MarketCap", "Dollar Volume"]].copy()
        top_display["Valuation"] = top_display.apply(
            lambda r: format_dollar_volume(r["MarketCap"]) if pd.notna(r["MarketCap"])
            else format_dollar_volume(r["Dollar Volume"]) + " (vol, no cap data)",
            axis=1
        )
        top_display = top_display.drop(columns=["MarketCap", "Dollar Volume"])
        height = min(35 + 35 * len(top_display), 3000)
        st.dataframe(top_display, width="stretch", height=height)
        st.download_button("Download CSV", top_display.to_csv(index=False).encode("utf-8"),
                            "top_100_market_cap.csv", "text/csv", key="csv_mc")
        st.download_button("Download PDF", make_pdf(top_display, "Top 100 by Market Cap"),
                            "top_100_market_cap.pdf", "application/pdf", key="pdf_mc")

elif preset_clicked == "strength":
    t0 = time.time()
    with st.spinner("Scoring all tickers..."):
        top = run_technical_strength(top_n=50, min_price=5.0)
    elapsed = time.time() - t0

    st.subheader("Top 50 by Technical Strength Score")
    st.caption(f"Fetched results in {elapsed:.2f} seconds")
    st.caption(
        "This is a rule-based score of CURRENT indicator alignment "
        "(EMA50/200 position, MACD, RSI) — it is NOT a prediction of future returns."
    )

    if top.empty:
        st.warning("No matches. Confirm build_indicators.py has been run.")
    else:
        top_display = top.copy()
        top_display["Strength Score"] = top_display["Strength Score"].astype(str) + " / 100"
        height = min(35 + 35 * len(top_display), 3000)
        st.dataframe(top_display, width="stretch", height=height)
        st.download_button("Download CSV", top.to_csv(index=False).encode("utf-8"),
                            "top_50_strength.csv", "text/csv", key="csv_strength")
        st.download_button("Download PDF", make_pdf(top, "Top 50 by Technical Strength"),
                            "top_50_strength.pdf", "application/pdf", key="pdf_strength")

elif preset_clicked == "sector_breadth":
    t0 = time.time()
    with st.spinner("Computing sector breadth..."):
        breadth = run_sector_breadth(lookback_trading_days=1, top_n_pool=200, min_price=5.0)
    elapsed = time.time() - t0

    st.subheader("Sector Breadth — Today's Top 200 Gainers, Grouped by Sector")
    st.caption(f"Fetched results in {elapsed:.2f} seconds")
    st.caption("Shows which sectors have the most stocks among today's top 200 gainers.")

    if breadth.empty:
        st.warning("No data. Confirm Sector mapping is attached and indicators are built.")
    else:
        height = min(35 + 35 * len(breadth), 1500)
        st.dataframe(breadth, width="stretch", height=height)

elif preset_clicked == "momentum_shortlist":
    horizon_map = {"Short (5d)": 5, "Medium (20d)": 20, "Long (60d)": 60}
    horizon_label = st.selectbox("Horizon", list(horizon_map.keys()), key="horizon_select")
    breakout_toggle = st.checkbox("Only show breakout candidates (near fresh high + volume)", value=True)
    n_picks = st.slider("Number of picks", 10, 100, 30, step=10)

    t0 = time.time()
    with st.spinner("Scoring live tickers..."):
        top = run_stock_predictions(
            horizon=horizon_map[horizon_label], top_n=n_picks, breakout_only=breakout_toggle
        )
    elapsed = time.time() - t0

    st.subheader(f"Top Picks — {horizon_label}")
    st.caption(f"Fetched results in {elapsed:.2f} seconds")
    st.warning(
        "⚠️ Research tool, not a guarantee. Conviction % reflects the model's historical "
        "hit-rate for similar setups, not a promise of future performance."
    )

    if top.empty:
        st.warning("No matches. Try disabling the breakout filter or lowering dollar volume.")
    else:
        st.dataframe(top, width="stretch")
        st.download_button("Download CSV", top.to_csv(index=False).encode("utf-8"),
                            f"top_picks_{horizon_map[horizon_label]}d.csv", "text/csv", key="csv_predict")


elif manual_run:
    t0 = time.time()
    with st.spinner("Running custom screen..."):
        gainers, losers, _ = run_screen(
            start_date=start_date,
            end_date=end_date,
            security=security,
            min_price=min_price,
            max_price=max_price,
            min_return=min_return,
            rsi_max=rsi_max,
            rsi_min=rsi_min,
            above_ema50=sel_to_bool(above_ema50_sel),
            above_ema200=sel_to_bool(above_ema200_sel),
            macd_bullish=sel_to_bool(macd_bullish_sel),
            top_n=top_n,
            sort_by=sort_by,
            tickers=custom_tickers,
        )
    st.subheader("Custom Screen Results")
    if custom_tickers:
        st.caption(f"Filtered to: {', '.join(custom_tickers)}")
    display_results(gainers, losers, time.time() - t0)

else:
    st.info("Click a Quick Scan button above, or set custom filters in the sidebar and click **Run Custom Screen**.")

st.markdown("---")
st.subheader("Ticker History — RSI & MACD Over Time")

chart_ticker = st.text_input("Enter a ticker to chart", value="", placeholder="e.g. AAPL")

if chart_ticker:
    with st.spinner(f"Loading history for {chart_ticker.upper()}..."):
        hist = get_ticker_data(chart_ticker)

    if hist.empty:
        st.warning(f"No data found for {chart_ticker.upper()}.")
    else:
        hist = hist.sort_values("Date")

        price_fig = go.Figure()
        price_fig.add_trace(go.Scatter(x=hist["Date"], y=hist["Close"], name="Close", line=dict(color="#4da3ff")))
        price_fig.add_trace(go.Scatter(x=hist["Date"], y=hist["EMA50"], name="EMA50", line=dict(color="orange", dash="dot")))
        price_fig.add_trace(go.Scatter(x=hist["Date"], y=hist["EMA200"], name="EMA200", line=dict(color="red", dash="dot")))
        price_fig.update_layout(title=f"{chart_ticker.upper()} — Price & EMAs", height=350, margin=dict(t=40, b=20))
        st.plotly_chart(price_fig, width="stretch")

        rsi_fig = go.Figure()
        rsi_fig.add_trace(go.Scatter(x=hist["Date"], y=hist["RSI14"], name="RSI14", line=dict(color="#7fdb7f")))
        rsi_fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought (70)")
        rsi_fig.add_hline(y=30, line_dash="dash", line_color="green", annotation_text="Oversold (30)")
        rsi_fig.update_layout(title=f"{chart_ticker.upper()} — RSI14", height=250, margin=dict(t=40, b=20))
        st.plotly_chart(rsi_fig, width="stretch")

        macd_fig = go.Figure()
        macd_fig.add_trace(go.Bar(x=hist["Date"], y=hist["MACD_HIST"], name="MACD Histogram", marker_color="#888"))
        macd_fig.update_layout(title=f"{chart_ticker.upper()} — MACD Histogram", height=250, margin=dict(t=40, b=20))
        st.plotly_chart(macd_fig, width="stretch")

        latest_row = hist.iloc[-1]
        st.caption(
            f"Latest ({latest_row['Date'].date()}): "
            f"Close ${latest_row['Close']:.2f} | RSI14 {latest_row['RSI14']:.1f} | "
            f"MACD Hist {latest_row['MACD_HIST']:.3f}"
        )