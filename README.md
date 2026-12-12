# AI Sales Analysis Workbench (Option 01)

**Author:** Syed Ajlal Ahmed  
A Langflow-powered sales analysis workbench built for **PFTP Artificial Intelligence Final Project (Option 01)**.
It turns a hobby shop CSV export (`ORDERDATE`, `PRODUCTLINE`, `SALES`, `STATUS`) into an interactive chart, results table, short decision finding, RAG-cited rules, and optional national retail market context.

## Architecture & API Budget
`Web Interface (HTML/CSS/JS) -> Flask Backend -> Langflow Agent (RAG + 1 LLM step + Custom Component + <=1 Exa Search) -> Results`

- **At most 1 LLM generation request** per form submission (the model selects the action, period, and optional public search query; the custom component executes deterministic CSV math directly).
- **At most 1 web search** per form submission (only when **Search the web** is enabled).
- **No secrets in git**: `.env` is ignored by `.gitignore`; only `.env.example` is tracked.

## Project Structure
```text
ai-sales-analysis-workbench/
├── backend/
│   ├── app.py                  # Flask server + /api/analyze endpoint
│   ├── langflow_client.py      # Langflow v1 API client (/api/v1/run/<FLOW_ID>)
│   ├── rag.py                  # Reference excerpt retriever with source titles
│   └── sales_tools.py          # CSV validation, comparison, trend, Exa search
├── data/
│   └── sample_sales.csv        # Sample 3-month export with Cancelled/On Hold orders
├── docs/references/
│   ├── metrics_rules.md        # Shipped sales rule & missing metric rules
│   ├── export_format.md        # Required CSV column definitions
│   └── retail_benchmark_notes.md
├── frontend/
│   ├── index.html              # Workbench UI
│   ├── styles.css
│   └── app.js                  # Chart.js + SVG fallback + table + RAG/market panels
├── langflow/
│   ├── custom_component_code.py
│   ├── prompt_template.txt
│   └── LANGFLOW_SETUP.md       # Step-by-step Langflow canvas wiring guide
├── tests/
│   └── test_sales_workbench.py
├── .env.example
├── .gitignore
└── requirements.txt
```

## Quick Start (VS Code)
1. Open the folder in VS Code (or press **F5** using `.vscode/launch.json`).
2. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
3. Run the Flask server:
   ```powershell
   python -m backend.app
   ```
4. Open `http://127.0.0.1:5000` in your browser.
   - Without Langflow configured yet, the app runs in **Local Demo Fallback** mode so you can test the UI, charts, and CSV edits immediately.
   - Follow [`langflow/LANGFLOW_SETUP.md`](langflow/LANGFLOW_SETUP.md) to run Langflow locally, import/wire the flow, and paste `LANGFLOW_URL`, `LANGFLOW_FLOW_ID`, and `LANGFLOW_API_KEY` into `.env`.

## Demo Verification Checklist
1. **Product-line comparison (default sample CSV):** Ask *"Which product line lost the most shipped sales from September to October 2025?"* -> **Classic Cars** drops from `$1,000.00` to `$700.00` (`-$300.00`), while the `$300.00` `Cancelled` October order is excluded.
2. **Live chart update:** Click **Edit CSV Rows**, change a `SALES` value, and click **Run Analysis** to confirm the chart and table update.
3. **Monthly trend tool:** Click **Monthly Trend** to inspect the line chart across August, September, and October 2025.
4. **Missing cost/profit column:** Click **Profit Check (Missing Cost)** to verify the app explains clearly that no cost/profit column exists in the CSV.
5. **Market context (web search):** Check **Search the web**, click **Compare + U.S. Retail Report**, and verify the external report appears in the separate **Market Context** panel.

## Run Automated Tests
```powershell
python -m unittest discover -s tests -v
```
