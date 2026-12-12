"""Sales CSV validation, deterministic analysis tools, and Exa web search."""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime
from typing import Any

REQUIRED_COLUMNS = ("ORDERDATE", "PRODUCTLINE", "SALES", "STATUS")

_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_UNSUPPORTED_METRICS = ("profit", "margin", "cost", "cogs", "net income", "gross margin")


def _normalize_month(raw_date: str) -> str:
    """Parse common date formats into YYYY-MM."""
    text = raw_date.strip()
    if re.fullmatch(r"\d{4}-\d{2}", text):
        return text

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m")
        except ValueError:
            continue

    match = re.match(r"^(\d{4})[-/](\d{1,2})", text)
    if match:
        return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}"
    raise ValueError(f"Unrecognized ORDERDATE format: '{raw_date}'")


def _parse_amount(raw_sales: str) -> float:
    cleaned = raw_sales.strip().replace("$", "").replace(",", "")
    return float(cleaned)


def parse_sales_csv(csv_text: str) -> dict[str, Any]:
    """Parse and validate CSV text into normalized order rows and metadata."""
    text = csv_text.lstrip("\ufeff").strip()
    if not text:
        return {
            "rows": [],
            "columns": [],
            "missing_columns": list(REQUIRED_COLUMNS),
            "available_months": [],
            "product_lines": [],
            "parse_errors": ["The uploaded CSV file is empty."],
        }

    reader = csv.DictReader(io.StringIO(text))
    raw_fields = [f.strip() for f in (reader.fieldnames or []) if f is not None]
    upper_to_raw = {f.upper(): f for f in raw_fields}
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in upper_to_raw]

    if missing_columns:
        return {
            "rows": [],
            "columns": raw_fields,
            "missing_columns": missing_columns,
            "available_months": [],
            "product_lines": [],
            "parse_errors": [f"Missing required column(s): {', '.join(missing_columns)}"],
        }

    rows: list[dict[str, Any]] = []
    parse_errors: list[str] = []
    months: set[str] = set()
    product_lines: set[str] = set()

    for idx, raw_row in enumerate(reader, start=2):
        order_date = (raw_row.get(upper_to_raw["ORDERDATE"]) or "").strip()
        product_line = (raw_row.get(upper_to_raw["PRODUCTLINE"]) or "").strip()
        sales_str = (raw_row.get(upper_to_raw["SALES"]) or "").strip()
        status = (raw_row.get(upper_to_raw["STATUS"]) or "").strip()

        if not any((order_date, product_line, sales_str, status)):
            continue

        try:
            month = _normalize_month(order_date)
            sales_val = _parse_amount(sales_str)
        except ValueError as exc:
            parse_errors.append(f"Row {idx}: {exc}")
            continue

        rows.append({
            "ORDERDATE": order_date,
            "MONTH": month,
            "PRODUCTLINE": product_line,
            "SALES": round(sales_val, 2),
            "STATUS": status,
        })
        months.add(month)
        if product_line:
            product_lines.add(product_line)

    return {
        "rows": rows,
        "columns": raw_fields,
        "missing_columns": [],
        "available_months": sorted(months),
        "product_lines": sorted(product_lines),
        "parse_errors": parse_errors,
    }


def extract_months_from_question(question: str, available_months: list[str]) -> list[str]:
    """Extract YYYY-MM month references from natural-language text."""
    lower = question.lower()
    explicit_iso = re.findall(r"\b(20\d{2}-\d{2})\b", lower)
    if explicit_iso:
        return explicit_iso

    years = re.findall(r"\b(20\d{2})\b", lower)
    default_year = years[0] if years else (available_months[-1][:4] if available_months else "2025")

    found: list[str] = []
    token_pattern = re.compile(r"\b(" + "|".join(_MONTH_MAP.keys()) + r")\b(?:\s+(20\d{2}))?")
    for match in token_pattern.finditer(lower):
        month_num = _MONTH_MAP[match.group(1)]
        year = match.group(2) or default_year
        ym = f"{year}-{month_num:02d}"
        if ym not in found:
            found.append(ym)
    return found


