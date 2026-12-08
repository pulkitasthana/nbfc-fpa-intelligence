import os
import numpy as np
import pandas as pd

np.random.seed(42)

BRONZE_DIR = os.path.join("data", "bronze")
os.makedirs(BRONZE_DIR, exist_ok=True)


def generate_branches() -> pd.DataFrame:
    branches = [
        ("BR001", "Mumbai - Andheri", "Maharashtra", "West", "Tier 1"),
        ("BR002", "Pune - Hinjewadi", "Maharashtra", "West", "Tier 1"),
        ("BR003", "Ahmedabad - SG Highway", "Gujarat", "West", "Tier 1"),
        ("BR004", "Surat - Ring Road", "Gujarat", "West", "Tier 2"),
        ("BR005", "Indore - Vijay Nagar", "Madhya Pradesh", "West", "Tier 2"),
        ("BR006", "Delhi - Connaught Place", "Delhi", "North", "Tier 1"),
        ("BR007", "Noida - Sector 62", "Uttar Pradesh", "North", "Tier 1"),
        ("BR008", "Lucknow - Gomti Nagar", "Uttar Pradesh", "North", "Tier 2"),
        ("BR009", "Jaipur - Malviya Nagar", "Rajasthan", "North", "Tier 2"),
        ("BR010", "Chandigarh - Sector 17", "Chandigarh", "North", "Tier 2"),
        ("BR011", "Bengaluru - Koramangala", "Karnataka", "South", "Tier 1"),
        ("BR012", "Hyderabad - Madhapur", "Telangana", "South", "Tier 1"),
        ("BR013", "Chennai - T Nagar", "Tamil Nadu", "South", "Tier 1"),
        ("BR014", "Coimbatore - RS Puram", "Tamil Nadu", "South", "Tier 2"),
        ("BR015", "Kochi - MG Road", "Kerala", "South", "Tier 2"),
        ("BR016", "Kolkata - Salt Lake", "West Bengal", "East", "Tier 1"),
        ("BR017", "Bhubaneswar - Patia", "Odisha", "East", "Tier 2"),
        ("BR018", "Patna - Boring Road", "Bihar", "East", "Tier 2"),
        ("BR019", "Guwahati - GS Road", "Assam", "East", "Tier 2"),
        ("BR020", "Ranchi - Main Road", "Jharkhand", "East", "Tier 2"),
    ]
    return pd.DataFrame(
        branches, columns=["branch_id", "branch_name", "state", "region", "city_tier"]
    )


def generate_products() -> pd.DataFrame:
    products = [
        ("PRD_PL", "Personal Loan", "Unsecured", 16.5, 9.2, 2.0, 24, 150000, 500000),
        ("PRD_BL", "Business MSME Loan", "Unsecured", 18.0, 9.5, 2.5, 36, 300000, 1500000),
        ("PRD_GL", "Gold Loan", "Secured", 12.5, 8.8, 0.5, 12, 50000, 300000),
        ("PRD_VL", "Two-Wheeler & Auto Loan", "Secured", 14.0, 9.0, 1.5, 36, 80000, 600000),
    ]
    return pd.DataFrame(
        products,
        columns=[
            "product_id",
            "product_name",
            "security_type",
            "base_yield_pct",
            "cost_of_funds_pct",
            "processing_fee_pct",
            "standard_tenure_months",
            "min_ticket_inr",
            "max_ticket_inr",
        ],
    )


