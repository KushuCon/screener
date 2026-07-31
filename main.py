import pandas as pd


# ===========================
# Load Data
# ===========================

nasdaq = pd.read_csv("data/nasdaqlisted.txt", sep="|")
other = pd.read_csv("data/otherlisted.txt", sep="|")


# ===========================
# Remove Test Issues
# ===========================

nasdaq = nasdaq[nasdaq["Test Issue"] == "N"]
other = other[other["Test Issue"] == "N"]


# ===========================
# Standardize Columns
# ===========================

nasdaq = nasdaq.rename(columns={
    "Symbol": "Ticker"
})

other = other.rename(columns={
    "ACT Symbol": "Ticker"
})


# ===========================
# Exchange Names
# ===========================

nasdaq["Exchange"] = "NASDAQ"

exchange_map = {
    "N": "NYSE",
    "P": "NYSE ARCA",
    "A": "NYSE American",
    "Z": "CBOE",
    "V": "IEX"
}

other["Exchange"] = other["Exchange"].map(exchange_map)


# ===========================
# Keep Required Columns
# ===========================

nasdaq = nasdaq[
    ["Ticker", "Security Name", "Exchange", "ETF"]
]

other = other[
    ["Ticker", "Security Name", "Exchange", "ETF"]
]


# ===========================
# Merge
# ===========================

master = pd.concat([nasdaq, other], ignore_index=True)


# ===========================
# Classify Securities
# ===========================

def classify_security(row):

    name = row["Security Name"].lower()

    if row["ETF"] == "Y":
        return "ETF"

    if "right" in name:
        return "RIGHT"

    if "warrant" in name:
        return "WARRANT"

    if " unit" in name or "- unit" in name:
        return "UNIT"

    if "preferred" in name:
        return "PREFERRED"

    if "senior note" in name:
        return "NOTE"

    if "etn" in name:
        return "ETN"

    return "STOCK"


master["Type"] = master.apply(classify_security, axis=1)


# ===========================
# Keep Only Stocks + ETFs
# ===========================

master = master[
    master["Type"].isin([
        "STOCK",
        "ETF"
    ])
]


# ===========================
# Sort
# ===========================

master = master.sort_values("Ticker")
master = master.reset_index(drop=True)


# ===========================
# Save
# ===========================

master.to_csv(
    "output/master_clean.csv",
    index=False
)

master.to_parquet(
    "output/master_clean.parquet",
    index=False
)


# ===========================
# Summary
# ===========================

print("=" * 50)
print("US Market Database Created Successfully")
print("=" * 50)

print(f"\nTotal Securities : {len(master):,}")

print("\nBreakdown")
print(master["Type"].value_counts())

print("\nFiles Saved")

print("output/master_clean.csv")
print("output/master_clean.parquet")