def select_action_rule_based(
    question: str,
    columns: list[str],
    available_months: list[str],
    product_lines: list[str],
    search_enabled: bool = False,
) -> dict[str, Any]:
    """Choose the workbench tool action cleanly using deterministic fallback rules."""
    lower = question.lower()
    upper_cols = {c.upper() for c in columns}

    for metric in _UNSUPPORTED_METRICS:
        if re.search(rf"\b{re.escape(metric)}\b", lower) and metric.upper() not in upper_cols:
            return {
                "action": "missing_data",
                "start_month": None,
                "end_month": None,
                "product_line": None,
                "missing_reason": (
                    f"Cannot calculate '{metric}' because the uploaded CSV does not contain a "
                    f"cost or {metric} column. Available columns: {', '.join(columns)}."
                ),
                "search_query": None,
            }

    requested_months = extract_months_from_question(question, available_months)
    missing_months = [m for m in requested_months if m not in available_months]
    if missing_months:
        return {
            "action": "missing_data",
            "start_month": requested_months[0] if requested_months else None,
            "end_month": requested_months[-1] if len(requested_months) > 1 else None,
            "product_line": None,
            "missing_reason": (
                f"Requested month(s) {', '.join(missing_months)} are not present in the uploaded CSV. "
                f"Available months: {', '.join(available_months) if available_months else 'none'}."
            ),
            "search_query": None,
        }

    matched_pl = next((pl for pl in product_lines if pl.lower() in lower), None)
    wants_trend = any(
        kw in lower for kw in ("trend", "monthly", "over time", "month by month", "month-by-month")
    )

    search_query: str | None = None
    if search_enabled or any(kw in lower for kw in ("census", "national", "retail sales release", "wider market", "official")):
        target_month = requested_months[-1] if requested_months else (available_months[-1] if available_months else "2025-10")
        try:
            month_label = datetime.strptime(target_month, "%Y-%m").strftime("%B %Y")
        except ValueError:
            month_label = target_month
        search_query = f"U.S. Census advance monthly retail sales {month_label}"

    if wants_trend and len(requested_months) != 2:
        return {
            "action": "monthly_trend",
            "start_month": available_months[0] if available_months else None,
            "end_month": available_months[-1] if available_months else None,
            "product_line": matched_pl,
            "missing_reason": None,
            "search_query": search_query,
        }

    if len(requested_months) >= 2:
        start_month, end_month = requested_months[0], requested_months[1]
    elif len(available_months) >= 2:
        start_month, end_month = available_months[-2], available_months[-1]
    else:
        return {
            "action": "missing_data",
            "start_month": None,
            "end_month": None,
            "product_line": None,
            "missing_reason": "At least two months of data are needed to compare product-line sales changes.",
            "search_query": search_query,
        }

    return {
        "action": "product_line_comparison",
        "start_month": start_month,
        "end_month": end_month,
        "product_line": matched_pl,
        "missing_reason": None,
        "search_query": search_query,
    }


def _month_display(ym: str) -> str:
    try:
        return datetime.strptime(ym, "%Y-%m").strftime("%b %Y")
    except ValueError:
        return ym


