import sqlite3
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from etl_pipeline import DB_PATH, run_etl
import analytics

app = Flask(__name__)


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def build_sales_filters(args):
    clauses = []
    params = []

    if args.get("branch"):
        clauses.append("LOWER(b.branch_name) = LOWER(?)")
        params.append(args["branch"].strip())

    if args.get("region"):
        clauses.append("LOWER(r.region_name) = LOWER(?)")
        params.append(args["region"].strip())

    if args.get("category"):
        clauses.append("LOWER(p.category) = LOWER(?)")
        params.append(args["category"].strip())

    if args.get("start_date"):
        clauses.append("s.sale_date >= ?")
        params.append(args["start_date"].strip())

    if args.get("end_date"):
        clauses.append("s.sale_date <= ?")
        params.append(args["end_date"].strip())

    if args.get("quarter"):
        q = args["quarter"].strip().upper()
        q_months = {"Q1": ("01", "03"), "Q2": ("04", "06"), "Q3": ("07", "09"), "Q4": ("10", "12")}
        if q in q_months:
            m_start, m_end = q_months[q]
            clauses.append("strftime('%m', s.sale_date) BETWEEN ? AND ?")
            params.extend([m_start, m_end])

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


# 1) GET /api/sales
@app.get("/api/sales")
def get_sales():
    where_sql, params = build_sales_filters(request.args)
    limit = int(request.args.get("limit", 100))
    sql = f"""
        SELECT s.sale_id, s.sale_date, b.branch_name, r.region_name,
               p.product_name, p.category, s.quantity,
               s.total_amount_usd, s.profit_usd
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        ORDER BY s.sale_date DESC
        LIMIT ?
    """
    params.append(limit)
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify({"count": len(rows), "data": rows})


# 2) GET /api/kpis/summary
@app.get("/api/kpis/summary")
def get_kpis_summary():
    where_sql, params = build_sales_filters(request.args)
    sql = f"""
        SELECT
            COUNT(s.sale_id) AS total_orders,
            COALESCE(SUM(s.quantity), 0) AS total_units,
            ROUND(COALESCE(SUM(s.total_amount_usd), 0), 2) AS total_revenue_usd,
            ROUND(COALESCE(SUM(s.profit_usd), 0), 2) AS total_profit_usd
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
    """
    with get_db_connection() as conn:
        row = dict(conn.execute(sql, params).fetchone())
    return jsonify(row)


# 3) GET /api/sales/by-branch
@app.get("/api/sales/by-branch")
def get_sales_by_branch():
    where_sql, params = build_sales_filters(request.args)
    sql = f"""
        SELECT b.branch_name, r.region_name,
               ROUND(SUM(s.total_amount_usd), 2) AS revenue_usd,
               ROUND(SUM(s.profit_usd), 2) AS profit_usd,
               SUM(s.quantity) AS units_sold
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        GROUP BY b.branch_id, b.branch_name, r.region_name
        ORDER BY revenue_usd DESC
    """
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 4) GET /api/sales/by-region
@app.get("/api/sales/by-region")
def get_sales_by_region():
    where_sql, params = build_sales_filters(request.args)
    sql = f"""
        SELECT r.region_name,
               ROUND(SUM(s.total_amount_usd), 2) AS revenue_usd,
               ROUND(SUM(s.profit_usd), 2) AS profit_usd
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        GROUP BY r.region_id, r.region_name
        ORDER BY revenue_usd DESC
    """
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 5) GET /api/sales/by-category
@app.get("/api/sales/by-category")
def get_sales_by_category():
    where_sql, params = build_sales_filters(request.args)
    sql = f"""
        SELECT p.category,
               ROUND(SUM(s.total_amount_usd), 2) AS revenue_usd,
               ROUND(SUM(s.profit_usd), 2) AS profit_usd,
               SUM(s.quantity) AS units_sold
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        GROUP BY p.category
        ORDER BY revenue_usd DESC
    """
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 6) GET /api/sales/timeseries
@app.get("/api/sales/timeseries")
def get_sales_timeseries():
    where_sql, params = build_sales_filters(request.args)
    sql = f"""
        SELECT strftime('%Y-%m', s.sale_date) AS year_month,
               ROUND(SUM(s.total_amount_usd), 2) AS revenue_usd,
               ROUND(SUM(s.profit_usd), 2) AS profit_usd
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        GROUP BY year_month
        ORDER BY year_month ASC
    """
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 7) GET /api/products/top
@app.get("/api/products/top")
def get_top_products():
    where_sql, params = build_sales_filters(request.args)
    limit = int(request.args.get("limit", 5))
    sql = f"""
        SELECT p.sku, p.product_name, p.category,
               SUM(s.quantity) AS units_sold,
               ROUND(SUM(s.total_amount_usd), 2) AS revenue_usd,
               ROUND(SUM(s.profit_usd), 2) AS profit_usd
        FROM sales s
        JOIN branches b ON s.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        JOIN products p ON s.product_id = p.product_id
        {where_sql}
        GROUP BY p.product_id, p.sku, p.product_name, p.category
        ORDER BY profit_usd DESC
        LIMIT ?
    """
    params.append(limit)
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 8) GET /api/hr/branch-costs
@app.get("/api/hr/branch-costs")
def get_hr_branch_costs():
    clauses = []
    params = []
    if request.args.get("branch"):
        clauses.append("LOWER(b.branch_name) = LOWER(?)")
        params.append(request.args["branch"].strip())
    if request.args.get("period"):
        clauses.append("h.period = ?")
        params.append(request.args["period"].strip())
    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    sql = f"""
        SELECT b.branch_name, r.region_name, h.period,
               h.headcount,
               ROUND(h.avg_salary_usd, 2) AS avg_salary_usd,
               ROUND(h.operating_cost_usd, 2) AS operating_cost_usd
        FROM hr_branch_metrics h
        JOIN branches b ON h.branch_id = b.branch_id
        JOIN regions r ON b.region_id = r.region_id
        {where_sql}
        ORDER BY h.operating_cost_usd DESC
    """
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return jsonify(rows)


