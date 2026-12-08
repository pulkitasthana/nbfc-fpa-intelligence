import os
import duckdb
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

DB_PATH = os.path.join("data", "nbfc_warehouse.duckdb")
OUT_PATH = os.path.join("excel", "NBFC_FPA_Variance_Model.xlsx")
os.makedirs("excel", exist_ok=True)

# Styling palette
NAVY_FILL = PatternFill("solid", fgColor="1B365D")
SUB_FILL = PatternFill("solid", fgColor="D9E1F2")
TOTAL_FILL = PatternFill("solid", fgColor="EDEDED")
WHITE_BOLD = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
DARK_BOLD = Font(name="Calibri", size=11, bold=True, color="1B365D")
TOTAL_BOLD = Font(name="Calibri", size=11, bold=True, color="000000")
BODY_FONT = Font(name="Calibri", size=10, color="000000")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1B365D")

THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def style_header(ws, row_idx, num_cols):
    for c in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = NAVY_FILL
        cell.font = WHITE_BOLD
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row_idx].height = 26


def auto_fit_columns(ws):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if val.startswith("="):
                val = "123,456.78"
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 32)


def build_workbook():
    con = duckdb.connect(DB_PATH, read_only=True)
    wb = openpyxl.Workbook()

    # ------------------------------------------------------------------
    # SHEET 1: Executive P&L Summary (FY26 Budget vs Actuals, INR Cr)
    # ------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "Executive_PnL_Summary"
    ws1.views.sheetView[0].showGridLines = True

    ws1["A1"] = "NBFC Executive FP&A — FY26 Budget vs. Actuals Summary (INR Crores)"
    ws1["A1"].font = TITLE_FONT

    fy26 = con.execute("""
        SELECT
            ROUND(SUM(f.actual_disbursement) / 1e7, 2),
            ROUND(SUM(f.budget_disbursement) / 1e7, 2),
            ROUND(SUM(f.actual_interest_income) / 1e7, 2),
            ROUND(SUM(f.budget_interest_income) / 1e7, 2),
            ROUND(SUM(f.actual_interest_expense) / 1e7, 2),
            ROUND(SUM(f.fee_income_inr) / 1e7, 2),
            ROUND(SUM(f.actual_opex_inr) / 1e7, 2),
            ROUND(SUM(f.budget_opex_inr) / 1e7, 2),
            ROUND(SUM(f.credit_cost_provision_inr) / 1e7, 2)
        FROM fact_fpa_monthly f
        JOIN dim_date d ON f.month_date = d.month_date
        WHERE d.fiscal_year = 'FY26'
    """).fetchone()

    headers1 = ["Line Item (INR Cr)", "FY26 Actual", "FY26 Budget", "Variance (Act - Bud)", "Variance %"]
    ws1.append([])
    ws1.append(headers1)
    style_header(ws1, 3, len(headers1))

    rows1 = [
        ("Disbursements", fy26[0], fy26[1], "=B4-C4", "=IFERROR(D4/C4, 0)"),
        ("Interest Income", fy26[2], fy26[3], "=B5-C5", "=IFERROR(D5/C5, 0)"),
        ("Interest Expense", fy26[4], fy26[4], "=B6-C6", "=IFERROR(D6/C6, 0)"),
        ("Net Interest Income (NII)", "=B5-B6", "=C5-C6", "=B7-C7", "=IFERROR(D7/C7, 0)"),
        ("Processing Fee Income", fy26[5], fy26[5], "=B8-C8", "=IFERROR(D8/C8, 0)"),
        ("Total Net Income", "=B7+B8", "=C7+C8", "=B9-C9", "=IFERROR(D9/C9, 0)"),
        ("Operating Expenses (Opex)", fy26[6], fy26[7], "=B10-C10", "=IFERROR(D10/C10, 0)"),
        ("Credit Cost (Provisions)", fy26[8], fy26[8], "=B11-C11", "=IFERROR(D11/C11, 0)"),
        ("Profit Before Tax (PBT)", "=B9-B10-B11", "=C9-C10-C11", "=B12-C12", "=IFERROR(D12/C12, 0)"),
    ]

    highlight_rows = {7, 9, 12}
    for idx, r in enumerate(rows1, start=4):
        ws1.append(list(r))
        for c in range(1, 6):
            cell = ws1.cell(row=idx, column=c)
            cell.border = THIN_BORDER
            cell.font = TOTAL_BOLD if idx in highlight_rows else BODY_FONT
            if idx in highlight_rows:
                cell.fill = TOTAL_FILL
            if c in (2, 3, 4):
                cell.number_format = "#,##0.00"
            elif c == 5:
                cell.number_format = "0.0%"

    auto_fit_columns(ws1)

    # ------------------------------------------------------------------
    # SHEET 2: Product-Wise FP&A Variance (FY26, INR Cr)
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("Product_Variance")
    ws2["A1"] = "FY26 Product-Wise FP&A & Credit Risk Variance (INR Crores)"
    ws2["A1"].font = TITLE_FONT
    ws2.append([])

    headers2 = [
        "Product",
        "Security Type",
        "Actual Disb (Cr)",
        "Budget Disb (Cr)",
        "Disb Ach %",
        "Closing AUM (Cr)",
        "GNPA %",
        "Actual Opex (Cr)",
        "Budget Opex (Cr)",
        "Opex Var (Cr)",
        "FY26 PBT (Cr)",
    ]
    ws2.append(headers2)
    style_header(ws2, 3, len(headers2))

    prod_df = con.execute("""
        WITH closing AS (
            SELECT
                product_id,
                SUM(aum_inr) / 1e7 AS closing_aum_cr,
                SUM(gnpa_aum_inr) / NULLIF(SUM(aum_inr), 0) AS gnpa_ratio
            FROM fact_fpa_monthly
            WHERE month_date = (SELECT MAX(month_date) FROM fact_fpa_monthly)
            GROUP BY 1
        )
        SELECT
            p.product_name,
            p.security_type,
            ROUND(SUM(f.actual_disbursement) / 1e7, 2) AS act_disb,
            ROUND(SUM(f.budget_disbursement) / 1e7, 2) AS bud_disb,
            ROUND(c.closing_aum_cr, 2) AS closing_aum,
            ROUND(c.gnpa_ratio, 4) AS gnpa_ratio,
            ROUND(SUM(f.actual_opex_inr) / 1e7, 2) AS act_opex,
            ROUND(SUM(f.budget_opex_inr) / 1e7, 2) AS bud_opex,
            ROUND(SUM(f.pbt_inr) / 1e7, 2) AS pbt
        FROM fact_fpa_monthly f
        JOIN dim_product p ON f.product_id = p.product_id
        JOIN dim_date d ON f.month_date = d.month_date
        JOIN closing c ON f.product_id = c.product_id
        WHERE d.fiscal_year = 'FY26'
        GROUP BY 1, 2, c.closing_aum_cr, c.gnpa_ratio
        ORDER BY closing_aum DESC
    """).fetchall()

    for idx, row in enumerate(prod_df, start=4):
        ws2.append([
            row[0], row[1], row[2], row[3], f"=IFERROR(C{idx}/D{idx}, 0)",
            row[4], row[5], row[6], row[7], f"=H{idx}-I{idx}", row[8]
        ])
        for c in range(1, 12):
            cell = ws2.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (3, 4, 6, 8, 9, 10, 11):
                cell.number_format = "#,##0.00"
            elif c in (5, 7):
                cell.number_format = "0.00%"

    tot_r = len(prod_df) + 4
    ws2.append([
        "Total", "", f"=SUM(C4:C{tot_r-1})", f"=SUM(D4:D{tot_r-1})", f"=IFERROR(C{tot_r}/D{tot_r}, 0)",
        f"=SUM(F4:F{tot_r-1})", "", f"=SUM(H4:H{tot_r-1})", f"=SUM(I4:I{tot_r-1})",
        f"=H{tot_r}-I{tot_r}", f"=SUM(K4:K{tot_r-1})"
    ])
    for c in range(1, 12):
        cell = ws2.cell(row=tot_r, column=c)
        cell.font = TOTAL_BOLD
        cell.fill = TOTAL_FILL
        cell.border = THIN_BORDER
        if c in (3, 4, 6, 8, 9, 10, 11):
            cell.number_format = "#,##0.00"
        elif c == 5:
            cell.number_format = "0.00%"

    auto_fit_columns(ws2)

    # ------------------------------------------------------------------
    # SHEET 3: Branch Risk & FP&A Scorecard (FY26)
    # ------------------------------------------------------------------
    ws3 = wb.create_sheet("Branch_Scorecard")
    ws3["A1"] = "FY26 Branch-Level Performance & Credit Risk Scorecard (INR Crores)"
    ws3["A1"].font = TITLE_FONT
    ws3.append([])

    headers3 = [
        "Branch", "Region", "City Tier", "Closing AUM (Cr)", "Disb Actual (Cr)",
        "Disb Budget (Cr)", "Disb Ach %", "GNPA %", "PAR 30+ %", "FY26 PBT (Cr)"
    ]
    ws3.append(headers3)
    style_header(ws3, 3, len(headers3))

    br_df = con.execute("""
        WITH closing AS (
            SELECT
                branch_id,
                SUM(aum_inr) / 1e7 AS closing_aum_cr,
                SUM(gnpa_aum_inr) / NULLIF(SUM(aum_inr), 0) AS gnpa_ratio,
                SUM(par30_aum_inr) / NULLIF(SUM(aum_inr), 0) AS par30_ratio
            FROM fact_fpa_monthly
            WHERE month_date = (SELECT MAX(month_date) FROM fact_fpa_monthly)
            GROUP BY 1
        )
        SELECT
            b.branch_name, b.region, b.city_tier,
            ROUND(c.closing_aum_cr, 2),
            ROUND(SUM(f.actual_disbursement) / 1e7, 2),
            ROUND(SUM(f.budget_disbursement) / 1e7, 2),
            ROUND(c.gnpa_ratio, 4),
            ROUND(c.par30_ratio, 4),
            ROUND(SUM(f.pbt_inr) / 1e7, 2)
        FROM fact_fpa_monthly f
        JOIN dim_branch b ON f.branch_id = b.branch_id
        JOIN dim_date d ON f.month_date = d.month_date
        JOIN closing c ON f.branch_id = c.branch_id
        WHERE d.fiscal_year = 'FY26'
        GROUP BY 1, 2, 3, c.closing_aum_cr, c.gnpa_ratio, c.par30_ratio
        ORDER BY c.closing_aum_cr DESC
    """).fetchall()

    for idx, row in enumerate(br_df, start=4):
        ws3.append([
            row[0], row[1], row[2], row[3], row[4], row[5],
            f"=IFERROR(E{idx}/F{idx}, 0)", row[6], row[7], row[8]
        ])
        for c in range(1, 11):
            cell = ws3.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (4, 5, 6, 10):
                cell.number_format = "#,##0.00"
            elif c in (7, 8, 9):
                cell.number_format = "0.00%"

    auto_fit_columns(ws3)

    # ------------------------------------------------------------------
    # SHEET 4: 24-Month Trend (Apr 2024 – Mar 2026)
    # ------------------------------------------------------------------
    ws4 = wb.create_sheet("Monthly_Trend")
    ws4["A1"] = "24-Month Portfolio & P&L Trend (INR Crores)"
    ws4["A1"].font = TITLE_FONT
    ws4.append([])

    headers4 = [
        "Month", "FY", "Quarter", "Disbursement (Cr)", "Closing AUM (Cr)",
        "NII (Cr)", "Opex (Cr)", "Credit Cost (Cr)", "PBT (Cr)", "GNPA %"
    ]
    ws4.append(headers4)
    style_header(ws4, 3, len(headers4))

    trend_df = con.execute("""
        SELECT
            d.month_label, d.fiscal_year, d.fiscal_quarter,
            ROUND(SUM(f.actual_disbursement) / 1e7, 2),
            ROUND(SUM(f.aum_inr) / 1e7, 2),
            ROUND(SUM(f.net_interest_income_inr) / 1e7, 2),
            ROUND(SUM(f.actual_opex_inr) / 1e7, 2),
            ROUND(SUM(f.credit_cost_provision_inr) / 1e7, 2),
            ROUND(SUM(f.pbt_inr) / 1e7, 2),
            ROUND(SUM(f.gnpa_aum_inr) / NULLIF(SUM(f.aum_inr), 0), 4)
        FROM fact_fpa_monthly f
        JOIN dim_date d ON f.month_date = d.month_date
        GROUP BY d.month_date, d.month_label, d.fiscal_year, d.fiscal_quarter
        ORDER BY d.month_date
    """).fetchall()

    for idx, row in enumerate(trend_df, start=4):
        ws4.append(list(row))
        for c in range(1, 11):
            cell = ws4.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (4, 5, 6, 7, 8, 9):
                cell.number_format = "#,##0.00"
            elif c == 10:
                cell.number_format = "0.00%"

    auto_fit_columns(ws4)

    wb.save(OUT_PATH)
    con.close()
    print(f"[OK] Executive Excel FP&A Model generated: {OUT_PATH}")


if __name__ == "__main__":
    build_workbook()