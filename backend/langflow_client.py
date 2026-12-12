"""HTTP client for executing a Langflow v1 flow."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any


class LangflowError(RuntimeError):
    """Raised when a Langflow API call fails or returns unparseable output."""


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from raw Langflow Chat Output text, stripping markdown code fences if present."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            cleaned = cleaned[brace_start : brace_end + 1]

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LangflowError(f"Langflow output was not valid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise LangflowError("Langflow output JSON must be an object.")
    return parsed


def extract_message_text(response_json: dict[str, Any]) -> str:
    """Read outputs[0].outputs[0].results.message.text from a Langflow v1 response."""
    try:
        text = response_json["outputs"][0]["outputs"][0]["results"]["message"]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LangflowError(
            "Unexpected Langflow v1 response structure; missing outputs[0].outputs[0].results.message.text."
        ) from exc

    if not isinstance(text, str):
        raise LangflowError("Langflow message text is not a string.")
    return text


def run_langflow_flow(
    langflow_url: str,
    flow_id: str,
    api_key: str,
    input_payload: dict[str, Any],
    timeout: int = 45,
) -> dict[str, Any]:
    """Send one POST /api/v1/run/<FLOW_ID>?stream=false request and parse the JSON result."""
    base = langflow_url.rstrip("/")
    url = f"{base}/api/v1/run/{flow_id}?stream=false"

    request_body = json.dumps({
        "input_value": json.dumps(input_payload),
        "input_type": "chat",
        "output_type": "chat",
    }).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["x-api-key"] = api_key.strip()

    req = urllib.request.Request(url, data=request_body, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_resp = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise LangflowError(f"Langflow HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise LangflowError(f"Could not reach Langflow at {base}: {exc}") from exc

    message_text = extract_message_text(raw_resp)
    return extract_json_object(message_text)
