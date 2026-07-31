from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent

PARQUET_DIR = ROOT / "parquet"
DB_DIR = ROOT / "database"

DB_DIR.mkdir(exist_ok=True)

db = duckdb.connect(DB_DIR / "market.duckdb")

# Delete old table if it exists
db.execute("DROP TABLE IF EXISTS market")

# Delete old view if it exists
db.execute("DROP VIEW IF EXISTS market")

db.execute("""
INSTALL parquet;
""")

db.execute("""
LOAD parquet;
""")

db.execute(f"""
CREATE VIEW market AS

SELECT *

FROM read_parquet(
    '{PARQUET_DIR.as_posix()}/**/*.parquet',
    hive_partitioning=true
)
""")

print("\nRows:")
print(db.execute("SELECT COUNT(*) FROM market").fetchone()[0])

print("\nColumns:")
print(db.execute("DESCRIBE market").fetchdf())

db.close()

print("\nDone.")