def generate_loans(branches: pd.DataFrame, products: pd.DataFrame, n_loans: int = 18000) -> pd.DataFrame:
    months = pd.date_range("2024-04-01", "2026-03-01", freq="MS")
    # Seasonal weights: Q3 (Oct-Dec festive) & Q4 (Jan-Mar fiscal push) higher
    month_weights = np.array(
        [0.85, 0.88, 0.92, 0.90, 0.95, 1.00, 1.15, 1.20, 1.10, 1.05, 1.10, 1.25] * 2
    )
    month_weights = month_weights / month_weights.sum()

    orig_months = np.random.choice(months, size=n_loans, p=month_weights)
    orig_days = np.random.randint(0, 27, size=n_loans)
    origination_dates = pd.to_datetime(orig_months) + pd.to_timedelta(orig_days, unit="D")

    branch_ids = np.random.choice(branches["branch_id"], size=n_loans)
    product_probs = [0.35, 0.25, 0.22, 0.18]  # PL, BL, GL, VL
    product_ids = np.random.choice(products["product_id"], size=n_loans, p=product_probs)

    prod_map = products.set_index("product_id").to_dict("index")

    cibil_scores = np.clip(np.random.normal(735, 55, size=n_loans).astype(int), 580, 860)
    channels = np.random.choice(
        ["Branch Direct", "DSA Partner", "Digital App", "dsa partner", "DIGITAL APP"],
        size=n_loans,
        p=[0.35, 0.32, 0.25, 0.04, 0.04],  # intentional casing noise for Silver layer
    )

    principal_amounts = np.zeros(n_loans)
    interest_rates = np.zeros(n_loans)
    tenures = np.zeros(n_loans, dtype=int)
    proc_fees = np.zeros(n_loans)

    for i, pid in enumerate(product_ids):
        p = prod_map[pid]
        amt = np.random.uniform(p["min_ticket_inr"], p["max_ticket_inr"])
        principal_amounts[i] = round(amt / 5000) * 5000
        # Risk-based pricing: lower CIBIL pays higher interest
        cibil_adj = (750 - cibil_scores[i]) * 0.015
        interest_rates[i] = round(np.clip(p["base_yield_pct"] + cibil_adj, 10.5, 24.0), 2)
        tenures[i] = p["standard_tenure_months"]
        proc_fees[i] = round(principal_amounts[i] * (p["processing_fee_pct"] / 100.0), 2)

    df = pd.DataFrame(
        {
            "loan_id": [f"LN{100001 + i}" for i in range(n_loans)],
            "origination_date": origination_dates,
            "branch_id": branch_ids,
            "product_id": product_ids,
            "channel": channels,
            "cibil_score": cibil_scores,
            "principal_amount": principal_amounts,
            "interest_rate_pct": interest_rates,
            "tenure_months": tenures,
            "processing_fee_inr": proc_fees,
        }
    )

    # Inject 25 duplicate rows to test Silver layer deduplication
    dups = df.sample(25, random_state=42)
    df = pd.concat([df, dups], ignore_index=True)
    return df


