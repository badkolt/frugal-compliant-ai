"""Live / stub LLM client (OpenAI-compatible chat completions).

Environment:
    LLM_MODE      live | stub (default stub)
    LLM_BASE_URL  e.g. https://llm.internal/v1   (live only; any OpenAI-compatible endpoint)
    LLM_MODEL     model name                      (live only)
    LLM_API_KEY   bearer token                    (live only)
    LLM_MAX_RPM   calls per minute this process may send (live only, default: no limit).
                  Shared quota: divide it by the number of participants using the same key.

Live mode uses the standard library only (no extra package). It respects the endpoint's
rate limit twice: it spaces its own calls (LLM_MAX_RPM) and, on HTTP 429 or 503, it waits
(``Retry-After`` if given, else 2, 4, 8... s) and tries again, at most 5 times.

The STUB is deterministic and offline. It exists to rehearse the demo without the
internal API, NOT to predict the real model's quality:
- token counts are estimated as characters / 4 (``usage.estimated = True``);
- latency is simulated from token counts (no real sleep), ``latency_simulated = True``;
- for RAG prompts it answers extractively from the first 3 context chunks only.

Every response says which mode produced it (``meta["mode"]``): keep it in the traces.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any



@dataclass
class LLMResponse:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    usage_estimated: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Rough token estimate (chars / 4). Flag it as an estimate wherever it is shown."""
    return max(1, round(len(text) / 4))


def chat(messages: list[dict[str, str]], max_tokens: int | None = None,
         temperature: float = 0.0, response_format: dict | None = None) -> LLMResponse:
    """Send a chat request. ``response_format`` is passed only in live mode and only
    if the endpoint accepts it; callers must still parse the output strictly."""
    if os.environ.get("LLM_MODE", "stub") == "live":
        return _live(messages, max_tokens, temperature, response_format)
    return _stub(messages, max_tokens, temperature)


# --------------------------------------------------------------------------- live
RETRY_STATUS = {429, 503}
MAX_TRIES = 5
_last_call = 0.0
_lock = threading.Lock()


def _throttle() -> None:
    """Space the calls of this process so that it never exceeds LLM_MAX_RPM."""
    global _last_call
    rpm = float(os.environ.get("LLM_MAX_RPM") or 0)
    if rpm <= 0:
        return
    with _lock:
        wait = _last_call + 60.0 / rpm - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()


def _post(url: str, body: dict, headers: dict) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={**headers, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read()), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except ValueError:
            payload = {}
        return e.code, payload, dict(e.headers or {})


def _live(messages, max_tokens, temperature, response_format) -> LLMResponse:
    body: dict[str, Any] = {"model": os.environ["LLM_MODEL"], "messages": messages,
                            "temperature": temperature}
    if max_tokens:
        body["max_tokens"] = max_tokens
    if response_format:
        body["response_format"] = response_format
    headers = {"Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}"}
    url = os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    retries, waited = 0, 0.0
    for attempt in range(MAX_TRIES):
        _throttle()
        t0 = time.perf_counter()
        status, data, resp_headers = _post(url, body, headers)
        latency = (time.perf_counter() - t0) * 1000     # last attempt only: waits are not latency
        if status == 400 and "response_format" in body:   # structured output unsupported: degrade
            body.pop("response_format")
            continue
        if status in RETRY_STATUS and attempt < MAX_TRIES - 1:
            retry_after = resp_headers.get("Retry-After") or resp_headers.get("retry-after")
            try:
                delay = float(retry_after)
            except (TypeError, ValueError):
                delay = 2.0 ** (attempt + 1)
            retries, waited = retries + 1, waited + delay
            time.sleep(delay)
            continue
        break
    if status != 200:
        raise RuntimeError(f"LLM endpoint answered HTTP {status}: {str(data)[:300]}")
    text = data["choices"][0]["message"]["content"] or ""
    usage = data.get("usage") or {}
    estimated = "prompt_tokens" not in usage
    return LLMResponse(
        text=text,
        prompt_tokens=usage.get("prompt_tokens") or estimate_tokens(" ".join(m["content"] for m in messages)),
        completion_tokens=usage.get("completion_tokens") or estimate_tokens(text),
        latency_ms=latency, usage_estimated=estimated,
        meta={"mode": "live", "retries": retries, "rate_limit_wait_s": round(waited, 1)})


# --------------------------------------------------------------------------- stub
def _stub(messages, max_tokens, temperature) -> LLMResponse:
    prompt = "\n".join(m["content"] for m in messages)
    if "CONTEXTE" in prompt:
        text = _stub_rag(prompt)
    else:
        text = "Réponse simulée (stub) : configurez LLM_MODE=live pour interroger un vrai modèle."
    completion = estimate_tokens(text)
    if max_tokens and completion > max_tokens:      # truncation, like a real model
        text = text[: max_tokens * 4]
        completion = max_tokens
    p_tok = estimate_tokens(prompt)
    latency = 150 + 0.05 * p_tok + 18 * completion  # simulated, no sleep
    return LLMResponse(text, p_tok, completion, latency, usage_estimated=True,
                       meta={"mode": "stub", "latency_simulated": True})


_STOP = set("le la les de des du un une et en à a au aux pour par sur est que qui quel quelle "
            "quels quelles je mon ma mes ce c cette il on ou se sa son d l y dans pas plus ne sous avec".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if w not in _STOP and len(w) > 1}


def _stub_rag(prompt: str) -> str:
    """Extractive answer from the first 3 chunks of the CONTEXTE block (simulated generation)."""
    question = prompt.split("QUESTION:")[-1].strip()
    chunks = re.findall(r"\[source \d+\](.*?)(?=\[source \d+\]|QUESTION:|$)", prompt, flags=re.S)[:3]
    q = _words(question)
    sentences = [s.strip() for c in chunks for s in re.split(r"(?<=[.!?])\s+", c) if s.strip()]
    scored = sorted(sentences, key=lambda s: -len(q & _words(s)))
    best = [s for s in scored[:2] if q & _words(s)]
    return " ".join(best) if best else "Je ne trouve pas l'information dans les documents fournis."
