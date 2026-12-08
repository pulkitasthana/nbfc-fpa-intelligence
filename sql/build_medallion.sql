-- ============================================================================
-- SILVER LAYER: Cleaning, Deduplication, Standardization & Business Rules
-- ============================================================================

CREATE OR REPLACE TABLE silver_branches AS
SELECT
    TRIM(branch_id) AS branch_id,
    TRIM(branch_name) AS branch_name,
    TRIM(state) AS state,
    TRIM(region) AS region,
    TRIM(city_tier) AS city_tier
FROM read_csv_auto('data/bronze/branches_raw.csv', header=True);

CREATE OR REPLACE TABLE silver_products AS
SELECT
    TRIM(product_id) AS product_id,
    TRIM(product_name) AS product_name,
    TRIM(security_type) AS security_type,
    CAST(base_yield_pct AS DOUBLE) AS base_yield_pct,
    CAST(cost_of_funds_pct AS DOUBLE) AS cost_of_funds_pct,
    CAST(processing_fee_pct AS DOUBLE) AS processing_fee_pct,
    CAST(standard_tenure_months AS INTEGER) AS standard_tenure_months
FROM read_csv_auto('data/bronze/products_raw.csv', header=True);

CREATE OR REPLACE TABLE silver_loans AS
WITH deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY loan_id ORDER BY origination_date) AS rn
    FROM read_csv_auto('data/bronze/loans_raw.csv', header=True)
)
SELECT
    TRIM(loan_id) AS loan_id,
    CAST(origination_date AS DATE) AS origination_date,
    DATE_TRUNC('month', CAST(origination_date AS DATE)) AS origination_month,
    TRIM(branch_id) AS branch_id,
    TRIM(product_id) AS product_id,
    CASE
        WHEN LOWER(TRIM(channel)) = 'branch direct' THEN 'Branch Direct'
        WHEN LOWER(TRIM(channel)) = 'dsa partner' THEN 'DSA Partner'
        WHEN LOWER(TRIM(channel)) = 'digital app' THEN 'Digital App'
        ELSE 'Other'
    END AS channel,
    CAST(cibil_score AS INTEGER) AS cibil_score,
    CASE
        WHEN CAST(cibil_score AS INTEGER) < 680 THEN 'Subprime (<680)'
        WHEN CAST(cibil_score AS INTEGER) < 730 THEN 'Near-Prime (680-729)'
        WHEN CAST(cibil_score AS INTEGER) < 780 THEN 'Prime (730-779)'
        ELSE 'Super-Prime (780+)'
    END AS cibil_band,
    CAST(principal_amount AS DOUBLE) AS principal_amount,
    CAST(interest_rate_pct AS DOUBLE) AS interest_rate_pct,
    CAST(tenure_months AS INTEGER) AS tenure_months,
    CAST(processing_fee_inr AS DOUBLE) AS processing_fee_inr
FROM deduped
WHERE rn = 1;

CREATE OR REPLACE TABLE silver_monthly_snapshots AS
SELECT
    CAST(snapshot_month AS DATE) AS snapshot_month,
    TRIM(loan_id) AS loan_id,
    TRIM(branch_id) AS branch_id,
    TRIM(product_id) AS product_id,
    CAST(mob AS INTEGER) AS mob,
    CAST(principal_outstanding AS DOUBLE) AS principal_outstanding,
    CAST(interest_income_inr AS DOUBLE) AS interest_income_inr,
    CAST(interest_expense_inr AS DOUBLE) AS interest_expense_inr,
    CAST(dpd_days AS INTEGER) AS dpd_days,
    CASE
        WHEN CAST(dpd_days AS INTEGER) = 0 THEN '0 DPD (Current)'
        WHEN CAST(dpd_days AS INTEGER) <= 30 THEN '1-30 DPD (SMA-0)'
        WHEN CAST(dpd_days AS INTEGER) <= 60 THEN '31-60 DPD (SMA-1)'
        WHEN CAST(dpd_days AS INTEGER) <= 90 THEN '61-90 DPD (SMA-2)'
        ELSE '90+ DPD (NPA)'
    END AS dpd_bucket,
    CASE WHEN CAST(dpd_days AS INTEGER) > 90 THEN 1 ELSE 0 END AS is_npa,
    CASE WHEN CAST(dpd_days AS INTEGER) > 30 THEN 1 ELSE 0 END AS is_par30,
    CAST(provision_inr AS DOUBLE) AS provision_inr
FROM read_csv_auto('data/bronze/monthly_snapshots_raw.csv', header=True);

CREATE OR REPLACE TABLE silver_pnl_budget AS
SELECT
    CAST(month_date AS DATE) AS month_date,
    TRIM(branch_id) AS branch_id,
    TRIM(product_id) AS product_id,
    CAST(budget_disbursement AS DOUBLE) AS budget_disbursement,
    CAST(budget_interest_income AS DOUBLE) AS budget_interest_income,
    CAST(budget_opex_inr AS DOUBLE) AS budget_opex_inr,
    CAST(actual_opex_inr AS DOUBLE) AS actual_opex_inr