def run_product_line_comparison(
    rows: list[dict[str, Any]],
    start_month: str,
    end_month: str,
) -> dict[str, Any]:
    """Compare shipped sales per product line between start_month and end_month."""
    totals_start: dict[str, float] = defaultdict(float)
    totals_end: dict[str, float] = defaultdict(float)
    excluded_orders: list[dict[str, Any]] = []
    all_lines: set[str] = set()

    for row in rows:
        month = row["MONTH"]
        if month not in (start_month, end_month):
            continue
        pl = row["PRODUCTLINE"]
        all_lines.add(pl)
        if row["STATUS"].strip().lower() != "shipped":
            excluded_orders.append(row)
            continue
        if month == start_month:
            totals_start[pl] += float(row["SALES"])
        elif month == end_month:
            totals_end[pl] += float(row["SALES"])

    table_rows: list[dict[str, Any]] = []
    for pl in sorted(all_lines):
        s_val = round(totals_start.get(pl, 0.0), 2)
        e_val = round(totals_end.get(pl, 0.0), 2)
        delta = round(e_val - s_val, 2)
        pct = round((delta / s_val) * 100.0, 2) if s_val > 0 else (100.0 if e_val > 0 else 0.0)
        table_rows.append({
            "product_line": pl,
            "start_sales": s_val,
            "end_sales": e_val,
            "change": delta,
            "pct_change": pct,
        })

    table_rows.sort(key=lambda r: r["change"])
    biggest_drop = table_rows[0] if table_rows else None

    start_label = _month_display(start_month)
    end_label = _month_display(end_month)
    if biggest_drop and biggest_drop["change"] < 0:
        finding = (
            f"{biggest_drop['product_line']} lost the most shipped sales from {start_label} to "
            f"{end_label}, declining by ${abs(biggest_drop['change']):,.2f} "
            f"(${biggest_drop['start_sales']:,.2f} -> ${biggest_drop['end_sales']:,.2f}, "
            f"{biggest_drop['pct_change']:.1f}%)."
        )
    elif biggest_drop:
        finding = (
            f"No product line declined in shipped sales from {start_label} to {end_label}. "
            f"Smallest change: {biggest_drop['product_line']} (${biggest_drop['change']:+,.2f})."
        )
    else:
        finding = f"No shipped orders were found for {start_label} or {end_label}."

    if excluded_orders:
        excluded_sum = sum(float(o["SALES"]) for o in excluded_orders)
        statuses = ", ".join(sorted({o["STATUS"] for o in excluded_orders}))
        finding += (
            f" Excluded {len(excluded_orders)} non-shipped order(s) ({statuses}) "
            f"totaling ${excluded_sum:,.2f} under the shipped-sales rule."
        )

    return {
        "status": "ok",
        "action": "product_line_comparison",
        "title": f"Shipped Sales by Product Line ({start_label} vs. {end_label})",
        "rule_used": (
            f"Group by ORDERDATE month ({start_month} vs {end_month}) and PRODUCTLINE; "
            "sum SALES only where STATUS = Shipped."
        ),
        "finding": finding,
        "columns": [
            {"key": "product_line", "label": "Product Line"},
            {"key": "start_sales", "label": f"{start_label} ($)"},
            {"key": "end_sales", "label": f"{end_label} ($)"},
            {"key": "change", "label": "Change ($)"},
            {"key": "pct_change", "label": "Change (%)"},
        ],
        "table": table_rows,
        "chart": {
            "type": "bar",
            "labels": [r["product_line"] for r in table_rows],
            "datasets": [
                {"label": start_label, "data": [r["start_sales"] for r in table_rows]},
                {"label": end_label, "data": [r["end_sales"] for r in table_rows]},
            ],
        },
        "excluded_orders_count": len(excluded_orders),
    }


