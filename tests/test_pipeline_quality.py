import os
import duckdb
import pytest

DB_PATH = os.path.join("data", "nbfc_warehouse.duckdb")


@pytest.fixture(scope="module")
def con():
    assert os.path.exists(DB_PATH), "DuckDB warehouse not found. Run src/run_pipeline.py first."
    connection = duckdb.connect(DB_PATH, read_only=True)
    yield connection
    connection.close()


def test_loan_deduplication(con):
    total_rows, unique_loans = con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT loan_id) FROM fact_loans"
    ).fetchone()
    assert total_rows == 18000, f"Expected 18,000 deduplicated loans, got {total_rows}"
    assert total_rows == unique_loans, "Duplicate loan_ids found in fact_loans!"


def test_channel_standardization(con):
    channels = {
        row[0]
        for row in con.execute("SELECT DISTINCT channel FROM fact_loans").fetchall()
    }
    expected = {"Branch Direct", "DSA Partner", "Digital App"}
    assert channels == expected, f"Unexpected channel values found: {channels}"


def test_referential_integrity_branches(con):
    orphans = con.execute("""
        SELECT COUNT(*)
        FROM fact_fpa_monthly f
        LEFT JOIN dim_branch b ON f.branch_id = b.branch_id
        WHERE b.branch_id IS NULL
    """).fetchone()[0]
    assert orphans == 0, f"Found {orphans} orphan branch_id records in fact_fpa_monthly"


def test_referential_integrity_products(con):
    orphans = con.execute("""
        SELECT COUNT(*)
        FROM fact_fpa_monthly f
        LEFT JOIN dim_product p ON f.product_id = p.product_id
        WHERE p.product_id IS NULL
    """).fetchone()[0]
    assert orphans == 0, f"Found {orphans} orphan product_id records in fact_fpa_monthly"


def test_aum_reconciliation(con):
    port_aum = con.execute(
        "SELECT ROUND(SUM(principal_outstanding), 2) FROM fact_monthly_portfolio"
    ).fetchone()[0]
    fpa_aum = con.execute(
        "SELECT ROUND(SUM(aum_inr), 2) FROM fact_fpa_monthly"
    ).fetchone()[0]
    assert abs(port_aum - fpa_aum) < 1.0, f"AUM mismatch: portfolio={port_aum}, fpa={fpa_aum}"


def test_gnpa_within_bounds(con):
    bad_rows = con.execute(
        "SELECT COUNT(*) FROM fact_fpa_monthly WHERE gnpa_aum_inr > aum_inr OR aum_inr < 0"
    ).fetchone()[0]
    assert bad_rows == 0, f"Found {bad_rows} rows with invalid GNPA or negative AUM"