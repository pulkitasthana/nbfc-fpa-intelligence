import os
import duckdb

DB_PATH = os.path.join("data", "nbfc_warehouse.duckdb")
SQL_PATH = os.path.join("sql", "build_medallion.sql")
SILVER_DIR = os.path.join("data", "silver")
GOLD_DIR = os.path.join("data", "gold")

os.makedirs(SILVER_DIR, exist_ok=True)
os.makedirs(GOLD_DIR, exist_ok=True)

SILVER_TABLES = [
    "silver_branches",
    "silver_products",
    "silver_loans",
    "silver_monthly_snapshots",
    "silver_pnl_budget",
]

GOLD_TABLES = [
    "dim_date",
    "dim_branch",
    "dim_product",
    "fact_loans",
    "fact_monthly_portfolio",
    "fact_fpa_monthly",
]


def run_pipeline():
    print("Starting NBFC Medallion ETL Pipeline (Bronze -> Silver -> Gold)...")
    con = duckdb.connect(DB_PATH)

    with open(SQL_PATH, "r", encoding="utf-8") as f:
        sql_script = f.read()

    con.execute(sql_script)
    print("  [OK] SQL transformations executed in DuckDB.")

    print("\nExporting Silver Layer (Parquet):")
    for tbl in SILVER_TABLES:
        out_path = os.path.join(SILVER_DIR, f"{tbl}.parquet").replace("\\", "/")
        con.execute(f"COPY {tbl} TO '{out_path}' (FORMAT PARQUET);")
        cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  [OK] {tbl} -> {cnt:,} rows")

    print("\nExporting Gold Layer (CSV for Power BI & Excel):")
    for tbl in GOLD_TABLES:
        out_path = os.path.join(GOLD_DIR, f"{tbl}.csv").replace("\\", "/")
        con.execute(f"COPY {tbl} TO '{out_path}' (HEADER, DELIMITER ',');")
        cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  [OK] {tbl} -> {cnt:,} rows")

    # Quick Executive KPI Sanity Check (Latest Month: Mar 2026)
    summary = con.execute("""
        SELECT
            ROUND(SUM(aum_inr) / 1e7, 2) AS aum_cr,
            ROUND(SUM(gnpa_aum_inr) * 100.0 / SUM(aum_inr), 2) AS gnpa_pct,
            ROUND(SUM(net_interest_income_inr) / 1e7, 2) AS nii_cr,
            ROUND(SUM(pbt_inr) / 1e7, 2) AS pbt_cr
        FROM fact_fpa_monthly
        WHERE month_date = (SELECT MAX(month_date) FROM fact_fpa_monthly)
    """).fetchone()

    print("\n--- Latest Month (Mar 2026) Executive Snapshot ---")
    print(f"  Closing AUM : INR {summary[0]} Cr")
    print(f"  GNPA %      : {summary[1]}%")
    print(f"  Monthly NII : INR {summary[2]} Cr")
    print(f"  Monthly PBT : INR {summary[3]} Cr")

    con.close()
    print("\nMedallion ETL Pipeline completed successfully!")


if __name__ == "__main__":
    run_pipeline()