# 9) GET /api/analytics/q4-leaders
@app.get("/api/analytics/q4-leaders")
def get_q4_leaders():
    branch = request.args.get("branch")
    return jsonify(analytics.q4_performance(DB_PATH, branch=branch))


# 10) GET /api/analytics/distressed-branches
@app.get("/api/analytics/distressed-branches")
def get_distressed_branches():
    threshold = float(request.args.get("cost_ratio_threshold", 0.35))
    return jsonify(analytics.distressed_cost_branches(DB_PATH, threshold=threshold))


# POST /api/sales
@app.post("/api/sales")
def create_sale():
    data = request.get_json(silent=True) or {}
    required = ["sale_date", "branch_name", "sku", "quantity"]
    missing = [k for k in required if not data.get(k)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    qty = int(data["quantity"])
    if qty <= 0:
        return jsonify({"error": "quantity must be greater than 0"}), 400

    with get_db_connection() as conn:
        b_row = conn.execute(
            "SELECT branch_id FROM branches WHERE LOWER(branch_name) = LOWER(?)",
            (str(data["branch_name"]).strip(),)
        ).fetchone()
        p_row = conn.execute(
            "SELECT product_id, unit_price_usd, unit_cost_usd FROM products WHERE LOWER(sku) = LOWER(?)",
            (str(data["sku"]).strip(),)
        ).fetchone()

        if not b_row or not p_row:
            return jsonify({"error": "Invalid branch_name or sku"}), 404

        total_usd = round(qty * float(p_row["unit_price_usd"]), 2)
        profit_usd = round(qty * (float(p_row["unit_price_usd"]) - float(p_row["unit_cost_usd"])), 2)

        cur = conn.cursor()
        cur.execute("""
            INSERT INTO sales (sale_date, branch_id, product_id, quantity, total_amount_usd, profit_usd)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (str(data["sale_date"]).strip(), b_row["branch_id"], p_row["product_id"], qty, total_usd, profit_usd))
        conn.commit()
        new_id = cur.lastrowid

    return jsonify({
        "message": "Sale recorded successfully",
        "sale_id": new_id,
        "total_amount_usd": total_usd,
        "profit_usd": profit_usd
    }), 201


# POST /api/upload-excel
@app.post("/api/upload-excel")
def upload_excel():
    if "file" not in request.files:
        return jsonify({"error": "No file part in request"}), 400
    file = request.files["file"]
    if not file.filename.endswith((".xlsx", ".xls")):
        return jsonify({"error": "Only Excel files (.xlsx/.xls) are supported"}), 400

    upload_dir = Path(__file__).resolve().parent / "uploads"
    upload_dir.mkdir(exist_ok=True)
    save_path = upload_dir / file.filename
    file.save(save_path)

    etl_result = run_etl(sales_xlsx_path=save_path)
    return jsonify({"message": "Excel processed and DB updated", "etl": etl_result}), 200


# 11) GET /api/analytics/pca-clusters
@app.get("/api/analytics/pca-clusters")
def get_pca_clusters():
    k = int(request.args.get("k", 3))
    branch = request.args.get("branch")
    region = request.args.get("region")
    return jsonify(analytics.product_pca_clustering(DB_PATH, k=k, branch=branch, region=region))


# 12) GET /api/analytics/insights
@app.get("/api/analytics/insights")
def get_executive_insights():
    return jsonify(
        analytics.executive_narrative_insights(
            DB_PATH,
            branch=request.args.get("branch"),
            region=request.args.get("region"),
            category=request.args.get("category"),
            quarter=request.args.get("quarter"),
        )
    )


# 13) GET /
@app.get("/")
def index():
    template_path = Path(app.root_path) / app.template_folder / "index.html"
    if not template_path.is_file():
        return jsonify({"message": "Frontend is not available yet."})
    return render_template("index.html")


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)