const state = {
  csvText: "",
  chartInstance: null,
};

const els = {
  connectionBadge: document.getElementById("connection-badge"),
  budgetBadge: document.getElementById("budget-badge"),
  form: document.getElementById("analyze-form"),
  csvFile: document.getElementById("csv-file"),
  csvMeta: document.getElementById("csv-meta"),
  loadSampleBtn: document.getElementById("load-sample-btn"),
  toggleCsvBtn: document.getElementById("toggle-csv-btn"),
  csvEditorWrap: document.getElementById("csv-editor-wrap"),
  csvEditor: document.getElementById("csv-editor"),
  questionInput: document.getElementById("question-input"),
  searchCheckbox: document.getElementById("search-checkbox"),
  submitBtn: document.getElementById("submit-btn"),
  errorBanner: document.getElementById("error-banner"),
  resultsSection: document.getElementById("results-section"),
  findingCard: document.getElementById("finding-card"),
  resultTitle: document.getElementById("result-title"),
  executionModePill: document.getElementById("execution-mode-pill"),
  findingText: document.getElementById("finding-text"),
  ruleUsedText: document.getElementById("rule-used-text"),
  salesChartCanvas: document.getElementById("sales-chart"),
  svgFallback: document.getElementById("svg-chart-fallback"),
  resultsThead: document.getElementById("results-thead"),
  resultsTbody: document.getElementById("results-tbody"),
  tableEmpty: document.getElementById("table-empty"),
  ragSourcesList: document.getElementById("rag-sources-list"),
  marketStatus: document.getElementById("market-status"),
  marketResults: document.getElementById("market-results"),
};

function updateCsvMeta(filename, text) {
  const lines = text.trim().split(/\r?\n/).filter(Boolean);
  const rowCount = Math.max(0, lines.length - 1);
  els.csvMeta.textContent = `Loaded: ${filename} (${rowCount} data rows)`;
}

async function loadStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    if (data.langflow_configured) {
      els.connectionBadge.textContent = "Langflow Connected";
      els.connectionBadge.className = "badge badge-ok";
    } else {
      els.connectionBadge.textContent = "Local Demo Mode (Set .env for Langflow)";
      els.connectionBadge.className = "badge badge-warn";
    }
  } catch {
    els.connectionBadge.textContent = "Backend Offline";
    els.connectionBadge.className = "badge badge-warn";
  }
}

async function loadSampleCsv() {
  const res = await fetch("/api/sample-csv");
  const data = await res.json();
  state.csvText = data.csv_text;
  els.csvEditor.value = data.csv_text;
  els.csvFile.value = "";
  updateCsvMeta(data.filename, data.csv_text);
}

