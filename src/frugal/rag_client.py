"""Step 4a - talk to a RAG through one normalised interface (stdlib only).

Default: the local toy server ``uv run python -m frugal.blackbox_rag`` (started
automatically in the background if nothing answers).
Real internal RAG: set RAG_URL, and RAG_FIELD_MAP if its response schema differs, e.g.
    RAG_FIELD_MAP={"answer": "result.text", "sources": "result.documents", "usage": "meta.usage",
                   "doc_id": "id", "text": "content", "score": "score"}
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unicodedata
import urllib.request

LOCAL_URL = f"http://127.0.0.1:{os.environ.get('RAG_PORT', '8765')}"
RAG_URL = os.environ.get("RAG_URL", LOCAL_URL)
FIELD_MAP = json.loads(os.environ.get("RAG_FIELD_MAP", "{}"))


def _get(obj, path: str, default=None):
    for part in path.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return default
        obj = obj[part]
    return obj


def ensure_server() -> None:
    """Start the local toy RAG in the background if nothing answers on RAG_URL."""
    if RAG_URL != LOCAL_URL:
        return
    try:
        urllib.request.urlopen(f"{LOCAL_URL}/health", timeout=1)
        return
    except OSError:
        pass
    subprocess.Popen([sys.executable, "-m", "frugal.blackbox_rag"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(0.2)
        try:
            urllib.request.urlopen(f"{LOCAL_URL}/health", timeout=1)
            return
        except OSError:
            continue
    raise RuntimeError("toy RAG did not start: run `uv run python -m frugal.blackbox_rag` in another terminal")


def ask(question: str, filters: dict | None = None, top_k: int | None = None) -> dict:
    """Return {answer, sources[{doc_id, chunk_id, score, text, updated}], usage{prompt_tokens,...}, latency_ms}."""
    body = {"question": question, "filters": filters or {}}
    if top_k:
        body["top_k"] = top_k
    req = urllib.request.Request(f"{RAG_URL.rstrip('/')}/ask", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = json.loads(r.read())
    wall = (time.perf_counter() - t0) * 1000
    fm = {"answer": "answer", "sources": "sources", "usage": "usage", "doc_id": "doc_id",
          "text": "text", "score": "score", **FIELD_MAP}
    sources = [{"doc_id": _get(s, fm["doc_id"]), "chunk_id": s.get("chunk_id"),
                "score": _get(s, fm["score"]), "text": _get(s, fm["text"], ""), "updated": s.get("updated")}
               for s in _get(raw, fm["sources"], []) or []]
    usage = _get(raw, fm["usage"], {}) or {}
    return {"answer": _get(raw, fm["answer"], ""), "sources": sources,
            "usage": usage, "latency_ms": raw.get("latency_ms", round(wall, 1))}


def norm(text: str) -> str:
    """Lowercase, no accents, collapsed spaces (for key-fact matching)."""
    text = unicodedata.normalize("NFKD", text.replace(" ", " ").replace("\xa0", " "))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).lower().split())
