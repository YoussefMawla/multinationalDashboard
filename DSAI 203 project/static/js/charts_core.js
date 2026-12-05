(function () {
  "use strict";

  const palette = {
    navy: "#1E3A5F",
    teal: "#0D9488",
    amber: "#D97706",
    coral: "#DC2626",
    violet: "#7C3AED",
    slate: "#E2E8F0",
    muted: "#64748B"
  };
  const regionColors = {
    Europe: palette.navy,
    APAC: palette.teal,
    "North America": palette.violet,
    MEA: palette.amber
  };
  const branchLocations = {
    Berlin: { latitude: 52.52, longitude: 13.405, country: "DE", region: "Europe" },
    Singapore: { latitude: 1.3521, longitude: 103.8198, country: "SG", region: "APAC" },
    "New York": { latitude: 40.7128, longitude: -74.006, country: "US", region: "North America" },
    Madrid: { latitude: 40.4168, longitude: -3.7038, country: "ES", region: "Europe" },
    Cairo: { latitude: 30.0444, longitude: 31.2357, country: "EG", region: "MEA" },
    Tokyo: { latitude: 35.6762, longitude: 139.6503, country: "JP", region: "APAC" }
  };
  const annualTargets = {
    Berlin: 4200000,
    Singapore: 2800000,
    "New York": 2300000,
    Tokyo: 1700000,
    Cairo: 1100000,
    Madrid: 950000
  };
  const roots = {};
  const state = { data: null, requestId: 0 };
  const chartColors = {
    navy: am5.color(palette.navy),
    teal: am5.color(palette.teal),
    amber: am5.color(palette.amber),
    coral: am5.color(palette.coral),
    violet: am5.color(palette.violet),
    slate: am5.color(palette.slate),
    muted: am5.color(palette.muted)
  };

  function filterParams(includeDates) {
    const params = new URLSearchParams();
    const filters = {
      region: document.getElementById("regionFilter").value,
      branch: document.getElementById("branchFilter").value,
      category: document.getElementById("categoryFilter").value,
      quarter: document.getElementById("quarterFilter").value
    };
    if (includeDates) {
      filters.start_date = document.getElementById("startDateFilter").value;
      filters.end_date = document.getElementById("endDateFilter").value;
    }
    Object.entries(filters).forEach(function (entry) {
      if (entry[1]) params.set(entry[0], entry[1]);
    });
    return params;
  }

  async function fetchJson(url) {
    const response = await fetch(url, { headers: { Accept: "application/json" } });
    const data = await response.json().catch(function () {
      return null;
    });
    if (!response.ok) {
      const message = data && data.error ? data.error : "Request failed with status " + response.status;
      throw new Error(message);
    }
    if (data === null) throw new Error("The server returned an invalid response.");
    return data;
  }

  function showError(message) {
    const node = document.getElementById("globalError");
    node.textContent = message;
    node.hidden = false;
  }

  function clearError() {
    const node = document.getElementById("globalError");
    node.textContent = "";
    node.hidden = true;
  }

  function formatMoney(value, digits) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: digits === undefined ? 0 : digits,
      minimumFractionDigits: digits === undefined ? 0 : digits
    }).format(Number(value) || 0);
  }

  function makeRoot(containerId) {
    disposeChart(containerId);
    const root = am5.Root.new(containerId);
    root.setThemes([am5themes_Animated.new(root)]);
    roots[containerId] = root;
    return root;
  }

  function disposeChart(containerId) {
    if (roots[containerId]) {
      roots[containerId].dispose();
      delete roots[containerId];
    }
  }

  function createChart(containerId, render) {
    const root = makeRoot(containerId);
    try {
      render(root);
    } catch (error) {
      root.dispose();
      delete roots[containerId];
      throw error;
    }
  }

  function renderKpis(data) {
    const revenue = Number(data.total_revenue_usd) || 0;
    const profit = Number(data.total_profit_usd) || 0;
    document.getElementById("kpiRevenue").textContent = formatMoney(revenue);
    document.getElementById("kpiProfit").textContent = formatMoney(profit);
    document.getElementById("kpiMargin").textContent =
      (revenue > 0 ? (profit / revenue) * 100 : 0).toFixed(1) + "%";
    document.getElementById("kpiOrders").textContent = new Intl.NumberFormat("en-US").format(
      Number(data.total_orders) || 0
    );
  }

  function renderInsights(data) {
    const banner = document.getElementById("insightsBanner");
    banner.replaceChildren();
    if (!data.insights || data.insights.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-message";
      empty.textContent = "No executive insights are available for these filters.";
      banner.appendChild(empty);
      return;
    }

    data.insights.forEach(function (insight) {
      const item = document.createElement("article");
      item.className = "insight-item";
      item.dataset.type = insight.type || "summary";

      const icon = document.createElement("span");
      icon.className = "insight-icon";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = insight.type === "alert" ? "!" : "i";

      const title = document.createElement("strong");
      title.className = "insight-title";
      title.textContent = insight.title || "Executive insight";

      const text = document.createElement("span");
      text.className = "insight-text";
      text.textContent = insight.text || "";

      item.append(icon, title, text);
      banner.appendChild(item);
    });
  }

  function renderMap(rows) {
    createChart("branchMap", function (root) {
      const chart = root.container.children.push(am5map.MapChart.new(root, {
        panX: "translateX",
        panY: "translateY",
        projection: am5map.geoMercator(),
        homeGeoPoint: { longitude: 15, latitude: 23 },
        homeZoomLevel: 1.05
      }));
      const countrySeries = chart.series.push(am5map.MapPolygonSeries.new(root, {
        geoJSON: am5geodata_worldLow
      }));
      const revenueByCountry = {};
      const revenueByBranch = {};
      rows.forEach(function (row) {
        const place = branchLocations[row.branch_name];
        if (!place) return;
        const revenue = Number(row.revenue_usd) || 0;
        revenueByCountry[place.country] = (revenueByCountry[place.country] || 0) + revenue;
        revenueByBranch[row.branch_name] = row;
      });

      countrySeries.data.setAll(Object.entries(revenueByCountry).map(function (entry) {
        return { id: entry[0], value: entry[1] };
      }));
      countrySeries.mapPolygons.template.setAll({
        tooltipText: "{name}",
        interactive: true,
        fill: chartColors.slate,
        stroke: am5.color("#FFFFFF"),
        strokeWidth: 0.7
      });
      countrySeries.mapPolygons.template.adapters.add("fill", function (fill, polygon) {
        const item = polygon.dataItem;
        const value = item && item.dataContext ? Number(item.dataContext.value) : 0;
        if (!value) return chartColors.slate;
        if (value >= 3000000) return chartColors.navy;
        if (value >= 1500000) return chartColors.teal;
        if (value >= 800000) return chartColors.violet;
        return chartColors.amber;
      });
      countrySeries.mapPolygons.template.states.create("hover", { fill: chartColors.teal });

      const pointSeries = chart.series.push(am5map.MapPointSeries.new(root, {}));
      pointSeries.bullets.push(function (bulletRoot, series, dataItem) {
        const point = dataItem.dataContext;
        const marker = am5.Circle.new(bulletRoot, {
          radius: point.radius,
          fill: am5.color(point.color),
          fillOpacity: 0.88,
          stroke: am5.color("#FFFFFF"),
          strokeWidth: 2,
          tooltipText: "[bold]{branch_name}[/]\nRevenue: {revenueLabel}\nProfit: {profitLabel}\nUnits: {units_sold}\nClick to filter"
        });
        marker.events.on("click", function () {
          const branch = document.getElementById("branchFilter");
          const region = document.getElementById("regionFilter");
          branch.value = point.branch_name;
          region.value = point.region_name;
          refreshDashboard();
        });
        return am5.Bullet.new(bulletRoot, { sprite: marker });
      });
      const maxRevenue = Math.max(1, ...rows.map(function (row) { return Number(row.revenue_usd) || 0; }));
      pointSeries.data.setAll(rows.reduce(function (points, row) {
        const place = branchLocations[row.branch_name];
        if (!place) return points;
        const revenue = Number(row.revenue_usd) || 0;
        points.push({
          geometry: { type: "Point", coordinates: [place.longitude, place.latitude] },
          branch_name: row.branch_name,
          region_name: row.region_name,
          revenue_usd: revenue,
          profit_usd: Number(row.profit_usd) || 0,
          units_sold: Number(row.units_sold) || 0,
          revenueLabel: formatMoney(revenue),
          profitLabel: formatMoney(row.profit_usd),
          radius: 7 + Math.sqrt(revenue / maxRevenue) * 12,
          color: regionColors[row.region_name] || palette.navy
        });
        return points;
      }, []));
      chart.set("zoomControl", am5map.ZoomControl.new(root, {}));
    });
  }

  function aggregateTrend(rows, granularity) {
    const values = new Map();
    rows.forEach(function (row) {
      const yearMonth = row.year_month || "";
      const parts = yearMonth.split("-");
      if (parts.length !== 2) return;
      const year = parts[0];
      const month = Number(parts[1]);
      if (!Number.isFinite(month) || month < 1 || month > 12) return;
      let label = yearMonth;
      let order = year * 100 + month;
      if (granularity === "quarterly") {
        const quarter = Math.ceil(month / 3);
        label = year + "-Q" + quarter;
        order = year * 10 + quarter;
      } else if (granularity === "yearly") {
        label = year;
        order = Number(year);
      }
      const current = values.get(label) || { period: label, revenue_usd: 0, profit_usd: 0, order: order };
      current.revenue_usd += Number(row.revenue_usd) || 0;
      current.profit_usd += Number(row.profit_usd) || 0;
      values.set(label, current);
    });
    return Array.from(values.values()).sort(function (a, b) { return a.order - b.order; });
  }

  function renderTrend(rows) {
    const granularity = document.querySelector('input[name="timeGranularity"]:checked').value;
    const data = aggregateTrend(rows, granularity);
    createChart("salesTrend", function (root) {
      const chart = root.container.children.push(am5xy.XYChart.new(root, {
        panX: false,
        panY: false,
        wheelX: "none",
        wheelY: "none",
        paddingLeft: 8,
        paddingRight: 12
      }));
      const xRenderer = am5xy.AxisRendererX.new(root, { minGridDistance: 42 });
      xRenderer.labels.template.setAll({
        rotation: -32,
        centerX: am5.p100,
        centerY: am5.p50,
        maxWidth: 75,
        oversizedBehavior: "truncate",
        fontSize: 10
      });
      const xAxis = chart.xAxes.push(am5xy.CategoryAxis.new(root, {
        categoryField: "period",
        renderer: xRenderer
      }));
      xAxis.data.setAll(data);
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

      [
        { name: "Revenue", field: "revenue_usd", color: chartColors.navy },
        { name: "Net Profit", field: "profit_usd", color: chartColors.teal }
      ].forEach(function (config) {
        const series = chart.series.push(am5xy.LineSeries.new(root, {
          name: config.name,
          xAxis: xAxis,
          yAxis: yAxis,
          categoryXField: "period",
          valueYField: config.field,
          stroke: config.color,
          fill: config.color,
          tooltip: am5.Tooltip.new(root, {
            labelText: "[bold]{name}[/]\n{categoryX}: {valueY.formatNumber('$#,###')}"
          })
        }));
        series.strokes.template.setAll({ strokeWidth: 2.5 });
        series.bullets.push(function (bulletRoot) {
          return am5.Bullet.new(bulletRoot, {
            sprite: am5.Circle.new(bulletRoot, {
              radius: 3.5,
              fill: config.color,
              stroke: am5.color("#FFFFFF"),
              strokeWidth: 1.5
            })
          });
        });
        series.data.setAll(data);
      });
      const legend = chart.children.push(am5.Legend.new(root, {
        centerX: am5.p50,
        x: am5.p50,
        marginTop: 4
      }));
      legend.data.setAll(chart.series.values);
      chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none" }));
    });
  }

  function buildCategoryData(rows) {
    const categories = ["Hardware", "Software", "Security", "IoT"];
    const branches = new Map();
    rows.forEach(function (row) {
      const branchName = row.branch_name;
      if (!branchName) return;
      if (!branches.has(branchName)) {
        branches.set(branchName, { branch_name: branchName, region_name: row.region_name });
      }
      const record = branches.get(branchName);
      record[row.category] = (record[row.category] || 0) + (Number(row.total_amount_usd) || 0);
    });
    return {
      categories: categories,
      data: Array.from(branches.values()).sort(function (a, b) {
        return a.branch_name.localeCompare(b.branch_name);
      })
    };
  }

  function renderCategoryChart(rows) {
    const grouped = buildCategoryData(rows);
    const stacked = document.querySelector('input[name="categoryMode"]:checked').value === "stacked";
    createChart("categoryRevenue", function (root) {
      const chart = root.container.children.push(am5xy.XYChart.new(root, {
        panX: false,
        panY: false,
        paddingLeft: 8,
        paddingRight: 12
      }));
      const xRenderer = am5xy.AxisRendererX.new(root, { minGridDistance: 25 });
      xRenderer.labels.template.setAll({
        rotation: -18,
        centerY: am5.p50,
        centerX: am5.p100,
        maxWidth: 85,
        oversizedBehavior: "truncate"
      });
      const xAxis = chart.xAxes.push(am5xy.CategoryAxis.new(root, {
        categoryField: "branch_name",
        renderer: xRenderer
      }));
      xAxis.data.setAll(grouped.data);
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
      const categoryColors = [chartColors.navy, chartColors.teal, chartColors.violet, chartColors.amber];
      grouped.categories.forEach(function (category, index) {
        const series = chart.series.push(am5xy.ColumnSeries.new(root, {
          name: category,
          xAxis: xAxis,
          yAxis: yAxis,
          categoryXField: "branch_name",
          valueYField: category,
          stacked: stacked,
          fill: categoryColors[index],
          stroke: categoryColors[index],
          tooltip: am5.Tooltip.new(root, {
            labelText: "{name}: {valueY.formatNumber('$#,###')}"
          })
        }));
        series.columns.template.setAll({ cornerRadiusTL: 3, cornerRadiusTR: 3, width: am5.percent(72) });
        series.data.setAll(grouped.data);
      });
      const legend = chart.children.push(am5.Legend.new(root, {
        centerX: am5.p50,
        x: am5.p50,
        marginTop: 7
      }));
      legend.data.setAll(chart.series.values);
      chart.set("cursor", am5xy.XYCursor.new(root, { behavior: "none" }));
    });
  }

  function renderGauge(branchRows) {
    const selectedBranch = document.getElementById("branchFilter").value;
    const selectedRegion = document.getElementById("regionFilter").value;
    let target = 0;
    if (selectedBranch) {
      target = annualTargets[selectedBranch] || 0;
    } else {
      Object.entries(annualTargets).forEach(function (entry) {
        const location = branchLocations[entry[0]];
        const belongsToRegion = !selectedRegion || location.region === selectedRegion;
        if (belongsToRegion) target += entry[1];
      });
    }
    const actual = branchRows.reduce(function (total, row) {
      return total + (Number(row.revenue_usd) || 0);
    }, 0);
    const attainment = target > 0 ? actual / target * 100 : 0;
    const gaugeValue = Math.min(130, Math.max(0, attainment));
    document.getElementById("targetBranchLabel").textContent =
      selectedBranch || selectedRegion || "All branches";
    document.getElementById("targetGaugeCaption").textContent =
      formatMoney(actual) + " actual / " + formatMoney(target) + " annual target (" + attainment.toFixed(1) + "%)";

    createChart("targetGauge", function (root) {
      const chart = root.container.children.push(am5radar.RadarChart.new(root, {
        startAngle: 180,
        endAngle: 360,
        panX: false,
        panY: false,
        innerRadius: am5.percent(65)
      }));
      const renderer = am5radar.AxisRendererCircular.new(root, {
        innerRadius: -22,
        minGridDistance: 40
      });
      renderer.labels.template.setAll({ radius: 8, fontSize: 10, fill: chartColors.muted });
      renderer.grid.template.setAll({ strokeOpacity: 0.12 });
      const axis = chart.yAxes.push(am5xy.ValueAxis.new(root, {
        min: 0,
        max: 130,
        strictMinMax: true,
        renderer: renderer
      }));
      [
        { start: 0, end: 75, color: chartColors.coral },
        { start: 75, end: 95, color: chartColors.amber },
        { start: 95, end: 130, color: chartColors.teal }
      ].forEach(function (band) {
        const range = axis.makeDataItem({ value: band.start, endValue: band.end });
        axis.createAxisRange(range);
        range.get("axisFill").setAll({ visible: true, fill: band.color, fillOpacity: 0.9 });
        range.get("grid").set("forceHidden", true);
        range.get("tick").set("forceHidden", true);
      });
      const handData = axis.makeDataItem({ value: gaugeValue });
      const hand = am5radar.ClockHand.new(root, {
        pinRadius: 7,
        radius: am5.percent(82),
        innerRadius: am5.percent(35),
        bottomWidth: 10,
        fill: chartColors.navy,
        stroke: chartColors.navy
      });
      handData.set("bullet", am5xy.AxisBullet.new(root, { sprite: hand }));
      axis.createAxisRange(handData);
      handData.set("value", gaugeValue);

      const valueLabel = chart.radarContainer.children.push(am5.Label.new(root, {
        text: attainment.toFixed(1) + "%",
        fontSize: 28,
        fontWeight: "700",
        fill: chartColors.navy,
        centerX: am5.p50,
        centerY: am5.p50,
        x: am5.p50,
        y: am5.percent(72)
      }));
      valueLabel.set("zIndex", 10);
    });
  }

  function refreshExtras(data) {
    if (window.dashboardExtra) window.dashboardExtra.refresh(data);
  }

  async function refreshDashboard() {
    const requestId = ++state.requestId;
    clearError();
    const salesParams = filterParams(true);
    const salesQuery = salesParams.toString();
    const insightQuery = filterParams(false).toString();
    const urls = [
      "/api/kpis/summary" + (salesQuery ? "?" + salesQuery : ""),
      "/api/analytics/insights" + (insightQuery ? "?" + insightQuery : ""),
      "/api/sales/by-branch" + (salesQuery ? "?" + salesQuery : ""),
      "/api/sales/timeseries" + (salesQuery ? "?" + salesQuery : ""),
      "/api/sales?limit=2000" + (salesQuery ? "&" + salesQuery : "")
    ];
    try {
      const results = await Promise.all(urls.map(fetchJson));
      if (requestId !== state.requestId) return;
      const salesData = results[4].data || [];
      state.data = {
        kpis: results[0],
        insights: results[1],
        branches: results[2],
        timeseries: results[3],
        sales: salesData
      };
      renderKpis(state.data.kpis);
      renderInsights(state.data.insights);
      renderMap(state.data.branches);
      renderTrend(state.data.timeseries);
      renderCategoryChart(state.data.sales);
      renderGauge(state.data.branches);
      refreshExtras(state.data);
    } catch (error) {
      if (requestId === state.requestId) showError("Dashboard data could not be loaded: " + error.message);
    }
  }

  function showFormMessage(id, message) {
    const node = document.getElementById(id);
    node.textContent = message;
    node.hidden = false;
  }

  function clearFormMessage(id) {
    const node = document.getElementById(id);
    node.textContent = "";
    node.hidden = true;
  }

  function setButtonBusy(button, busy, busyText, idleText) {
    button.disabled = busy;
    button.textContent = busy ? busyText : idleText;
  }

  function setupForms() {
    const saleForm = document.getElementById("addSaleForm");
    const saleButton = document.getElementById("saveSaleButton");
    saleForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      clearFormMessage("saleFormMessage");
      const formData = new FormData(saleForm);
      const payload = {
        sale_date: formData.get("sale_date"),
        branch_name: formData.get("branch_name"),
        sku: formData.get("sku"),
        quantity: Number(formData.get("quantity"))
      };
      setButtonBusy(saleButton, true, "Saving...", "Save Sale");
      try {
        const response = await fetch("/api/sales", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Sale could not be saved.");
        bootstrap.Modal.getOrCreateInstance(document.getElementById("addSaleModal")).hide();
        saleForm.reset();
        await refreshDashboard();
      } catch (error) {
        showFormMessage("saleFormMessage", error.message);
      } finally {
        setButtonBusy(saleButton, false, "Saving...", "Save Sale");
      }
    });

    const uploadForm = document.getElementById("uploadForm");
    const uploadButton = document.getElementById("uploadFileButton");
    uploadForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      clearFormMessage("uploadFormMessage");
      const fileInput = document.getElementById("excelFile");
      if (!fileInput.files.length) {
        showFormMessage("uploadFormMessage", "Choose an Excel file to upload.");
        return;
      }
      const file = fileInput.files[0];
      if (!/\.(xlsx|xls)$/i.test(file.name)) {
        showFormMessage("uploadFormMessage", "Choose an .xlsx or .xls file.");
        return;
      }
      const payload = new FormData();
      payload.append("file", file);
      setButtonBusy(uploadButton, true, "Uploading...", "Upload File");
      try {
        const response = await fetch("/api/upload-excel", { method: "POST", body: payload });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "The workbook could not be uploaded.");
        bootstrap.Modal.getOrCreateInstance(document.getElementById("uploadModal")).hide();
        uploadForm.reset();
        await refreshDashboard();
      } catch (error) {
        showFormMessage("uploadFormMessage", error.message);
      } finally {
        setButtonBusy(uploadButton, false, "Uploading...", "Upload File");
      }
    });
  }

  function setupControls() {
    ["regionFilter", "branchFilter", "categoryFilter", "quarterFilter", "startDateFilter", "endDateFilter"]
      .forEach(function (id) {
        document.getElementById(id).addEventListener("change", refreshDashboard);
      });
    document.getElementById("resetFilters").addEventListener("click", function () {
      ["regionFilter", "branchFilter", "categoryFilter", "quarterFilter", "startDateFilter", "endDateFilter"]
        .forEach(function (id) { document.getElementById(id).value = ""; });
      refreshDashboard();
    });
    document.querySelectorAll('input[name="timeGranularity"]').forEach(function (input) {
      input.addEventListener("change", function () {
        if (state.data) renderTrend(state.data.timeseries);
      });
    });
    document.querySelectorAll('input[name="categoryMode"]').forEach(function (input) {
      input.addEventListener("change", function () {
        if (state.data) renderCategoryChart(state.data.sales);
      });
    });
  }

  window.dashboardCore = {
    palette: palette,
    annualTargets: annualTargets,
    branchLocations: branchLocations,
    filterParams: filterParams,
    fetchJson: fetchJson,
    formatMoney: formatMoney,
    makeRoot: makeRoot,
    disposeChart: disposeChart,
    createChart: createChart,
    colors: chartColors,
    refreshDashboard: refreshDashboard
  };

  document.addEventListener("DOMContentLoaded", function () {
    setupControls();
    setupForms();
    refreshDashboard();
  });
})();