function formatCellValue(key, value) {
  if (typeof value !== "number") return String(value ?? "");
  if (key.includes("pct")) return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
  if (key.includes("change")) {
    const sign = value > 0 ? "+" : value < 0 ? "-" : "";
    return `${sign}$${Math.abs(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }
  return `$${value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function renderTable(columns, rows) {
  els.resultsThead.innerHTML = "";
  els.resultsTbody.innerHTML = "";

  if (!columns.length || !rows.length) {
    els.tableEmpty.classList.remove("hidden");
    return;
  }
  els.tableEmpty.classList.add("hidden");

  const headerRow = document.createElement("tr");
  for (const col of columns) {
    const th = document.createElement("th");
    th.textContent = col.label;
    headerRow.appendChild(th);
  }
  els.resultsThead.appendChild(headerRow);

  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const col of columns) {
      const td = document.createElement("td");
      const val = row[col.key];
      td.textContent = formatCellValue(col.key, val);
      if (typeof val === "number" && (col.key.includes("change") || col.key.includes("pct"))) {
        if (val < 0) td.className = "num-neg";
        else if (val > 0) td.className = "num-pos";
      }
      tr.appendChild(td);
    }
    els.resultsTbody.appendChild(tr);
  }
}

function renderSvgFallbackChart(chartData) {
  const labels = chartData.labels || [];
  const datasets = chartData.datasets || [];
  if (!labels.length || !datasets.length) {
    els.svgFallback.innerHTML = '<p class="muted">No chart data available for this request.</p>';
    return;
  }

  const allVals = datasets.flatMap((d) => d.data);
  const maxVal = Math.max(100, ...allVals);
  const colors = ["#1d5fd6", "#0ea5e9"];
  const width = 460;
  const height = 240;
  const padLeft = 48;
  const padBottom = 38;
  const plotW = width - padLeft - 16;
  const plotH = height - padBottom - 20;

  let bars = "";
  const groupW = plotW / labels.length;
  labels.forEach((label, i) => {
    const barW = Math.max(10, (groupW - 14) / datasets.length);
    datasets.forEach((ds, j) => {
      const val = Number(ds.data[i] || 0);
      const h = (val / maxVal) * plotH;
      const x = padLeft + i * groupW + 7 + j * barW;
      const y = 20 + plotH - h;
      bars += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${(barW - 2).toFixed(1)}" height="${h.toFixed(1)}" fill="${colors[j % colors.length]}" rx="3" />`;
    });
    const lx = padLeft + i * groupW + groupW / 2;
    bars += `<text x="${lx.toFixed(1)}" y="${height - 14}" text-anchor="middle" font-size="10" fill="#475569">${label}</text>`;
  });

  els.svgFallback.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" width="100%" height="250" role="img" aria-label="Sales Chart">
      <line x1="${padLeft}" y1="20" x2="${padLeft}" y2="${20 + plotH}" stroke="#cbd5e1" />
      <line x1="${padLeft}" y1="${20 + plotH}" x2="${width - 16}" y2="${20 + plotH}" stroke="#cbd5e1" />
      <text x="${padLeft - 6}" y="26" text-anchor="end" font-size="10" fill="#64748b">$${Math.round(maxVal)}</text>
      <text x="${padLeft - 6}" y="${20 + plotH}" text-anchor="end" font-size="10" fill="#64748b">$0</text>
      ${bars}
    </svg>
  `;
}

function renderChart(chartData) {
  if (state.chartInstance) {
    state.chartInstance.destroy();
    state.chartInstance = null;
  }

  const labels = chartData?.labels || [];
  const datasets = chartData?.datasets || [];

  if (typeof window.Chart === "undefined" || !labels.length || !datasets.length) {
    els.salesChartCanvas.classList.add("hidden");
    els.svgFallback.classList.remove("hidden");
    renderSvgFallbackChart(chartData || {});
    return;
  }

  els.svgFallback.classList.add("hidden");
  els.salesChartCanvas.classList.remove("hidden");

  const palette = [
    { bg: "rgba(29, 95, 214, 0.78)", border: "#1d5fd6" },
    { bg: "rgba(14, 165, 233, 0.78)", border: "#0284c7" },
  ];

  state.chartInstance = new window.Chart(els.salesChartCanvas, {
    type: chartData.type === "line" ? "line" : "bar",
    data: {
      labels,
      datasets: datasets.map((ds, idx) => ({
        label: ds.label,
        data: ds.data,
        backgroundColor: palette[idx % palette.length].bg,
        borderColor: palette[idx % palette.length].border,
        borderWidth: 2,
        tension: 0.25,
        fill: false,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          beginAtZero: true,
          ticks: {
            callback: (value) => `$${value}`,
          },
        },
      },
    },
  });
}

function renderRagSources(sources) {
  els.ragSourcesList.innerHTML = "";
  if (!sources || !sources.length) {
    els.ragSourcesList.innerHTML = '<p class="muted">No reference excerpts retrieved.</p>';
    return;
  }

  for (const src of sources) {
    const div = document.createElement("div");
    div.className = "source-item";

    const title = document.createElement("h3");
    title.textContent = src.source_title || src.file_name || "Reference Note";

    const meta = document.createElement("div");
    meta.className = "source-meta";
    meta.textContent = `${src.file_name || "docs"} · Section: ${src.section || "General"}`;

    const excerpt = document.createElement("p");
    excerpt.className = "source-excerpt";
    excerpt.textContent = src.excerpt || "";

    div.append(title, meta, excerpt);
    els.ragSourcesList.appendChild(div);
  }
}

function renderMarketContext(market) {
  els.marketResults.innerHTML = "";
  if (!market || (!market.performed && !market.message)) {
    els.marketStatus.textContent = 'Web search was not requested. Check "Search the web" to retrieve external market context.';
    return;
  }

  els.marketStatus.textContent = market.message || `Query: ${market.query || ""}`;
  for (const item of market.results || []) {
    const div = document.createElement("div");
    div.className = "source-item";

    const title = document.createElement("h3");
    if (item.url) {
      const link = document.createElement("a");
      link.href = item.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = item.title || item.url;
      title.appendChild(link);
    } else {
      title.textContent = item.title || "Market Source";
    }

    const excerpt = document.createElement("p");
    excerpt.className = "source-excerpt";
    excerpt.textContent = item.excerpt || "";

    div.append(title, excerpt);
    els.marketResults.appendChild(div);
  }
}

function renderResult(data) {
  els.resultsSection.classList.remove("hidden");
  els.resultTitle.textContent = data.title || "Analysis Result";
  els.findingText.textContent = data.finding || "";
  els.ruleUsedText.textContent = data.rule_used || "";
  els.findingCard.classList.toggle("is-missing", data.status === "missing_data");

  const mode = data.execution_mode === "langflow" ? "Langflow Agent" : "Local Demo Fallback";
  els.executionModePill.textContent = mode;
  els.executionModePill.className = data.execution_mode === "langflow" ? "badge badge-ok" : "badge badge-warn";

  const budget = data.api_budget || {};
  els.budgetBadge.textContent = `Budget used: ${budget.llm_calls ?? 0} LLM · ${budget.web_searches ?? 0} Search`;

  renderChart(data.chart);
  renderTable(data.columns || [], data.table || []);
  renderRagSources(data.sources || []);
  renderMarketContext(data.market_context);
}

els.csvFile.addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  const text = await file.text();
  state.csvText = text;
  els.csvEditor.value = text;
  updateCsvMeta(file.name, text);
});

els.csvEditor.addEventListener("input", () => {
  state.csvText = els.csvEditor.value;
  updateCsvMeta("edited_sales.csv", state.csvText);
});

els.loadSampleBtn.addEventListener("click", loadSampleCsv);

els.toggleCsvBtn.addEventListener("click", () => {
  els.csvEditorWrap.classList.toggle("hidden");
  els.toggleCsvBtn.textContent = els.csvEditorWrap.classList.contains("hidden") ? "Edit CSV Rows" : "Hide CSV Editor";
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    els.questionInput.value = btn.dataset.q || "";
    els.searchCheckbox.checked = btn.dataset.search === "true";
  });
});

els.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  els.errorBanner.classList.add("hidden");
  els.submitBtn.disabled = true;
  els.submitBtn.textContent = "Running...";

  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: els.questionInput.value.trim(),
        search: els.searchCheckbox.checked,
        csv_text: els.csvEditor.value || state.csvText,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Analysis request failed.");
    }
    renderResult(data);
  } catch (err) {
    els.errorBanner.textContent = err.message || "Unexpected error.";
    els.errorBanner.classList.remove("hidden");
  } finally {
    els.submitBtn.disabled = false;
    els.submitBtn.textContent = "Run Analysis";
  }
});

loadStatus();
loadSampleCsv();