FROM read_csv_auto('data/bronze/pnl_budget_raw.csv', header=True);


-- ============================================================================
-- GOLD LAYER: Analytics-Ready Star Schema (Power BI & FP&A Excel)
-- ============================================================================

CREATE OR REPLACE TABLE dim_date AS
WITH months AS (
    SELECT DISTINCT snapshot_month AS month_date
    FROM silver_monthly_snapshots
)
SELECT
    month_date,
    EXTRACT(YEAR FROM month_date) AS calendar_year,
    EXTRACT(MONTH FROM month_date) AS calendar_month_num,
    STRFTIME(month_date, '%b %Y') AS month_label,
    CASE
        WHEN EXTRACT(MONTH FROM month_date) >= 4
            THEN 'FY' || RIGHT(CAST(EXTRACT(YEAR FROM month_date) + 1 AS VARCHAR), 2)
        ELSE 'FY' || RIGHT(CAST(EXTRACT(YEAR FROM month_date) AS VARCHAR), 2)
    END AS fiscal_year,
    CASE
        WHEN EXTRACT(MONTH FROM month_date) IN (4, 5, 6) THEN 'Q1'
        WHEN EXTRACT(MONTH FROM month_date) IN (7, 8, 9) THEN 'Q2'
        WHEN EXTRACT(MONTH FROM month_date) IN (10, 11, 12) THEN 'Q3'
        ELSE 'Q4'
    END AS fiscal_quarter
FROM months
ORDER BY month_date;

CREATE OR REPLACE TABLE dim_branch AS
SELECT * FROM silver_branches;

CREATE OR REPLACE TABLE dim_product AS
SELECT * FROM silver_products;

CREATE OR REPLACE TABLE fact_loans AS
SELECT * FROM silver_loans;

CREATE OR REPLACE TABLE fact_monthly_portfolio AS
SELECT * FROM silver_monthly_snapshots;

CREATE OR REPLACE TABLE fact_fpa_monthly AS
WITH disb_agg AS (
    SELECT
        origination_month AS month_date,
        branch_id,
        product_id,
        COUNT(loan_id) AS loans_disbursed,
        SUM(principal_amount) AS actual_disbursement,
        SUM(processing_fee_inr) AS fee_income_inr
    FROM silver_loans
    GROUP BY 1, 2, 3
),
snap_agg AS (
    SELECT
        snapshot_month AS month_date,
        branch_id,
        product_id,
        COUNT(loan_id) AS active_loans,
        SUM(principal_outstanding) AS aum_inr,
        SUM(CASE WHEN is_npa = 1 THEN principal_outstanding ELSE 0 END) AS gnpa_aum_inr,
        SUM(CASE WHEN is_par30 = 1 THEN principal_outstanding ELSE 0 END) AS par30_aum_inr,
        SUM(interest_income_inr) AS actual_interest_income,
        SUM(interest_expense_inr) AS actual_interest_expense,
        SUM(provision_inr) AS credit_cost_provision_inr
    FROM silver_monthly_snapshots
    GROUP BY 1, 2, 3
)
SELECT
    s.month_date,
    s.branch_id,
    s.product_id,
    COALESCE(d.loans_disbursed, 0) AS loans_disbursed,
    COALESCE(d.actual_disbursement, 0.0) AS actual_disbursement,
    COALESCE(b.budget_disbursement, 0.0) AS budget_disbursement,
    s.active_loans,
    s.aum_inr,
    s.gnpa_aum_inr,
    s.par30_aum_inr,
    s.actual_interest_income,
    COALESCE(b.budget_interest_income, 0.0) AS budget_interest_income,
    s.actual_interest_expense,
    (s.actual_interest_income - s.actual_interest_expense) AS net_interest_income_inr,
    COALESCE(d.fee_income_inr, 0.0) AS fee_income_inr,
    (s.actual_interest_income - s.actual_interest_expense + COALESCE(d.fee_income_inr, 0.0)) AS total_net_income_inr,
    COALESCE(b.actual_opex_inr, 0.0) AS actual_opex_inr,
    COALESCE(b.budget_opex_inr, 0.0) AS budget_opex_inr,
    s.credit_cost_provision_inr,
    (
        (s.actual_interest_income - s.actual_interest_expense + COALESCE(d.fee_income_inr, 0.0))
        - COALESCE(b.actual_opex_inr, 0.0)
        - s.credit_cost_provision_inr
    ) AS pbt_inr
FROM snap_agg s
LEFT JOIN disb_agg d
    ON s.month_date = d.month_date
   AND s.branch_id = d.branch_id
   AND s.product_id = d.product_id
LEFT JOIN silver_pnl_budget b
    ON s.month_date = b.month_date
   AND s.branch_id = b.branch_id
   AND s.product_id = b.product_id;