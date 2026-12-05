# Add these 2 routes to app.py (requires updated analytics.py)

# 11) GET /api/analytics/pca-clusters?k=3&branch=...&region=...
@app.get("/api/analytics/pca-clusters")
def get_pca_clusters():
    k = int(request.args.get("k", 3))
    branch = request.args.get("branch")
    region = request.args.get("region")
    return jsonify(analytics.product_pca_clustering(DB_PATH, k=k, branch=branch, region=region))


# 12) GET /api/analytics/insights?branch=...&region=...&category=...&quarter=...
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