def run_monthly_trend(
    rows: list[dict[str, Any]],
    product_line: str | None = None,
) -> dict[str, Any]:
    """Calculate chronological monthly shipped sales totals and month-over-month changes."""
    monthly_totals: dict[str, float] = defaultdict(float)
    excluded_count = 0
    excluded_total = 0.0

    for row in rows:
        if product_line and row["PRODUCTLINE"].lower() != product_line.lower():
            continue
        if row["STATUS"].strip().lower() != "shipped":
            excluded_count += 1
            excluded_total += float(row["SALES"])
            continue
        monthly_totals[row["MONTH"]] += float(row["SALES"])

    ordered_months = sorted(monthly_totals.keys())
    table_rows: list[dict[str, Any]] = []
    prev_val: float | None = None

    for ym in ordered_months:
        val = round(monthly_totals[ym], 2)
        if prev_val is None:
            delta = 0.0
            pct = 0.0
        else:
            delta = round(val - prev_val, 2)
            pct = round((delta / prev_val) * 100.0, 2) if prev_val > 0 else 0.0
        table_rows.append({
            "month": ym,
            "month_label": _month_display(ym),
            "shipped_sales": val,
            "mom_change": delta,
            "mom_pct": pct,
        })
        prev_val = val

    scope = f" for {product_line}" if product_line else " across all product lines"
    if len(table_rows) >= 2:
        first, last = table_rows[0], table_rows[-1]
        net = round(last["shipped_sales"] - first["shipped_sales"], 2)
        direction = "increased" if net >= 0 else "decreased"
        peak = max(table_rows, key=lambda r: r["shipped_sales"])
        finding = (
            f"Monthly shipped sales{scope} {direction} by ${abs(net):,.2f} overall from "
            f"{first['month_label']} (${first['shipped_sales']:,.2f}) to "
            f"{last['month_label']} (${last['shipped_sales']:,.2f}). "
            f"Peak month: {peak['month_label']} (${peak['shipped_sales']:,.2f})."
        )
    elif len(table_rows) == 1:
        only = table_rows[0]
        finding = f"Total shipped sales{scope} in {only['month_label']}: ${only['shipped_sales']:,.2f}."
    else:
        finding = f"No shipped orders found{scope}."

    if excluded_count:
        finding += f" Excluded {excluded_count} non-shipped order(s) totaling ${excluded_total:,.2f}."

    return {
        "status": "ok",
        "action": "monthly_trend",
        "title": f"Monthly Shipped Sales Trend{scope.title() if product_line else ''}",
        "rule_used": (
            "Group chronologically by ORDERDATE month (YYYY-MM); sum SALES where STATUS = Shipped"
            + (f" and PRODUCTLINE = {product_line}." if product_line else ".")
        ),
        "finding": finding,
        "columns": [
            {"key": "month_label", "label": "Month"},
            {"key": "shipped_sales", "label": "Shipped Sales ($)"},
            {"key": "mom_change", "label": "MoM Change ($)"},
            {"key": "mom_pct", "label": "MoM Change (%)"},
        ],
        "table": table_rows,
        "chart": {
            "type": "line",
            "labels": [r["month_label"] for r in table_rows],
            "datasets": [
                {
                    "label": f"Shipped Sales ({product_line or 'All Product Lines'})",
                    "data": [r["shipped_sales"] for r in table_rows],
                }
            ],
        },
        "excluded_orders_count": excluded_count,
    }


