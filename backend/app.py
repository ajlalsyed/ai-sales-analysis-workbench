"""Flask backend connecting the Sales Analysis Workbench UI to Langflow."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory

from backend.langflow_client import LangflowError, run_langflow_flow
from backend.rag import DEFAULT_REFERENCES_DIR, list_reference_sources, retrieve_references
from backend.sales_tools import execute_workbench_action, parse_sales_csv

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
SAMPLE_CSV_PATH = ROOT_DIR / "data" / "sample_sales.csv"


def _load_dotenv(dotenv_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing environment variables."""
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _is_truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "on"}


def create_app() -> Flask:
    """Create and configure the Flask application."""
    _load_dotenv(ROOT_DIR / ".env")
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")

    @app.get("/")
    def index() -> Any:
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/api/status")
    def api_status() -> Any:
        langflow_url = os.getenv("LANGFLOW_URL", "").strip()
        flow_id = os.getenv("LANGFLOW_FLOW_ID", "").strip()
        configured = bool(langflow_url and flow_id)
        return jsonify({
            "ok": True,
            "langflow_configured": configured,
            "langflow_url": langflow_url if configured else "",
            "exa_configured": bool(os.getenv("EXA_API_KEY", "").strip()),
            "local_fallback_enabled": _is_truthy(os.getenv("ALLOW_LOCAL_DEMO_FALLBACK", "true")),
            "references": list_reference_sources(DEFAULT_REFERENCES_DIR),
        })

    @app.get("/api/sample-csv")
    def api_sample_csv() -> Any:
        csv_text = SAMPLE_CSV_PATH.read_text(encoding="utf-8")
        return jsonify({
            "filename": SAMPLE_CSV_PATH.name,
            "csv_text": csv_text,
        })

    @app.post("/api/analyze")
    def api_analyze() -> Any:
        if request.content_type and "multipart/form-data" in request.content_type:
            question = (request.form.get("question") or "").strip()
            search_enabled = _is_truthy(request.form.get("search"))
            uploaded = request.files.get("file")
            csv_text = (
                uploaded.read().decode("utf-8", errors="replace")
                if uploaded and uploaded.filename
                else (request.form.get("csv_text") or "")
            )
        else:
            body = request.get_json(silent=True) or {}
            question = (body.get("question") or "").strip()
            search_enabled = _is_truthy(body.get("search"))
            csv_text = body.get("csv_text") or ""

        if not question:
            return jsonify({"error": "Please enter an analysis question."}), 400

        if not csv_text.strip() and SAMPLE_CSV_PATH.is_file():
            csv_text = SAMPLE_CSV_PATH.read_text(encoding="utf-8")

        parsed_csv = parse_sales_csv(csv_text)
        rag_excerpts = retrieve_references(question, top_k=3, references_dir=DEFAULT_REFERENCES_DIR)

        langflow_url = os.getenv("LANGFLOW_URL", "").strip()
        flow_id = os.getenv("LANGFLOW_FLOW_ID", "").strip()
        langflow_api_key = os.getenv("LANGFLOW_API_KEY", "").strip()
        exa_api_key = os.getenv("EXA_API_KEY", "").strip()
        allow_fallback = _is_truthy(os.getenv("ALLOW_LOCAL_DEMO_FALLBACK", "true"))

        if langflow_url and flow_id:
            langflow_payload = {
                "question": question,
                "search": search_enabled,
                "columns": parsed_csv["columns"],
                "available_months": parsed_csv["available_months"],
                "product_lines": parsed_csv["product_lines"],
                "missing_columns": parsed_csv["missing_columns"],
                "rows": parsed_csv["rows"],
                "rag_excerpts": rag_excerpts,
            }
            try:
                result = run_langflow_flow(
                    langflow_url=langflow_url,
                    flow_id=flow_id,
                    api_key=langflow_api_key,
                    input_payload=langflow_payload,
                )
                result.setdefault("sources", rag_excerpts)
                result.setdefault("api_budget", {"llm_calls": 1, "web_searches": 1 if search_enabled else 0})
                result["execution_mode"] = "langflow"
                return jsonify(result)
            except LangflowError as exc:
                if not _is_truthy(os.getenv("FALLBACK_ON_LANGFLOW_ERROR", "false")):
                    return jsonify({"error": str(exc)}), 502

        if not allow_fallback:
            return jsonify({
                "error": "Langflow is not configured. Set LANGFLOW_URL, LANGFLOW_FLOW_ID, and LANGFLOW_API_KEY in .env."
            }), 503

        result = execute_workbench_action(
            question=question,
            csv_text=csv_text,
            search_enabled=search_enabled,
            rag_excerpts=rag_excerpts,
            exa_api_key=exa_api_key,
        )
        result["execution_mode"] = "local_demo"
        return jsonify(result)

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
