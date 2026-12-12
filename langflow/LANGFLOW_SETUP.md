# Langflow Canvas Setup Guide (Option 01)

This guide connects your Langflow flow to the Flask backend while respecting the free-tier API budget (**at most 1 LLM call and 1 web search per form submission**).

## 1. Install and Start Langflow
In PowerShell (recommended via `uv`):
```powershell
powershell -c "irm https://astral.sh/uv/install.sh | iex"
uv venv --python 3.12 .langflow-venv
.\.langflow-venv\Scripts\activate
uv pip install langflow
langflow run
```
Langflow will open at `http://localhost:7860`.

## 2. Build the Flow on the Langflow Canvas
Create a new blank flow named **AI Sales Analysis Workbench** and add these 5 nodes:

1. **Chat Input** (Input)
2. **Prompt**
   - Paste the contents of `langflow/prompt_template.txt` into the Prompt template.
   - Connect `Chat Input -> Message` to `Prompt -> input_json`.
3. **Language Model** (e.g., Google Gemini `gemini-2.0-flash-lite` or `gemini-2.5-flash-lite`)
   - Enter your Gemini API key in the Language Model node.
   - Connect `Prompt -> Prompt Message` to `Language Model -> Input`.
4. **Custom Component**
   - Add a **Custom Component** node, open **Code**, and paste `langflow/custom_component_code.py`.
   - Enter your optional **Exa API Key** in the `Exa API Key` field.
   - Connect `Chat Input -> Message` to `Sales Workbench Executor -> Chat Input Payload`.
   - Connect `Language Model -> Text Response` to `Sales Workbench Executor -> LLM Action Decision`.
5. **Chat Output**
   - Connect `Sales Workbench Executor -> JSON Result` to `Chat Output -> Text`.

## 3. Test in the Langflow Playground
Click **Playground** and send this test JSON string:
```json
{"question":"Which product line lost the most shipped sales from September to October 2025?","search":false,"columns":["ORDERDATE","PRODUCTLINE","SALES","STATUS"],"available_months":["2025-09","2025-10"],"product_lines":["Classic Cars","Motorcycles"],"missing_columns":[],"rows":[{"ORDERDATE":"2025-09-03","MONTH":"2025-09","PRODUCTLINE":"Classic Cars","SALES":1000.0,"STATUS":"Shipped"},{"ORDERDATE":"2025-10-04","MONTH":"2025-10","PRODUCTLINE":"Classic Cars","SALES":700.0,"STATUS":"Shipped"},{"ORDERDATE":"2025-10-15","MONTH":"2025-10","PRODUCTLINE":"Classic Cars","SALES":300.0,"STATUS":"Cancelled"}],"rag_excerpts":[{"source_title":"Shipped Sales Metrics & Analysis Rules","section":"Core Shipped Sales Rule","excerpt":"Only include rows where STATUS equals Shipped."}]}
```
Verify that `Chat Output` returns a JSON object with `"action": "product_line_comparison"` and `"Classic Cars"` showing a `-$300.00` decline.

## 4. Connect Langflow to Your Backend
1. In Langflow, open **Share -> API access -> v1**.
2. Copy the **Server URL** (usually `http://localhost:7860`) and **Flow ID**.
3. Generate a **Langflow API key** in Settings / API Keys.
4. Copy `.env.example` to `.env` in the project root and fill in:
   ```env
   LANGFLOW_URL=http://localhost:7860
   LANGFLOW_FLOW_ID=your-flow-id
   LANGFLOW_API_KEY=your-langflow-api-key
   EXA_API_KEY=your-optional-exa-api-key
   ```
5. Restart Flask (`python -m backend.app`)—the header badge will switch to **Langflow Connected**.
