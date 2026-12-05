import json
import sqlite3
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw_sources"
DB_PATH = BASE_DIR / "multinational.db"

FX_TO_USD = {
    "USD": 1.0,
    "EUR": 1.08,
    "SGD": 0.74,
    "EGP": 0.020,
}


def clean_str(val):
    if pd.isna(val):
        return None
    cleaned = " ".join(str(val).strip().split())
    return cleaned if cleaned else None


def init_db(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS regions (
        region_id INTEGER PRIMARY KEY AUTOINCREMENT,
        region_name TEXT NOT NULL UNIQUE
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS branches (
        branch_id INTEGER PRIMARY KEY AUTOINCREMENT,
        branch_name TEXT NOT NULL UNIQUE,
        city TEXT NOT NULL,
        country TEXT NOT NULL,
        currency TEXT NOT NULL,
        region_id INTEGER NOT NULL,
        FOREIGN KEY (region_id) REFERENCES regions(region_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sku TEXT NOT NULL UNIQUE,
        product_name TEXT NOT NULL,
        category TEXT NOT NULL,
        unit_price_usd REAL NOT NULL CHECK (unit_price_usd >= 0),
        unit_cost_usd REAL NOT NULL CHECK (unit_cost_usd >= 0)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_date TEXT NOT NULL,
        branch_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        total_amount_usd REAL NOT NULL,
        profit_usd REAL NOT NULL,
        FOREIGN KEY (branch_id) REFERENCES branches(branch_id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS hr_branch_metrics (
        metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
        branch_id INTEGER NOT NULL,
        period TEXT NOT NULL,
        headcount INTEGER NOT NULL CHECK (headcount >= 0),
        avg_salary_usd REAL NOT NULL CHECK (avg_salary_usd >= 0),
        operating_cost_usd REAL NOT NULL CHECK (operating_cost_usd >= 0),
        UNIQUE(branch_id, period),
        FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
    );
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(sale_date);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_sales_branch ON sales(branch_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_sales_product ON sales(product_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_branches_region ON branches(region_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_hr_branch_period ON hr_branch_metrics(branch_id, period);")

    conn.commit()


def run_etl(sales_xlsx_path: Path = None) -> dict:
    sales_file = sales_xlsx_path or (RAW_DIR / "sales_data.xlsx")
    hr_file = RAW_DIR / "branches_hr.csv"
    prod_file = RAW_DIR / "products_costs.json"

    sales_df = pd.read_excel(sales_file, sheet_name="Raw_Sales")
    hr_df = pd.read_csv(hr_file)
    with open(prod_file, "r", encoding="utf-8") as f:
        prod_data = json.load(f)
    prod_df = pd.DataFrame(prod_data)

    raw_sales_count = len(sales_df)

    # تنظيف المنتجات
    prod_df["sku"] = prod_df["sku"].apply(clean_str)
    prod_df["product_name"] = prod_df["product_name"].apply(clean_str)
    prod_df["category"] = prod_df["category"].apply(clean_str)
    prod_df["currency"] = prod_df["currency"].apply(lambda x: clean_str(x).upper() if clean_str(x) else "USD")
    prod_df = prod_df.dropna(subset=["sku", "product_name", "category"]).drop_duplicates(subset=["sku"])

    prod_df["fx"] = prod_df["currency"].map(FX_TO_USD).fillna(1.0)
    prod_df["unit_price_usd"] = (prod_df["unit_price"].astype(float) * prod_df["fx"]).round(2)
    prod_df["unit_cost_usd"] = (prod_df["unit_cost"].astype(float) * prod_df["fx"]).round(2)

    # تنظيف الفروع و HR وإخفاء الهوية الفردية
    drop_pii_cols = [c for c in hr_df.columns if c.lower() in {"employee_name", "national_id", "ssn", "email", "phone"}]
    if drop_pii_cols:
        hr_df = hr_df.drop(columns=drop_pii_cols)

    hr_df["branch_name"] = hr_df["branch_name"].apply(clean_str)
    hr_df["city"] = hr_df["city"].apply(clean_str)
    hr_df["country"] = hr_df["country"].apply(clean_str)
    hr_df["region_name"] = hr_df["region_name"].apply(clean_str)
    hr_df["period"] = hr_df["period"].apply(clean_str)
    hr_df["currency"] = hr_df["currency"].apply(lambda x: clean_str(x).upper() if clean_str(x) else "USD")
    hr_df = hr_df.dropna(subset=["branch_name", "city", "country", "region_name", "period"])

    hr_df["fx"] = hr_df["currency"].map(FX_TO_USD).fillna(1.0)
    hr_df["avg_salary_usd"] = (hr_df["avg_salary"].astype(float) * hr_df["fx"]).round(2)
    hr_df["operating_cost_usd"] = (hr_df["operating_cost"].astype(float) * hr_df["fx"]).round(2)
    hr_df["headcount"] = hr_df["headcount"].astype(int)

    # تنظيف المبيعات
    sales_df["branch_name"] = sales_df["branch_name"].apply(clean_str)
    sales_df["sku"] = sales_df["sku"].apply(clean_str)
    sales_df["sale_date"] = pd.to_datetime(sales_df["sale_date"], format="mixed", dayfirst=True, errors="coerce").dt.strftime("%Y-%m-%d")
    sales_df["currency"] = sales_df["currency"].apply(lambda x: clean_str(x).upper() if clean_str(x) else "USD")
    sales_df["quantity"] = pd.to_numeric(sales_df["quantity"], errors="coerce")

    sales_df = sales_df.dropna(subset=["branch_name", "sku", "sale_date", "quantity"])
    sales_df = sales_df[sales_df["quantity"] > 0].drop_duplicates()
    sales_df["quantity"] = sales_df["quantity"].astype(int)

    conn = sqlite3.connect(DB_PATH)
    try:
        init_db(conn)
        cur = conn.cursor()

        for r_name in sorted(hr_df["region_name"].dropna().unique()):
            cur.execute("INSERT OR IGNORE INTO regions (region_name) VALUES (?);", (r_name,))

        cur.execute("SELECT region_id, region_name FROM regions;")
        region_map = {name: rid for rid, name in cur.fetchall()}

        branch_meta = hr_df[["branch_name", "city", "country", "currency", "region_name"]].drop_duplicates(subset=["branch_name"])
        for _, row in branch_meta.iterrows():
            cur.execute("""
                INSERT OR IGNORE INTO branches (branch_name, city, country, currency, region_id)
                VALUES (?, ?, ?, ?, ?);
            """, (row["branch_name"], row["city"], row["country"], row["currency"], region_map[row["region_name"]]))

        cur.execute("SELECT branch_id, branch_name FROM branches;")
        branch_map = {name: bid for bid, name in cur.fetchall()}

        for _, row in prod_df.iterrows():
            cur.execute("""
                INSERT INTO products (sku, product_name, category, unit_price_usd, unit_cost_usd)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(sku) DO UPDATE SET
                    product_name = excluded.product_name,
                    category = excluded.category,
                    unit_price_usd = excluded.unit_price_usd,
                    unit_cost_usd = excluded.unit_cost_usd;
            """, (row["sku"], row["product_name"], row["category"], row["unit_price_usd"], row["unit_cost_usd"]))

        cur.execute("SELECT product_id, sku, unit_price_usd, unit_cost_usd FROM products;")
        prod_lookup = {sku: (pid, price, cost) for pid, sku, price, cost in cur.fetchall()}

        for _, row in hr_df.iterrows():
            bid = branch_map.get(row["branch_name"])
            if bid:
                cur.execute("""
                    INSERT INTO hr_branch_metrics (branch_id, period, headcount, avg_salary_usd, operating_cost_usd)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(branch_id, period) DO UPDATE SET
                        headcount = excluded.headcount,
                        avg_salary_usd = excluded.avg_salary_usd,
                        operating_cost_usd = excluded.operating_cost_usd;
                """, (bid, row["period"], row["headcount"], row["avg_salary_usd"], row["operating_cost_usd"]))

        inserted_sales = 0
        for _, row in sales_df.iterrows():
            bid = branch_map.get(row["branch_name"])
            p_info = prod_lookup.get(row["sku"])
            if bid and p_info:
                pid, unit_price_usd, unit_cost_usd = p_info
                qty = int(row["quantity"])
                total_usd = round(qty * unit_price_usd, 2)
                profit_usd = round(qty * (unit_price_usd - unit_cost_usd), 2)
                cur.execute("""
                    INSERT INTO sales (sale_date, branch_id, product_id, quantity, total_amount_usd, profit_usd)
                    VALUES (?, ?, ?, ?, ?, ?);
                """, (row["sale_date"], bid, pid, qty, total_usd, profit_usd))
                inserted_sales += 1

        conn.commit()
    finally:
        conn.close()

    return {
        "raw_sales_rows": raw_sales_count,
        "cleaned_inserted_sales_rows": inserted_sales,
        "status": "ok",
    }


if __name__ == "__main__":
    summary = run_etl()
    print("ETL completed:", summary)