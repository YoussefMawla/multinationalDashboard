import sqlite3
from pathlib import Path


def q4_performance(db_path: Path, branch: str = None) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        where_clause = ""
        params = []
        if branch:
            where_clause = " WHERE LOWER(b.branch_name) = LOWER(?)"
            params.append(branch.strip())

        sql = f"""
            SELECT
                b.branch_name,
                r.region_name,
                ROUND(SUM(CASE WHEN CAST(strftime('%m', s.sale_date) AS INTEGER) BETWEEN 10 AND 12 THEN s.total_amount_usd ELSE 0 END), 2) AS q4_revenue_usd,
                ROUND(SUM(CASE WHEN CAST(strftime('%m', s.sale_date) AS INTEGER) BETWEEN 10 AND 12 THEN s.profit_usd ELSE 0 END), 2) AS q4_profit_usd,
                ROUND(SUM(s.total_amount_usd), 2) AS full_year_revenue_usd,
                ROUND(SUM(s.profit_usd), 2) AS full_year_profit_usd
            FROM sales s
            JOIN branches b ON s.branch_id = b.branch_id
            JOIN regions r ON b.region_id = r.region_id
            {where_clause}
            GROUP BY b.branch_id, b.branch_name, r.region_name
            ORDER BY q4_revenue_usd DESC
        """
        rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
        for row in rows:
            yr_rev = row["full_year_revenue_usd"] or 0.0
            row["q4_share_pct"] = round((row["q4_revenue_usd"] / yr_rev) * 100, 2) if yr_rev > 0 else 0.0
        return {"count": len(rows), "branches": rows}
    finally:
        conn.close()


def distressed_cost_branches(db_path: Path, threshold: float = 0.35) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        sql = """
            WITH branch_sales AS (
                SELECT
                    b.branch_id,
                    b.branch_name,
                    r.region_name,
                    ROUND(COALESCE(SUM(s.total_amount_usd), 0), 2) AS total_revenue_usd,
                    ROUND(COALESCE(SUM(s.profit_usd), 0), 2) AS total_profit_usd
                FROM branches b
                JOIN regions r ON b.region_id = r.region_id
                LEFT JOIN sales s ON b.branch_id = s.branch_id
                GROUP BY b.branch_id, b.branch_name, r.region_name
            ),
            branch_costs AS (
                SELECT
                    branch_id,
                    ROUND(COALESCE(SUM(operating_cost_usd), 0), 2) AS total_operating_cost_usd
                FROM hr_branch_metrics
                GROUP BY branch_id
            )
            SELECT
                bs.branch_name,
                bs.region_name,
                bs.total_revenue_usd,
                bs.total_profit_usd,
                COALESCE(bc.total_operating_cost_usd, 0) AS total_operating_cost_usd
            FROM branch_sales bs
            LEFT JOIN branch_costs bc ON bs.branch_id = bc.branch_id
            ORDER BY total_operating_cost_usd DESC
        """
        results = []
        for row in conn.execute(sql).fetchall():
            item = dict(row)
            rev = item["total_revenue_usd"] or 0.0
            op_cost = item["total_operating_cost_usd"] or 0.0
            ratio = round(op_cost / rev, 4) if rev > 0 else 999.0
            item["operating_cost_to_revenue_ratio"] = ratio
            item["is_distressed"] = ratio >= threshold
            results.append(item)

        distressed = [r for r in results if r["is_distressed"]]
        return {
            "threshold": threshold,
            "distressed_count": len(distressed),
            "distressed_branches": distressed,
            "all_branches": results,
        }
    finally:
        conn.close()