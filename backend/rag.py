"""Lightweight RAG retriever over project markdown reference notes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

DEFAULT_REFERENCES_DIR = Path(__file__).resolve().parent.parent / "docs" / "references"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "our", "so", "the", "to", "was",
    "were", "what", "when", "which", "with", "can", "i", "we", "see", "do",
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 1}


def _load_chunks(references_dir: Path) -> list[dict[str, str]]:
    """Split each markdown/text reference file into section-level chunks."""
    chunks: list[dict[str, str]] = []
    if not references_dir.exists():
        return chunks

    for path in sorted(references_dir.iterdir()):
        if path.suffix.lower() not in {".md", ".txt"} or not path.is_file():
            continue

        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        doc_title = path.stem.replace("_", " ").title()
        current_section = "Overview"
        buffer: list[str] = []

        for line in lines:
            if line.startswith("# "):
                doc_title = line[2:].strip()
            elif line.startswith("## "):
                if buffer:
                    text = "\n".join(buffer).strip()
                    if text:
                        chunks.append({
                            "source_title": doc_title,
                            "file_name": path.name,
                            "section": current_section,
                            "excerpt": text,
                        })
                    buffer = []
                current_section = line[3:].strip()
            else:
                buffer.append(line)

        if buffer:
            text = "\n".join(buffer).strip()
            if text:
                chunks.append({
                    "source_title": doc_title,
                    "file_name": path.name,
                    "section": current_section,
                    "excerpt": text,
                })

    return chunks


def list_reference_sources(references_dir: Path = DEFAULT_REFERENCES_DIR) -> list[dict[str, str]]:
    """Return distinct reference document titles and file names."""
    seen: dict[str, dict[str, str]] = {}
    for chunk in _load_chunks(references_dir):
        if chunk["file_name"] not in seen:
            seen[chunk["file_name"]] = {
                "source_title": chunk["source_title"],
                "file_name": chunk["file_name"],
            }
    return list(seen.values())


def retrieve_references(
    question: str,
    top_k: int = 3,
    references_dir: Path = DEFAULT_REFERENCES_DIR,
) -> list[dict[str, Any]]:
    """Retrieve the top-k relevant reference excerpts and source titles for a query."""
    chunks = _load_chunks(references_dir)
    if not chunks:
        return []

    query_tokens = _tokenize(question)
    scored: list[tuple[float, dict[str, str]]] = []

    for chunk in chunks:
        haystack = f"{chunk['source_title']} {chunk['section']} {chunk['excerpt']}"
        chunk_tokens = _tokenize(haystack)
        overlap = len(query_tokens & chunk_tokens)

        # Boost core metric rules slightly so the shipped-sales rule is reliably available.
        core_boost = 0.5 if chunk["file_name"] == "metrics_rules.md" and "Core" in chunk["section"] else 0.0
        score = float(overlap) + core_boost
        scored.append((score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    results: list[dict[str, Any]] = []
    for score, chunk in scored[:top_k]:
        results.append({
            "source_title": chunk["source_title"],
            "file_name": chunk["file_name"],
            "section": chunk["section"],
            "excerpt": chunk["excerpt"],
            "score": round(score, 2),
        })
    return results
