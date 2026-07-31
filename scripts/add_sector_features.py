from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = ROOT / "output" / "ml_dataset.parquet"
MARKETCAP_PATH = ROOT / "output" / "market_caps.parquet"
OUTPUT_PATH = ROOT / "output" / "ml_dataset_v2.parquet"

con = duckdb.connect()

print("Joining Sector info onto the dataset...")
con.execute(f"""
    CREATE VIEW base AS
    SELECT d.*, m.Sector AS Sector
    FROM read_parquet('{DATASET_PATH.as_posix()}') d
    LEFT JOIN read_parquet('{MARKETCAP_PATH.as_posix()}') m
    ON d.Ticker = m.Ticker
""")

print("Computing per-date sector averages...")
con.execute("""
    CREATE VIEW sector_avg AS
    SELECT
        Date, Sector,
        AVG(Return_5d)  AS SectorAvg_5d,
        AVG(Return_20d) AS SectorAvg_20d,
        AVG(Return_60d) AS SectorAvg_60d
    FROM base
    WHERE Sector IS NOT NULL
    GROUP BY Date, Sector
""")

print("Computing per-date market (whole-universe) averages...")
con.execute("""
    CREATE VIEW market_avg AS
    SELECT
        Date,
        AVG(Return_5d)  AS MarketAvg_5d,
        AVG(Return_20d) AS MarketAvg_20d,
        AVG(Return_60d) AS MarketAvg_60d
    FROM base
    GROUP BY Date
""")

print("Building enriched dataset (this streams to disk, won't blow up RAM)...")
con.execute(f"""
    COPY (
        SELECT
            b.*,
            -- SectorRelStrength: is this stock beating ITS OWN sector? (stock-picking signal)
            (b.Return_5d  - s.SectorAvg_5d)  AS SectorRelStrength_5d,
            (b.Return_20d - s.SectorAvg_20d) AS SectorRelStrength_20d,
            (b.Return_60d - s.SectorAvg_60d) AS SectorRelStrength_60d,
            -- SectorMomentum: is THIS SECTOR beating the whole market? (rotation/theme signal)
            (s.SectorAvg_5d  - m.MarketAvg_5d)  AS SectorMomentum_5d,
            (s.SectorAvg_20d - m.MarketAvg_20d) AS SectorMomentum_20d,
            (s.SectorAvg_60d - m.MarketAvg_60d) AS SectorMomentum_60d
        FROM base b
        LEFT JOIN sector_avg s ON b.Date = s.Date AND b.Sector = s.Sector
        LEFT JOIN market_avg m ON b.Date = m.Date
    ) TO '{OUTPUT_PATH.as_posix()}' (FORMAT PARQUET)
""")

check = con.execute(f"""
    SELECT
        COUNT(*) AS total_rows,
        SUM(CASE WHEN Sector IS NULL THEN 1 ELSE 0 END) AS missing_sector
    FROM read_parquet('{OUTPUT_PATH.as_posix()}')
""").fetchone()

print(f"\nTotal rows: {check[0]:,}")
print(f"Rows missing Sector mapping: {check[1]:,} ({check[1]/check[0]*100:.1f}%)")
print("(Missing-sector rows get NaN sector features — LightGBM handles NaN natively, no crash, just less info for those rows)")
print(f"\nSaved to {OUTPUT_PATH}")