def run_exa_search(query: str, api_key: str) -> dict[str, Any]:
    """Run a single lightweight public search against Exa API."""
    if not api_key.strip():
        return {
            "performed": False,
            "query": query,
            "results": [],
            "message": "Web search requested, but EXA_API_KEY is not configured in .env.",
        }

    payload = json.dumps({
        "query": query,
        "type": "lite",
        "numResults": 3,
        "contents": {"highlights": True},
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.exa.ai/search",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key.strip(),
            "User-Agent": "AI-Sales-Analysis-Workbench/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {
            "performed": False,
            "query": query,
            "results": [],
            "message": f"Web search unavailable (HTTP {exc.code}). Showing local CSV results only.",
        }
    except Exception as exc:
        return {
            "performed": False,
            "query": query,
            "results": [],
            "message": f"Web search unavailable ({exc}). Showing local CSV results only.",
        }

    formatted: list[dict[str, str]] = []
    for item in body.get("results", [])[:3]:
        highlights = item.get("highlights") or []
        excerpt = highlights[0] if highlights else (item.get("text") or "")
        formatted.append({
            "title": item.get("title") or "Untitled source",
            "url": item.get("url") or "",
            "excerpt": excerpt[:320].strip(),
        })

    return {
        "performed": True,
        "query": query,
        "results": formatted,
        "message": f"Found {len(formatted)} public market source(s) via Exa." if formatted else "No search results returned.",
    }


def execute_workbench_action(
    question: str,
    csv_text: str,
    search_enabled: bool = False,
    rag_excerpts: list[dict[str, Any]] | None = None,
    llm_decision: dict[str, Any] | None = None,
    exa_api_key: str = "",
) -> dict[str, Any]:
    """Validate CSV + decision, run the chosen analysis tool and optional single web search."""
    parsed = parse_sales_csv(csv_text)
    rag_list = rag_excerpts or []

    if parsed["missing_columns"] or not parsed["rows"]:
        reason = "; ".join(parsed["parse_errors"]) or "Uploaded CSV has no valid rows."
        return {
            "status": "missing_data",
            "action": "missing_data",
            "title": "CSV Validation Error",
            "rule_used": "Required CSV columns: ORDERDATE, PRODUCTLINE, SALES, STATUS.",
            "finding": f"{reason} Please upload a CSV containing ORDERDATE, PRODUCTLINE, SALES, and STATUS.",
            "columns": [],
            "table": [],
            "chart": {"type": "bar", "labels": [], "datasets": []},
            "sources": rag_list,
            "market_context": {"performed": False, "query": None, "results": [], "message": ""},
            "api_budget": {"llm_calls": 0 if llm_decision is None else 1, "web_searches": 0},
        }

    decision = llm_decision or select_action_rule_based(
        question=question,
        columns=parsed["columns"],
        available_months=parsed["available_months"],
        product_lines=parsed["product_lines"],
        search_enabled=search_enabled,
    )

    action = decision.get("action")
    if action == "missing_data":
        result: dict[str, Any] = {
            "status": "missing_data",
            "action": "missing_data",
            "title": "Insufficient Data for Requested Metric",
            "rule_used": "Validate requested metrics and months against uploaded CSV schema.",
            "finding": decision.get("missing_reason") or "The requested metric or period is missing from the CSV.",
            "columns": [],
            "table": [],
            "chart": {"type": "bar", "labels": [], "datasets": []},
            "excluded_orders_count": 0,
        }
    elif action == "monthly_trend":
        result = run_monthly_trend(parsed["rows"], product_line=decision.get("product_line"))
    else:
        avail = parsed["available_months"]
        start_m = decision.get("start_month") or (avail[-2] if len(avail) >= 2 else avail[0])
        end_m = decision.get("end_month") or avail[-1]
        if start_m not in avail or end_m not in avail:
            result = {
                "status": "missing_data",
                "action": "missing_data",
                "title": "Requested Month Not Found",
                "rule_used": "Compare two valid ORDERDATE months present in the uploaded CSV.",
                "finding": (
                    f"Month '{start_m}' or '{end_m}' was not found in the CSV. "
                    f"Available months: {', '.join(avail)}."
                ),
                "columns": [],
                "table": [],
                "chart": {"type": "bar", "labels": [], "datasets": []},
                "excluded_orders_count": 0,
            }
        else:
            result = run_product_line_comparison(parsed["rows"], start_month=start_m, end_month=end_m)

    market_context: dict[str, Any] = {"performed": False, "query": None, "results": [], "message": ""}
    web_searches_used = 0
    if search_enabled:
        query = decision.get("search_query") or f"U.S. Census advance monthly retail sales {parsed['available_months'][-1]}"
        market_context = run_exa_search(query, api_key=exa_api_key)
        web_searches_used = 1

    result["sources"] = rag_list
    result["market_context"] = market_context
    result["available_months"] = parsed["available_months"]
    result["product_lines"] = parsed["product_lines"]
    result["api_budget"] = {
        "llm_calls": 0 if llm_decision is None else 1,
        "web_searches": web_searches_used,
    }
    return result
