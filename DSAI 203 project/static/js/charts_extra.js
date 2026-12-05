(function () {
  "use strict";

  const core = window.dashboardCore;
  const clusterColors = ["#0D9488", "#1E3A5F", "#D97706", "#7C3AED"];
  let pcaRequestId = 0;
  let hrRequestId = 0;

  function showMessage(containerId, message) {
    core.disposeChart(containerId);
    const container = document.getElementById(containerId);
    container.replaceChildren();
    const label = document.createElement("p");
    label.className = "empty-message m-3";
    label.textContent = message;
    container.appendChild(label);
  }

  function currentRegionBranchParams() {
    const params = new URLSearchParams();
    const region = document.getElementById("regionFilter").value;
    const branch = document.getElementById("branchFilter").value;
    if (region) params.set("region", region);
    if (branch) params.set("branch", branch);
    return params;
  }

  function renderPcaCharts(data) {
    const colors = clusterColors.map(function (color) { return am5.color(color); });
    const subtitle = document.getElementById("pcaSubtitle");
    subtitle.textContent = "PC1 " + Number(data.pc1_variance_pct || 0).toFixed(2) +
      "% / PC2 " + Number(data.pc2_variance_pct || 0).toFixed(2) + "%";
    document.getElementById("screeSubtitle").textContent =
      "PC1 + PC2: " + Number(data.total_2d_variance_pct || 0).toFixed(2) + "%";

    core.createChart("pcaScatter", function (root) {
      const chart = root.container.children.push(am5xy.XYChart.new(root, {
        panX: true,
        panY: true,
        wheelX: "panX",
        wheelY: "zoomX",
        pinchZoomX: true,
        paddingLeft: 8,
        paddingRight: 12
      }));
      const xAxis = chart.xAxes.push(am5xy.ValueAxis.new(root, {
        renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 45 })
      }));
      const yAxis = chart.yAxes.push(am5xy.ValueAxis.new(root, {
        renderer: am5xy.AxisRendererY.new(root, {})
      }));
      const points = data.points || [];
      const clusters = new Map();
      points.forEach(function (point) {
        const key = Number(point.cluster_id) || 0;
        if (!clusters.has(key)) clusters.set(key, []);
        clusters.get(key).push(point);
      });

      Array.from(clusters.entries()).sort(function (a, b) { return a[0] - b[0]; })
        .forEach(function (entry) {
          const clusterId = entry[0];
          const color = colors[clusterId % colors.length];
          const series = chart.series.push(am5xy.LineSeries.new(root, {
            name: "Cluster " + (clusterId + 1),
            xAxis: xAxis,
            yAxis: yAxis,
            valueXField: "pc1",
            valueYField: "pc2",
            stroke: color,
            fill: color
          }));
          series.strokes.template.set("visible", false);
          series.bullets.push(function (bulletRoot) {
            const marker = am5.Circle.new(bulletRoot, {
              radius: 7,
              fill: color,
              fillOpacity: 0.88,
              stroke: am5.color("#FFFFFF"),
              strokeWidth: 1.5,
              tooltipText: "[bold]{product_name}[/]\nSKU: {sku}\nCategory: {category}\n{cluster_label}\nRevenue: {total_revenue_usd.formatNumber('$#,###')}\nMargin: {margin_pct}%"
            });
            return am5.Bullet.new(bulletRoot, { sprite: marker });
          });
          series.data.setAll(entry[1]);
        });
      chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "zoomXY" }));
      const legend = chart.children.push(am5.Legend.new(root, {
        centerX: am5.p50,
        x: am5.p50,
        marginTop: 4
      }));
      legend.data.setAll(chart.series.values);
    });

    core.createChart("pcaScree", function (root) {
      const chart = root.container.children.push(am5xy.XYChart.new(root, {
        panX: false,
        panY: false,
        paddingLeft: 8,
        paddingRight: 12
      }));
      const xAxis = chart.xAxes.push(am5xy.CategoryAxis.new(root, {
        categoryField: "component",
        renderer: am5xy.AxisRendererX.new(root, { minGridDistance: 28 })
      }));
      const yAxis = chart.yAxes.push(am5xy.ValueAxis.new(root, {
        min: 0,
        max: 100,
        strictMinMax: true,
        renderer: am5xy.AxisRendererY.new(root, {})
      }));
      const scree = data.scree || [];
      xAxis.data.setAll(scree);
      const bars = chart.series.push(am5xy.ColumnSeries.new(root, {
        name: "Explained variance",
        xAxis: xAxis,
        yAxis: yAxis,
        categoryXField: "component",
        valueYField: "explained_variance_pct",
        fill: am5.color("#1E3A5F"),
        stroke: am5.color("#1E3A5F"),
        tooltip: am5.Tooltip.new(root, {
          labelText: "{name}: {valueY.formatNumber('0.00')}%"
        })
      }));
      bars.columns.template.setAll({ width: am5.percent(50), cornerRadiusTL: 3, cornerRadiusTR: 3 });
      bars.data.setAll(scree);

      const cumulative = chart.series.push(am5xy.LineSeries.new(root, {
        name: "Cumulative variance",
        xAxis: xAxis,
        yAxis: yAxis,
        categoryXField: "component",
        valueYField: "cumulative_variance_pct",
        stroke: am5.color("#D97706"),
        fill: am5.color("#D97706"),
        tooltip: am5.Tooltip.new(root, {
          labelText: "{name}: {valueY.formatNumber('0.00')}%"
        })
      }));
      cumulative.strokes.template.setAll({ strokeWidth: 2.5 });
      cumulative.bullets.push(function (bulletRoot) {
        return am5.Bullet.new(bulletRoot, {
          sprite: am5.Circle.new(bulletRoot, {
            radius: 4,
            fill: am5.color("#D97706"),
            stroke: am5.color("#FFFFFF"),
            strokeWidth: 1
          })
        });
      });
      cumulative.data.setAll(scree);
      const legend = chart.children.push(am5.Legend.new(root, {
        centerX: am5.p50,
        x: am5.p50,
        marginTop: 5
      }));
      legend.data.setAll(chart.series.values);
    });
  }

  async function refreshPca() {
    const requestId = ++pcaRequestId;
    const params = currentRegionBranchParams();
    params.set("k", document.getElementById("clusterCount").value);
    try {
      const data = await core.fetchJson("/api/analytics/pca-clusters?" + params.toString());
      if (requestId !== pcaRequestId || !document.getElementById("showPca").checked) return;
      if (data.error) {
        showMessage("pcaScatter", data.error);
        showMessage("pcaScree", "Not enough data to calculate explained variance.");
        return;
      }
      renderPcaCharts(data);
    } catch (error) {
      if (requestId === pcaRequestId) {
        showMessage("pcaScatter", "PCA data could not be loaded: " + error.message);
        showMessage("pcaScree", "PCA data could not be loaded.");
      }
    }
  }

  function buildTreemapData(rows) {
    const regions = new Map();
    rows.forEach(function (row) {
      const regionName = row.region_name || "Other";
      const branchName = row.branch_name || "Other";
      const categoryName = row.category || "Other";
      const revenue = Number(row.total_amount_usd) || 0;
      if (!regions.has(regionName)) regions.set(regionName, new Map());
      const branches = regions.get(regionName);
      if (!branches.has(branchName)) branches.set(branchName, new Map());
      const categories = branches.get(branchName);
      categories.set(categoryName, (categories.get(categoryName) || 0) + revenue);
    });

    const children = Array.from(regions.entries()).map(function (regionEntry) {
      const branchChildren = Array.from(regionEntry[1].entries()).map(function (branchEntry) {
        const categoryChildren = Array.from(branchEntry[1].entries()).map(function (categoryEntry) {
          return { name: categoryEntry[0], value: categoryEntry[1] };
        });
        return {
          name: branchEntry[0],
          value: categoryChildren.reduce(function (sum, category) { return sum + category.value; }, 0),
          children: categoryChildren
        };
      });
      return {
        name: regionEntry[0],
        value: branchChildren.reduce(function (sum, branch) { return sum + branch.value; }, 0),
        children: branchChildren
      };
    });
    return [{
      name: "Enterprise",
      value: children.reduce(function (sum, region) { return sum + region.value; }, 0),
      children: children
    }];
  }

  function renderTreemap(rows) {
    core.createChart("revenueTreemap", function (root) {
      const series = root.container.children.push(am5hierarchy.Treemap.new(root, {
        singleBranchOnly: false,
        downDepth: 1,
        upDepth: 0,
        initialDepth: 1,
        valueField: "value",
        categoryField: "name",
        childDataField: "children",
        nodePaddingOuter: 3,
        nodePaddingInner: 2
      }));
      series.set("colors", am5.ColorSet.new(root, {
        colors: [
          am5.color("#1E3A5F"),
          am5.color("#0D9488"),
          am5.color("#D97706"),
          am5.color("#DC2626"),
          am5.color("#7C3AED"),
          am5.color("#E2E8F0")
        ]
      }));
      series.rectangles.template.setAll({
        stroke: am5.color("#FFFFFF"),
        strokeWidth: 2,
        tooltipText: "[bold]{name}[/]\nRevenue: {value.formatNumber('$#,###')}"
      });
      series.labels.template.setAll({
        text: "{name}",
        fontSize: 12,
        oversizedBehavior: "truncate"
      });
      series.data.setAll(buildTreemapData(rows));
    });
  }

  function renderHrChart(hrRows, branchRows, distressData) {
    const hrByBranch = new Map();
    hrRows.forEach(function (row) {
      if (!hrByBranch.has(row.branch_name)) {
        hrByBranch.set(row.branch_name, { operating_cost_usd: 0, latest_period: "", headcount: 0 });
      }
      const item = hrByBranch.get(row.branch_name);
      item.operating_cost_usd += Number(row.operating_cost_usd) || 0;
      if (!item.latest_period || row.period > item.latest_period) {
        item.latest_period = row.period;
        item.headcount = Number(row.headcount) || 0;
      }
    });
    const distressByBranch = new Map();
    (distressData.all_branches || []).forEach(function (row) {
      distressByBranch.set(row.branch_name, row);
    });
    const data = branchRows.map(function (branch) {
      const hr = hrByBranch.get(branch.branch_name);
      if (!hr) return null;
      const distress = distressByBranch.get(branch.branch_name);
      const isDistressed = distress ? Boolean(distress.is_distressed) :
        (Number(branch.revenue_usd) > 0 && hr.operating_cost_usd / Number(branch.revenue_usd) >= 0.35);
      return {
        branch_name: branch.branch_name,
        region_name: branch.region_name,
        headcount: hr.headcount,
        profit_usd: Number(branch.profit_usd) || 0,
        operating_cost_usd: distress ? Number(distress.total_operating_cost_usd) : hr.operating_cost_usd,
        ratio: distress ? Number(distress.operating_cost_to_revenue_ratio) : 0,
        color: isDistressed ? "#DC2626" : "#0D9488",
        status: isDistressed ? "Cost ratio at or above 35%" : "Within cost threshold"
      };
    }).filter(Boolean);

    const maxCost = Math.max(1, ...data.map(function (item) { return item.operating_cost_usd; }));
    data.forEach(function (item) {
      item.radius = 8 + Math.sqrt(item.operating_cost_usd / maxCost) * 22;
    });

    core.createChart("hrEfficiency", function (root) {
      const chart = root.container.children.push(am5xy.XYChart.new(root, {
        panX: true,
        panY: true,
        wheelX: "panX",
        wheelY: "zoomX",
        paddingLeft: 8,
        paddingRight: 12
      }));
      const xAxis = chart.xAxes.push(am5xy.ValueAxis.new(root, {
        min: 0,
        extraMax: 0.1,
        renderer: am5xy.AxisRendererX.new(root, {})
      }));
      const yAxis = chart.yAxes.push(am5xy.ValueAxis.new(root, {
        min: 0,
        extraMax: 0.12,
        renderer: am5xy.AxisRendererY.new(root, {})
      }));
      yAxis.get("renderer").labels.template.adapters.add("text", function (text, target) {
        const value = target.dataItem ? target.dataItem.get("value") : 0;
        return value >= 1000000 ? "$" + (value / 1000000).toFixed(1) + "M" :
          value >= 1000 ? "$" + (value / 1000).toFixed(0) + "k" : "$" + value;
      });
      const series = chart.series.push(am5xy.LineSeries.new(root, {
        name: "Branches",
        xAxis: xAxis,
        yAxis: yAxis,
        valueXField: "headcount",
        valueYField: "profit_usd",
        strokeOpacity: 0,
        fillOpacity: 0
      }));
      series.strokes.template.set("visible", false);
      series.bullets.push(function (bulletRoot, bulletSeries, dataItem) {
        const point = dataItem.dataContext;
        const marker = am5.Circle.new(bulletRoot, {
          radius: point.radius,
          fill: am5.color(point.color),
          fillOpacity: 0.82,
          stroke: am5.color("#FFFFFF"),
          strokeWidth: 2,
          tooltipText: "[bold]{branch_name} ({region_name})[/]\nHeadcount: {headcount}\nProfit: {profit_usd.formatNumber('$#,###')}\nOperating cost: {operating_cost_usd.formatNumber('$#,###')}\nCost ratio: {ratio.formatNumber('0.0')}%\n{status}"
        });
        return am5.Bullet.new(bulletRoot, { sprite: marker });
      });
      series.data.setAll(data);
      chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "zoomXY" }));
      const legend = chart.children.push(am5.Legend.new(root, {
        centerX: am5.p50,
        x: am5.p50,
        marginTop: 4
      }));
      legend.data.setAll([{
        name: "Within threshold",
        fill: am5.color("#0D9488"),
        stroke: am5.color("#0D9488")
      }, {
        name: "Cost ratio at or above 35%",
        fill: am5.color("#DC2626"),
        stroke: am5.color("#DC2626")
      }]);
    });
  }

  async function refreshHr() {
    const requestId = ++hrRequestId;
    const filterParams = core.filterParams(true);
    const branch = filterParams.get("branch");
    const hrParams = new URLSearchParams();
    if (branch) hrParams.set("branch", branch);
    const hrUrl = "/api/hr/branch-costs" + (hrParams.toString() ? "?" + hrParams.toString() : "");
    const branchUrl = "/api/sales/by-branch" + (filterParams.toString() ? "?" + filterParams.toString() : "");
    try {
      const results = await Promise.all([
        core.fetchJson(hrUrl),
        core.fetchJson(branchUrl),
        core.fetchJson("/api/analytics/distressed-branches?cost_ratio_threshold=0.35")
      ]);
      if (requestId !== hrRequestId || !document.getElementById("showHr").checked) return;
      const region = document.getElementById("regionFilter").value;
      const branchRows = results[1].filter(function (row) {
        return !region || row.region_name === region;
      });
      renderHrChart(results[0], branchRows, results[2]);
    } catch (error) {
      if (requestId === hrRequestId) showMessage("hrEfficiency", "HR metrics could not be loaded: " + error.message);
    }
  }

  function closePanel(panelId, chartIds) {
    document.getElementById(panelId).hidden = true;
    chartIds.forEach(function (id) {
      const node = document.getElementById(id);
      core.disposeChart(id);
      if (node) node.replaceChildren();
    });
  }

  function setupControls() {
    const showPca = document.getElementById("showPca");
    const showTreemap = document.getElementById("showTreemap");
    const showHr = document.getElementById("showHr");

    showPca.addEventListener("change", function () {
      document.getElementById("pcaPanel").hidden = !showPca.checked;
      if (showPca.checked) refreshPca();
      else {
        pcaRequestId += 1;
        closePanel("pcaPanel", ["pcaScatter", "pcaScree"]);
      }
    });
    document.getElementById("clusterCount").addEventListener("change", function () {
      if (showPca.checked) refreshPca();
    });

    showTreemap.addEventListener("change", function () {
      document.getElementById("treemapPanel").hidden = !showTreemap.checked;
      if (showTreemap.checked && coreData) renderTreemap(coreData.sales);
      else if (!showTreemap.checked) closePanel("treemapPanel", ["revenueTreemap"]);
    });
    showHr.addEventListener("change", function () {
      document.getElementById("hrPanel").hidden = !showHr.checked;
      if (showHr.checked) refreshHr();
      else {
        hrRequestId += 1;
        closePanel("hrPanel", ["hrEfficiency"]);
      }
    });
  }

  let coreData = null;
  window.dashboardExtra = {
    refresh: function (data) {
      coreData = data;
      if (document.getElementById("showPca").checked) refreshPca();
      if (document.getElementById("showTreemap").checked) renderTreemap(data.sales);
      if (document.getElementById("showHr").checked) refreshHr();
    }
  };

  document.addEventListener("DOMContentLoaded", setupControls);
})();