def generate_monthly_snapshots(loans: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    base_loans = loans.drop_duplicates(subset=["loan_id"]).copy()
    base_loans["orig_month"] = base_loans["origination_date"].dt.to_period("M").dt.to_timestamp()
    prod_cof = products.set_index("product_id")["cost_of_funds_pct"].to_dict()

    report_months = pd.date_range("2024-04-01", "2026-03-01", freq="MS")
    snapshots = []

    prod_risk = {"PRD_PL": 0.045, "PRD_BL": 0.055, "PRD_GL": 0.012, "PRD_VL": 0.028}

    for r_month in report_months:
        active = base_loans[base_loans["orig_month"] <= r_month].copy()
        if active.empty:
            continue

        mob = (
            (r_month.year - active["orig_month"].dt.year) * 12
            + (r_month.month - active["orig_month"].dt.month)
        )
        mask = mob < active["tenure_months"]
        active = active[mask].copy()
        mob = mob[mask]
        if active.empty:
            continue

        rem_ratio = np.clip(1.0 - (mob / active["tenure_months"]), 0.05, 1.0)
        pos = np.round(active["principal_amount"] * rem_ratio, 2)

        monthly_rate = active["interest_rate_pct"] / 1200.0
        interest_accrued = np.round(pos * monthly_rate, 2)
        cof_rate = active["product_id"].map(prod_cof) / 1200.0
        interest_expense = np.round(pos * cof_rate, 2)

        base_p = active["product_id"].map(prod_risk).values
        cibil_factor = np.where(active["cibil_score"] < 680, 2.2, np.where(active["cibil_score"] < 730, 1.2, 0.6))
        mob_factor = np.clip(mob.values / 6.0, 0.2, 1.5)
        stress_prob = np.clip(base_p * cibil_factor * mob_factor, 0.005, 0.35)

        rand_u = np.random.rand(len(active))
        dpd_days = np.where(
            rand_u < stress_prob * 0.30,
            np.random.randint(91, 180, size=len(active)),
            np.where(
                rand_u < stress_prob * 0.55,
                np.random.randint(61, 91, size=len(active)),
                np.where(
                    rand_u < stress_prob * 0.80,
                    np.random.randint(31, 61, size=len(active)),
                    np.where(rand_u < stress_prob, np.random.randint(1, 31, size=len(active)), 0),
                ),
            ),
        )

        prov_rate = np.where(dpd_days > 90, 0.25, np.where(dpd_days > 60, 0.15, np.where(dpd_days > 30, 0.05, 0.004)))
        provision_inr = np.round(pos * prov_rate, 2)

        interest_income = np.where(dpd_days > 90, 0.0, interest_accrued)

        snap = pd.DataFrame(
            {
                "snapshot_month": r_month,
                "loan_id": active["loan_id"].values,
                "branch_id": active["branch_id"].values,
                "product_id": active["product_id"].values,
                "mob": mob.values,
                "principal_outstanding": pos.values,
                "interest_income_inr": interest_income,
                "interest_expense_inr": interest_expense.values,
                "dpd_days": dpd_days,
                "provision_inr": provision_inr,
            }
        )
        snapshots.append(snap)

    return pd.concat(snapshots, ignore_index=True)


def generate_pnl_budget(
    branches: pd.DataFrame, products: pd.DataFrame, loans: pd.DataFrame, snapshots: pd.DataFrame
) -> pd.DataFrame:
    base_loans = loans.drop_duplicates(subset=["loan_id"]).copy()
    base_loans["month_date"] = base_loans["origination_date"].dt.to_period("M").dt.to_timestamp()

    disb = (
        base_loans.groupby(["month_date", "branch_id", "product_id"], as_index=False)["principal_amount"]
        .sum()
        .rename(columns={"principal_amount": "actual_disbursement"})
    )

    inc = (
        snapshots.groupby(["snapshot_month", "branch_id", "product_id"], as_index=False)
        .agg(
            actual_interest_income=("interest_income_inr", "sum"),
            actual_aum=("principal_outstanding", "sum"),
        )
        .rename(columns={"snapshot_month": "month_date"})
    )

    merged = pd.merge(inc, disb, on=["month_date", "branch_id", "product_id"], how="left").fillna(0)

    n = len(merged)
    merged["budget_disbursement"] = np.round(
        merged["actual_disbursement"] * np.random.uniform(0.92, 1.15, size=n), 2
    )
    merged["budget_interest_income"] = np.round(
        merged["actual_interest_income"] * np.random.uniform(0.94, 1.10, size=n), 2
    )

    base_opex = np.random.uniform(45000, 85000, size=n)
    merged["budget_opex_inr"] = np.round(base_opex + merged["actual_aum"] * 0.0022, 2)
    merged["actual_opex_inr"] = np.round(
        merged["budget_opex_inr"] * np.random.uniform(0.90, 1.14, size=n), 2
    )

    return merged[
        [
            "month_date",
            "branch_id",
            "product_id",
            "budget_disbursement",
            "budget_interest_income",
            "budget_opex_inr",
            "actual_opex_inr",
        ]
    ]


def main():
    print("Generating NBFC Bronze Layer datasets...")
    branches = generate_branches()
    products = generate_products()
    loans = generate_loans(branches, products, n_loans=18000)
    snapshots = generate_monthly_snapshots(loans, products)
    pnl_budget = generate_pnl_budget(branches, products, loans, snapshots)

    files = {
        "branches_raw.csv": branches,
        "products_raw.csv": products,
        "loans_raw.csv": loans,
        "monthly_snapshots_raw.csv": snapshots,
        "pnl_budget_raw.csv": pnl_budget,
    }

    for fname, df in files.items():
        path = os.path.join(BRONZE_DIR, fname)
        df.to_csv(path, index=False)
        print(f"  [OK] {path} -> {len(df):,} rows")

    print("Bronze layer generation complete!")


if __name__ == "__main__":
    main()