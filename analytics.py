"""
analytics.py — DSAI 203 Advanced Analytics, PCA, Unsupervised Clustering & Storytelling Module
================================================================================================
Role: Student 3 (DSAI Analytics, Design Theory & Documentation Lead)
Compatibility: 100% compatible with Student 1's `multinational.db` schema and `app.py`.

Course Syllabus Alignment:
- Lec 6 & 7: Eigenvalues, Eigenvectors & Principal Component Analysis (PCA) for High-Dimensional Data.
- Lec 9: Visualization of Multi-Class Data With No Class Labels (Unsupervised K-Means Clustering).
- Lec 8 & Course Aims 5, 7: Data-Driven Storytelling & Automated Narrative Insights.
- Course Aim 6: Ethical Integrity (reporting Explained Variance % to prevent 2D projection misinterpretation).
"""

import math
import sqlite3
from pathlib import Path
import numpy as np

# Optional scikit-learn support with pure-NumPy fallback so the server never fails
try:
    from sklearn.preprocessing import StandardScaler
    from sklearn.decomposition import PCA
    from sklearn.cluster import KMeans
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


def _connect(db_path: Path) -> sqlite3.Connection:
    """Create a SQLite connection returning dictionary-like rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


# ==============================================================================
# 1. Q4 Seasonal Performance Analysis (Existing Endpoint Support)
# ==============================================================================
def q4_performance(db_path: Path, branch: str = None) -> dict:
    """
    Calculate Q4 (Oct-Dec) revenue/profit vs. full-year totals per branch.
    Answers business question on seasonal Q4 surges across multinational branches.
    """
    conn = _connect(db_path)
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


# ==============================================================================
# 2. Distressed Operating Cost Detection (Existing Endpoint Support)
# ==============================================================================
def distressed_cost_branches(db_path: Path, threshold: float = 0.35) -> dict:
    """
    Identify branches whose operating-cost-to-revenue ratio meets or exceeds `threshold`.
    Uses aggregated branch HR metrics (preserving individual employee PII privacy).
    """
    conn = _connect(db_path)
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


# ==============================================================================
# 3. PCA (Eigenvalues/Eigenvectors) & Unsupervised K-Means Clustering (Lec 6, 7, 9)
# ==============================================================================
def _numpy_pca_and_kmeans(X: np.ndarray, k: int, seed: int = 42):
    """
    Pure-NumPy fallback computing Z-score standardization, covariance matrix,
    eigenvalues/eigenvectors (via eigh), 2D PCA projection, and K-Means clustering.
    """
    means = X.mean(axis=0)
    stds = X.std(axis=0)
    stds[stds == 0] = 1.0
    X_std = (X - means) / stds

    cov_matrix = np.cov(X_std, rowvar=False)
    eig_vals, eig_vecs = np.linalg.eigh(cov_matrix)
    order = np.argsort(eig_vals)[::-1]
    eig_vals = np.maximum(eig_vals[order], 0.0)
    eig_vecs = eig_vecs[:, order]

    # Fix sign deterministically for reproducible plots
    for j in range(eig_vecs.shape[1]):
        if eig_vecs[np.argmax(np.abs(eig_vecs[:, j])), j] < 0:
            eig_vecs[:, j] *= -1

    coords_2d = X_std @ eig_vecs[:, :2]
    total_var = float(eig_vals.sum()) if eig_vals.sum() > 0 else 1.0
    var_ratios = eig_vals / total_var

    # K-Means++ style deterministic initialization in standardized feature space
    rng = np.random.default_rng(seed)
    n = X_std.shape[0]
    k = max(2, min(k, n))
    idx = [int(rng.integers(0, n))]
    for _ in range(1, k):
        dists = np.min([np.sum((X_std - X_std[c]) ** 2, axis=1) for c in idx], axis=0)
        probs = dists / dists.sum() if dists.sum() > 0 else np.ones(n) / n
        idx.append(int(rng.choice(n, p=probs)))
    centroids = X_std[idx].copy()

    labels = np.zeros(n, dtype=int)
    for _ in range(100):
        dists = np.stack([np.sum((X_std - c) ** 2, axis=1) for c in centroids], axis=1)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(labels, new_labels):
            break
        labels = new_labels
        for c_id in range(k):
            mask = labels == c_id
            if np.any(mask):
                centroids[c_id] = X_std[mask].mean(axis=0)

    return coords_2d, eig_vals, var_ratios, eig_vecs[:, :2], labels


def product_pca_clustering(
    db_path: Path,
    k: int = 3,
    branch: str = None,
    region: str = None,
) -> dict:
    """
    Perform 6-dimensional feature extraction per product, apply PCA to reduce to 2D
    (PC1, PC2), extract Eigenvalues & Explained Variance for the Scree Plot, and apply
    Unsupervised K-Means clustering (no predefined labels) to segment product behavior.
    """
    k = max(2, min(int(k), 5))
    conn = _connect(db_path)
    try:
        clauses = []
        params = []
        if branch:
            clauses.append("LOWER(b.branch_name) = LOWER(?)")
            params.append(branch.strip())
        if region:
            clauses.append("LOWER(r.region_name) = LOWER(?)")
            params.append(region.strip())

        join_filter = (" AND " + " AND ".join(clauses)) if clauses else ""

        sql = f"""
            SELECT
                p.product_id,
                p.sku,
                p.product_name,
                p.category,
                p.unit_price_usd,
                p.unit_cost_usd,
                ROUND(((p.unit_price_usd - p.unit_cost_usd) / NULLIF(p.unit_price_usd, 0)) * 100, 2) AS margin_pct,
                COALESCE(SUM(s.quantity), 0) AS total_units,
                ROUND(COALESCE(SUM(s.total_amount_usd), 0), 2) AS total_revenue_usd,
                ROUND(COALESCE(SUM(s.profit_usd), 0), 2) AS total_profit_usd,
                ROUND(COALESCE(AVG(s.quantity), 0), 2) AS avg_order_qty
            FROM products p
            LEFT JOIN sales s ON p.product_id = s.product_id
            LEFT JOIN branches b ON s.branch_id = b.branch_id
            LEFT JOIN regions r ON b.region_id = r.region_id
            WHERE 1=1 {join_filter}
            GROUP BY p.product_id, p.sku, p.product_name, p.category, p.unit_price_usd, p.unit_cost_usd
            ORDER BY p.sku ASC
        """
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        if len(rows) < 2:
            return {"error": "Not enough product records for PCA", "points": [], "scree": []}

        feature_names = [
            "unit_price_usd",
            "margin_pct",
            "total_units",
            "total_revenue_usd",
            "total_profit_usd",
            "avg_order_qty",
        ]
        X = np.array([[float(r[f] or 0.0) for f in feature_names] for r in rows], dtype=float)

        if HAS_SKLEARN:
            scaler = StandardScaler()
            X_std = scaler.fit_transform(X)
            pca = PCA(n_components=min(len(feature_names), len(rows)), random_state=42)
            coords_all = pca.fit_transform(X_std)
            coords_2d = coords_all[:, :2]
            eig_vals = pca.explained_variance_
            var_ratios = pca.explained_variance_ratio_
            loadings = pca.components_[:2].T
            km = KMeans(n_clusters=min(k, len(rows)), n_init=10, random_state=42)
            labels = km.fit_predict(X_std)
        else:
            coords_2d, eig_vals, var_ratios, loadings, labels = _numpy_pca_and_kmeans(X, k)

        # Assign human-readable business persona names to discovered unsupervised clusters
        cluster_stats = {}
        for idx, cid in enumerate(labels):
            cid = int(cid)
            cluster_stats.setdefault(cid, []).append(rows[idx])

        cluster_names = {}
        for cid, members in cluster_stats.items():
            avg_margin = sum(m["margin_pct"] for m in members) / len(members)
            avg_rev = sum(m["total_revenue_usd"] for m in members) / len(members)
            if avg_margin >= 70.0:
                cluster_names[cid] = f"Cluster {cid + 1}: High-Margin Software/License Stars"
            elif avg_rev >= 1_500_000:
                cluster_names[cid] = f"Cluster {cid + 1}: High-Revenue Enterprise Anchors"
            else:
                cluster_names[cid] = f"Cluster {cid + 1}: Growth / Niche Volume Products"

        points = []
        for idx, r in enumerate(rows):
            cid = int(labels[idx])
            points.append({
                "sku": r["sku"],
                "product_name": r["product_name"],
                "category": r["category"],
                "pc1": round(float(coords_2d[idx, 0]), 4),
                "pc2": round(float(coords_2d[idx, 1]), 4),
                "cluster_id": cid,
                "cluster_label": cluster_names[cid],
                "unit_price_usd": r["unit_price_usd"],
                "margin_pct": r["margin_pct"],
                "total_units": r["total_units"],
                "total_revenue_usd": r["total_revenue_usd"],
                "total_profit_usd": r["total_profit_usd"],
            })

        scree = []
        cum_pct = 0.0
        for i in range(len(eig_vals)):
            exp_pct = round(float(var_ratios[i]) * 100, 2)
            cum_pct = round(min(100.0, cum_pct + exp_pct), 2)
            scree.append({
                "component": f"PC{i + 1}",
                "eigenvalue": round(float(eig_vals[i]), 4),
                "explained_variance_pct": exp_pct,
                "cumulative_variance_pct": cum_pct,
            })

        feature_loadings = [
            {
                "feature": fname,
                "pc1_loading": round(float(loadings[i, 0]), 4),
                "pc2_loading": round(float(loadings[i, 1]), 4),
            }
            for i, fname in enumerate(feature_names)
        ]

        return {
            "k": k,
            "pc1_variance_pct": scree[0]["explained_variance_pct"] if len(scree) > 0 else 0.0,
            "pc2_variance_pct": scree[1]["explained_variance_pct"] if len(scree) > 1 else 0.0,
            "total_2d_variance_pct": scree[1]["cumulative_variance_pct"] if len(scree) > 1 else 0.0,
            "points": points,
            "scree": scree,
            "feature_loadings": feature_loadings,
        }
    finally:
        conn.close()


# ==============================================================================
# 4. Automated Executive Storytelling Insights (Lec 8 & Course Aims 5, 7)
# ==============================================================================
def executive_narrative_insights(
    db_path: Path,
    branch: str = None,
    region: str = None,
    category: str = None,
    quarter: str = None,
) -> dict:
    """
    Generate plain-English executive narrative insights summarizing top performers,
    profitability drivers, seasonal spikes, and operational risk alerts.
    """
    conn = _connect(db_path)
    try:
        clauses = []
        params = []
        if branch:
            clauses.append("LOWER(b.branch_name) = LOWER(?)")
            params.append(branch.strip())
        if region:
            clauses.append("LOWER(r.region_name) = LOWER(?)")
            params.append(region.strip())
        if category:
            clauses.append("LOWER(p.category) = LOWER(?)")
            params.append(category.strip())
        if quarter:
            q_months = {"Q1": ("01", "03"), "Q2": ("04", "06"), "Q3": ("07", "09"), "Q4": ("10", "12")}
            q = quarter.strip().upper()
            if q in q_months:
                clauses.append("strftime('%m', s.sale_date) BETWEEN ? AND ?")
                params.extend(q_months[q])

        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""

        # Top branch under active filters
        top_branch = conn.execute(f"""
            SELECT b.branch_name, r.region_name,
                   ROUND(SUM(s.total_amount_usd), 2) AS rev,
                   ROUND(SUM(s.profit_usd), 2) AS prof
            FROM sales s
            JOIN branches b ON s.branch_id = b.branch_id
            JOIN regions r ON b.region_id = r.region_id
            JOIN products p ON s.product_id = p.product_id
            {where_sql}
            GROUP BY b.branch_id
            ORDER BY rev DESC LIMIT 1
        """, params).fetchone()

        # Top profit-generating product under active filters
        top_prod = conn.execute(f"""
            SELECT p.product_name, p.category,
                   ROUND(SUM(s.profit_usd), 2) AS prof,
                   ROUND(AVG((p.unit_price_usd - p.unit_cost_usd) / p.unit_price_usd * 100), 1) AS margin
            FROM sales s
            JOIN branches b ON s.branch_id = b.branch_id
            JOIN regions r ON b.region_id = r.region_id
            JOIN products p ON s.product_id = p.product_id
            {where_sql}
            GROUP BY p.product_id
            ORDER BY prof DESC LIMIT 1
        """, params).fetchone()

        # Overall totals
        totals = conn.execute(f"""
            SELECT ROUND(COALESCE(SUM(s.total_amount_usd), 0), 2) AS rev,
                   ROUND(COALESCE(SUM(s.profit_usd), 0), 2) AS prof,
                   COUNT(s.sale_id) AS orders
            FROM sales s
            JOIN branches b ON s.branch_id = b.branch_id
            JOIN regions r ON b.region_id = r.region_id
            JOIN products p ON s.product_id = p.product_id
            {where_sql}
        """, params).fetchone()

        distressed = distressed_cost_branches(db_path, threshold=0.35)
        insights = []

        if totals and totals["orders"] > 0:
            margin_pct = round((totals["prof"] / totals["rev"]) * 100, 1) if totals["rev"] > 0 else 0.0
            insights.append({
                "type": "summary",
                "title": "Global Margin Health",
                "text": f"Across {totals['orders']:,} filtered transactions, NovaTech generated ${totals['rev']:,.2f} in revenue and ${totals['prof']:,.2f} in net profit ({margin_pct}% blended margin)."
            })

        if top_branch:
            insights.append({
                "type": "leader",
                "title": "Regional Revenue Anchor",
                "text": f"{top_branch['branch_name']} ({top_branch['region_name']}) leads performance with ${top_branch['rev']:,.2f} in revenue and ${top_branch['prof']:,.2f} in net profit."
            })

        if top_prod:
            insights.append({
                "type": "product",
                "title": "Top Profit Driver",
                "text": f"{top_prod['product_name']} ({top_prod['category']}) is the #1 net profit contributor (${top_prod['prof']:,.2f} profit at a {top_prod['margin']}% unit margin)."
            })

        if distressed["distressed_count"] > 0:
            names = ", ".join(b["branch_name"] for b in distressed["distressed_branches"])
            worst = distressed["distressed_branches"][0]
            insights.append({
                "type": "alert",
                "title": "Operating Cost Alert",
                "text": f"{names} exceeded the 35% operating-cost-to-revenue threshold (ratio: {worst['operating_cost_to_revenue_ratio']*100:.1f}%), requiring cost restructuring."
            })

        return {"count": len(insights), "insights": insights}
    finally:
        conn.close()
