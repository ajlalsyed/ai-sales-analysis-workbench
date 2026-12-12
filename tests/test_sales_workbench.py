"""Automated tests covering CSV tools, RAG retrieval, Langflow API integration, and Flask endpoints."""

from __future__ import annotations

import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app import SAMPLE_CSV_PATH, create_app
from backend.rag import retrieve_references
from backend.sales_tools import (
    execute_workbench_action,
    parse_sales_csv,
    run_exa_search,
)


class _DummyHTTPResponse:
    def __init__(self, payload: dict) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "_DummyHTTPResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class SalesWorkbenchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_csv = SAMPLE_CSV_PATH.read_text(encoding="utf-8")

    def test_sample_csv_product_line_comparison_excludes_cancelled(self) -> None:
        rag = retrieve_references("Which product line lost the most shipped sales from September to October 2025?")
        result = execute_workbench_action(
            question="Which product line lost the most shipped sales from September to October 2025?",
            csv_text=self.sample_csv,
            search_enabled=False,
            rag_excerpts=rag,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["action"], "product_line_comparison")
        self.assertIn("Classic Cars lost the most shipped sales", result["finding"])
        self.assertIn("$300.00", result["finding"])
        self.assertEqual(result["excluded_orders_count"], 2)  # 1 On Hold in Sept + 1 Cancelled in Oct

        classic = next(r for r in result["table"] if r["product_line"] == "Classic Cars")
        self.assertEqual(classic["start_sales"], 1000.0)
        self.assertEqual(classic["end_sales"], 700.0)
        self.assertEqual(classic["change"], -300.0)

    def test_changing_sales_value_updates_chart_and_totals(self) -> None:
        updated_csv = self.sample_csv.replace(
            "2025-10-12,Classic Cars,250.00,Shipped",
            "2025-10-12,Classic Cars,750.00,Shipped",
        )
        result = execute_workbench_action(
            question="Which product line lost the most shipped sales from September to October 2025?",
            csv_text=updated_csv,
        )
        classic = next(r for r in result["table"] if r["product_line"] == "Classic Cars")
        self.assertEqual(classic["end_sales"], 1200.0)
        self.assertEqual(classic["change"], 200.0)
        idx = result["chart"]["labels"].index("Classic Cars")
        self.assertEqual(result["chart"]["datasets"][1]["data"][idx], 1200.0)

    def test_monthly_trend_tool(self) -> None:
        result = execute_workbench_action(
            question="Show the monthly trend of shipped sales across all months.",
            csv_text=self.sample_csv,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["action"], "monthly_trend")
        self.assertEqual(result["chart"]["type"], "line")
        self.assertEqual(len(result["table"]), 3)
        self.assertEqual(result["table"][0]["month"], "2025-08")
        self.assertEqual(result["table"][1]["shipped_sales"], 2400.0)
        self.assertEqual(result["table"][2]["shipped_sales"], 2120.0)

    def test_missing_profit_column_explains_needed_data(self) -> None:
        result = execute_workbench_action(
            question="Which product line had the highest profit in October 2025?",
            csv_text=self.sample_csv,
        )
        self.assertEqual(result["status"], "missing_data")
        self.assertIn("profit", result["finding"].lower())
        self.assertEqual(result["table"], [])

    def test_missing_csv_required_column(self) -> None:
        bad_csv = "ORDERDATE,PRODUCTLINE,SALES\n2025-10-01,Classic Cars,100.00\n"
        parsed = parse_sales_csv(bad_csv)
        self.assertEqual(parsed["missing_columns"], ["STATUS"])
        result = execute_workbench_action("Show sales", bad_csv)
        self.assertEqual(result["status"], "missing_data")
        self.assertIn("STATUS", result["finding"])

    def test_rag_retrieves_source_titles_and_excerpts(self) -> None:
        refs = retrieve_references("shipped sales rule and cancelled orders", top_k=3)
        self.assertGreaterEqual(len(refs), 1)
        titles = [r["source_title"] for r in refs]
        self.assertIn("Shipped Sales Metrics & Analysis Rules", titles)
        self.assertTrue(all(r["excerpt"] for r in refs))

    def test_exa_search_formats_request_and_parses_results(self) -> None:
        fake_exa_body = {
            "results": [
                {
                    "title": "Advance Monthly Sales for Retail and Food Services",
                    "url": "https://www.census.gov/retail/sales.html",
                    "highlights": ["Advance estimates of U.S. retail and food services sales for October 2025..."],
                }
            ]
        }
        with patch("urllib.request.urlopen", return_value=_DummyHTTPResponse(fake_exa_body)) as mocked_open:
            ctx = run_exa_search("U.S. Census advance monthly retail sales October 2025", api_key="test-exa-key")

        self.assertTrue(ctx["performed"])
        self.assertEqual(len(ctx["results"]), 1)
        self.assertEqual(ctx["results"][0]["url"], "https://www.census.gov/retail/sales.html")
        req_obj = mocked_open.call_args[0][0]
        self.assertEqual(req_obj.headers.get("X-api-key"), "test-exa-key")
        sent_body = json.loads(req_obj.data.decode("utf-8"))
        self.assertEqual(sent_body["type"], "lite")
        self.assertEqual(sent_body["numResults"], 3)

    def test_flask_analyze_calls_langflow_once_and_parses_v1_response(self) -> None:
        langflow_inner = {
            "status": "ok",
            "action": "product_line_comparison",
            "title": "Shipped Sales by Product Line (Sep 2025 vs. Oct 2025)",
            "rule_used": "Group by ORDERDATE month; sum SALES where STATUS = Shipped.",
            "finding": "Classic Cars declined by $300.00.",
            "columns": [],
            "table": [],
            "chart": {"type": "bar", "labels": ["Classic Cars"], "datasets": []},
            "market_context": {"performed": False, "query": None, "results": [], "message": ""},
        }
        langflow_v1_response = {
            "outputs": [{
                "outputs": [{
                    "results": {
                        "message": {"text": json.dumps(langflow_inner)}
                    }
                }]
            }]
        }

        env_overrides = {
            "LANGFLOW_URL": "http://localhost:7860",
            "LANGFLOW_FLOW_ID": "flow-123",
            "LANGFLOW_API_KEY": "lf-secret-key",
        }
        with patch.dict(os.environ, env_overrides, clear=False), \
             patch("urllib.request.urlopen", return_value=_DummyHTTPResponse(langflow_v1_response)) as mocked_open:
            app = create_app()
            client = app.test_client()
            resp = client.post(
                "/api/analyze",
                json={
                    "question": "Which product line lost the most shipped sales from September to October 2025?",
                    "search": False,
                    "csv_text": self.sample_csv,
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["execution_mode"], "langflow")
        self.assertEqual(data["api_budget"]["llm_calls"], 1)
        self.assertEqual(data["api_budget"]["web_searches"], 0)
        self.assertEqual(mocked_open.call_count, 1)

        sent_req = mocked_open.call_args[0][0]
        self.assertTrue(sent_req.full_url.endswith("/api/v1/run/flow-123?stream=false"))
        self.assertEqual(sent_req.headers.get("X-api-key"), "lf-secret-key")
        outer_payload = json.loads(sent_req.data.decode("utf-8"))
        inner_payload = json.loads(outer_payload["input_value"])
        self.assertIn("rag_excerpts", inner_payload)
        self.assertGreater(len(inner_payload["rows"]), 0)


if __name__ == "__main__":
    unittest.main()
