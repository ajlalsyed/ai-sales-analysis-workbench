"""Paste this class into a Langflow Custom Component node on your canvas."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime
from typing import Any

from langflow.custom import Component
from langflow.io import MessageTextInput, Output, SecretStrInput
from langflow.schema.message import Message


class SalesWorkbenchExecutor(Component):
    display_name = "Sales Workbench Executor"
    description = (
        "Validates the LLM action decision, runs deterministic shipped-sales calculations, "
        "runs at most one Exa public web search, and formats JSON for Chat Output."
    )
    icon = "bar-chart-2"
    name = "SalesWorkbenchExecutor"

    inputs = [
        MessageTextInput(
            name="raw_payload",
            display_name="Chat Input Payload",
            info="Connect directly from Chat Input (JSON string with question, search, rows, rag_excerpts).",
            required=True,
        ),
        MessageTextInput(
            name="llm_decision_text",
            display_name="LLM Action Decision",
            info="Connect from the single Language Model node.",
            required=True,
        ),
        SecretStrInput(
            name="exa_api_key",
            display_name="Exa API Key",
            info="Optional Exa API key for public retail search (at most 1 request).",
            required=False,
        ),
    ]

    outputs = [
        Output(display_name="JSON Result", name="result_message", method="execute_tools"),
    ]

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
        if fence:
            cleaned = fence.group(1).strip()
        else:
            start, end = cleaned.find("{"), cleaned.rfind("}")
            if start != -1 and end > start:
                cleaned = cleaned[start : end + 1]
        return json.loads(cleaned)

    @staticmethod
    def _month_label(ym: str) -> str:
        try:
            return datetime.strptime(ym, "%Y-%m").strftime("%b %Y")
        except ValueError:
            return ym

    @staticmethod
    def _run_exa(query: str, api_key: str) -> dict[str, Any]:
        if not api_key:
            return {
                "performed": False,
                "query": query,
                "results": [],
                "message": "Web search enabled, but Exa API key is not set in Langflow.",
            }
        body = json.dumps({
            "query": query,
            "type": "lite",
            "numResults": 3,
            "contents": {"highlights": True},
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.exa.ai/search",
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "User-Agent": "Langflow-Sales-Workbench/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return {
                "performed": False,
                "query": query,
                "results": [],
                "message": f"Web search unavailable ({exc}). Showing local CSV calculations only.",
            }

        results = []
        for item in data.get("results", [])[:3]:
            highlights = item.get("highlights") or []
            excerpt = highlights[0] if highlights else (item.get("text") or "")
            results.append({
                "title": item.get("title") or "Untitled source",
                "url": item.get("url") or "",
                "excerpt": excerpt[:320].strip(),
            })
        return {
            "performed": True,
            "query": query,
            "results": results,
            "message": f"Found {len(results)} public market source(s) via Exa.",
        }

    def execute_tools(self) -> Message:
        payload = self._extract_json(self.raw_payload)
        try:
            decision = self._extract_json(self.llm_decision_text)
        except Exception:
            decision = {"action": "product_line_comparison"}

        rows = payload.get("rows", [])
        columns = payload.get("columns", [])
        avail_months = sorted(payload.get("available_months", []))
        missing_cols = payload.get("missing_columns", [])
        rag_excerpts = payload.get("rag_excerpts", [])
        search_enabled = bool(payload.get("search"))

        if missing_cols or not rows:
            result: dict[str, Any] = {
                "status": "missing_data",
                "action": "missing_data",
                "title": "CSV Validation Error",
                "rule_used": "Required columns: ORDERDATE, PRODUCTLINE, SALES, STATUS.",
                "finding": f"Missing required CSV column(s): {', '.join(missing_cols) or 'no valid rows'}.",
                "columns": [],
                "table": [],
                "chart": {"type": "bar", "labels": [], "datasets": []},
            }
        elif decision.get("action") == "missing_data":
            result = {
                "status": "missing_data",
                "action": "missing_data",
                "title": "Insufficient Data for Requested Metric",
                "rule_used": "Validate requested metrics and months against uploaded CSV columns.",
                "finding": decision.get("missing_reason") or f"Requested metric is missing. Available columns: {', '.join(columns)}.",
                "columns": [],
                "table": [],
                "chart": {"type": "bar", "labels": [], "datasets": []},
            }
        elif decision.get("action") == "monthly_trend":
            target_pl = decision.get("product_line")
            totals: dict[str, float] = defaultdict(float)
            excluded = 0
            for r in rows:
                if target_pl and r["PRODUCTLINE"].lower() != target_pl.lower():
                    continue
                if str(r["STATUS"]).strip().lower() != "shipped":
                    excluded += 1
                    continue
                totals[r["MONTH"]] += float(r["SALES"])

            table = []
            prev = None
            for ym in sorted(totals.keys()):
                val = round(totals[ym], 2)
                delta = 0.0 if prev is None else round(val - prev, 2)
                pct = 0.0 if not prev else round((delta / prev) * 100.0, 2)
                table.append({
                    "month": ym,
                    "month_label": self._month_label(ym),
                    "shipped_sales": val,
                    "mom_change": delta,
                    "mom_pct": pct,
                })
                prev = val

            finding = (
                f"Calculated monthly shipped sales across {len(table)} month(s); "
                f"excluded {excluded} non-shipped order(s)."
            )
            result = {
                "status": "ok",
                "action": "monthly_trend",
                "title": "Monthly Shipped Sales Trend",
                "rule_used": "Group chronologically by ORDERDATE month; sum SALES where STATUS = Shipped.",
                "finding": finding,
                "columns": [
                    {"key": "month_label", "label": "Month"},
                    {"key": "shipped_sales", "label": "Shipped Sales ($)"},
                    {"key": "mom_change", "label": "MoM Change ($)"},
                    {"key": "mom_pct", "label": "MoM Change (%)"},
                ],
                "table": table,
                "chart": {
                    "type": "line",
                    "labels": [r["month_label"] for r in table],
                    "datasets": [{"label": "Shipped Sales", "data": [r["shipped_sales"] for r in table]}],
                },
            }
        else:
            start_m = decision.get("start_month") or (avail_months[-2] if len(avail_months) >= 2 else avail_months[0])
            end_m = decision.get("end_month") or avail_months[-1]
            if start_m not in avail_months or end_m not in avail_months:
                result = {
                    "status": "missing_data",
                    "action": "missing_data",
                    "title": "Requested Month Not Found",
                    "rule_used": "Compare two valid ORDERDATE months present in the uploaded CSV.",
                    "finding": f"Month '{start_m}' or '{end_m}' not found. Available months: {', '.join(avail_months)}.",
                    "columns": [],
                    "table": [],
                    "chart": {"type": "bar", "labels": [], "datasets": []},
                }
            else:
                s_map: dict[str, float] = defaultdict(float)
                e_map: dict[str, float] = defaultdict(float)
                lines = set()
                excluded = 0
                for r in rows:
                    if r["MONTH"] not in (start_m, end_m):
                        continue
                    lines.add(r["PRODUCTLINE"])
                    if str(r["STATUS"]).strip().lower() != "shipped":
                        excluded += 1
                        continue
                    if r["MONTH"] == start_m:
                        s_map[r["PRODUCTLINE"]] += float(r["SALES"])
                    else:
                        e_map[r["PRODUCTLINE"]] += float(r["SALES"])

                table = []
                for pl in sorted(lines):
                    sv, ev = round(s_map[pl], 2), round(e_map[pl], 2)
                    chg = round(ev - sv, 2)
                    pct = round((chg / sv) * 100.0, 2) if sv > 0 else 0.0
                    table.append({
                        "product_line": pl,
                        "start_sales": sv,
                        "end_sales": ev,
                        "change": chg,
                        "pct_change": pct,
                    })
                table.sort(key=lambda x: x["change"])
                top_drop = table[0] if table else None
                s_lbl, e_lbl = self._month_label(start_m), self._month_label(end_m)
                finding = (
                    f"{top_drop['product_line']} lost the most shipped sales from {s_lbl} to {e_lbl}, "
                    f"changing by ${top_drop['change']:,.2f}. Excluded {excluded} non-shipped order(s)."
                    if top_drop
                    else "No matching shipped orders found."
                )
                result = {
                    "status": "ok",
                    "action": "product_line_comparison",
                    "title": f"Shipped Sales by Product Line ({s_lbl} vs. {e_lbl})",
                    "rule_used": f"Group by ORDERDATE month ({start_m} vs {end_m}) and PRODUCTLINE; sum SALES where STATUS = Shipped.",
                    "finding": finding,
                    "columns": [
                        {"key": "product_line", "label": "Product Line"},
                        {"key": "start_sales", "label": f"{s_lbl} ($)"},
                        {"key": "end_sales", "label": f"{e_lbl} ($)"},
                        {"key": "change", "label": "Change ($)"},
                        {"key": "pct_change", "label": "Change (%)"},
                    ],
                    "table": table,
                    "chart": {
                        "type": "bar",
                        "labels": [r["product_line"] for r in table],
                        "datasets": [
                            {"label": s_lbl, "data": [r["start_sales"] for r in table]},
                            {"label": e_lbl, "data": [r["end_sales"] for r in table]},
                        ],
                    },
                }

        market_ctx = {"performed": False, "query": None, "results": [], "message": ""}
        if search_enabled:
            q = decision.get("search_query") or f"U.S. Census advance monthly retail sales {avail_months[-1] if avail_months else '2025-10'}"
            market_ctx = self._run_exa(q, self.exa_api_key or "")

        result["sources"] = rag_excerpts
        result["market_context"] = market_ctx
        result["api_budget"] = {"llm_calls": 1, "web_searches": 1 if search_enabled else 0}
        return Message(text=json.dumps(result))
