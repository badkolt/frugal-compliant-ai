"""Toy RAG server for step 4a - the "adviser assistant". Participants treat it as a black box.

    uv run python -m frugal.blackbox_rag            # http://127.0.0.1:8765

POST /ask  {"question": str, "filters": {"doc_type": str, "updated_after": "YYYY-MM-DD"}, "top_k": int?}
-> {"answer", "sources": [{doc_id, chunk_id, score, text, updated}], "usage", "latency_ms"}

Hidden configuration (trainer only): TF-IDF retrieval, ~400-token chunks without overlap,
top_k=6 by default, no reranker, generation through ``frugal.llm_client``. In stub mode the
generator only reads the top 3 chunks (simulated behaviour).
"""

from __future__ import annotations

import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sklearn.feature_extraction.text import TfidfVectorizer

from frugal import data_dir, llm_client

CHUNK_WORDS = 300      # ~400 tokens
DEFAULT_TOP_K = 6
PORT = int(os.environ.get("RAG_PORT", "8765"))


def load_chunks() -> list[dict]:
    chunks = []
    for path in sorted((data_dir() / "rag_docs").glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^(\w+): (.+)$", raw.split("---")[1], flags=re.M))
        title, _, body = raw.split("---", 2)[2].strip().partition("\n")
        words = body.split()
        for i in range(0, len(words), CHUNK_WORDS):
            chunks.append({"doc_id": meta["doc_id"], "doc_type": meta["doc_type"],
                           "updated": meta["updated"], "chunk_id": f"{meta['doc_id']}#{i // CHUNK_WORDS}",
                           "title": title.lstrip("# "), "text": " ".join(words[i:i + CHUNK_WORDS])})
    return chunks


CHUNKS = load_chunks()
VEC = TfidfVectorizer(sublinear_tf=False)
# the title is indexed with the first chunk of each document, but not returned as text
MATRIX = VEC.fit_transform([(c["title"] + " " if c["chunk_id"].endswith("#0") else "") + c["text"]
                            for c in CHUNKS])


def ask(question: str, filters: dict | None = None, top_k: int | None = None) -> dict:
    t0 = time.perf_counter()
    filters = filters or {}
    top_k = int(top_k or DEFAULT_TOP_K)
    scores = (MATRIX @ VEC.transform([question]).T).toarray().ravel()
    keep = [i for i, c in enumerate(CHUNKS)
            if (not filters.get("doc_type") or c["doc_type"] == filters["doc_type"])
            and (not filters.get("updated_after") or c["updated"] >= filters["updated_after"])]
    ranked = sorted(keep, key=lambda i: -scores[i])[:top_k]
    sources = [{"doc_id": CHUNKS[i]["doc_id"], "chunk_id": CHUNKS[i]["chunk_id"],
                "score": round(float(scores[i]), 4), "updated": CHUNKS[i]["updated"],
                "text": CHUNKS[i]["text"]} for i in ranked]
    context = "\n".join(f"[source {n + 1}] {s['text']}" for n, s in enumerate(sources))
    prompt = ("Tu es l'assistant interne d'Acme Crédit. Réponds uniquement à partir du CONTEXTE.\n"
              f"CONTEXTE:\n{context}\nQUESTION: {question}")
    resp = llm_client.chat([{"role": "user", "content": prompt}], max_tokens=200)
    return {"answer": resp.text, "sources": sources,
            "usage": {"prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
                      "estimated": resp.usage_estimated},
            "latency_ms": round((time.perf_counter() - t0) * 1000 + resp.latency_ms, 1)}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        self._send(200, {"status": "ok"} if self.path == "/health" else {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path != "/ask":
            return self._send(404, {"error": "not found"})
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            self._send(200, ask(req["question"], req.get("filters"), req.get("top_k")))
        except (KeyError, ValueError) as exc:
            self._send(400, {"error": str(exc)})

    def log_message(self, *args):  # keep the console quiet
        pass


def main() -> None:
    print(f"Black-box RAG listening on http://127.0.0.1:{PORT} ({len(CHUNKS)} chunks) - Ctrl+C to stop")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
