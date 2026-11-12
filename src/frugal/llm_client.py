"""Live / stub LLM client (OpenAI-compatible chat completions).

Environment:
    LLM_MODE      live | stub (default stub)
    LLM_BASE_URL  e.g. https://llm.internal/v1   (live only)
    LLM_MODEL     model name                      (live only)
    LLM_API_KEY   bearer token                    (live only)

The STUB is deterministic and offline. It exists to rehearse the demo without the
internal API, NOT to predict the real model's quality:
- token counts are estimated as characters / 4 (``usage.estimated = True``);
- latency is simulated from token counts (no real sleep), ``latency_simulated = True``;
- for RAG prompts it answers extractively from the first 3 context chunks only.

Every response says which mode produced it (``meta["mode"]``): keep it in the traces.
"""

from __future__ import annotations

import os
import re
import time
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
def _live(messages, max_tokens, temperature, response_format) -> LLMResponse:
    import httpx  # optional dependency: `uv sync --extra live`

    body: dict[str, Any] = {"model": os.environ["LLM_MODEL"], "messages": messages,
                            "temperature": temperature}
    if max_tokens:
        body["max_tokens"] = max_tokens
    if response_format:
        body["response_format"] = response_format
    headers = {"Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}"}
    url = os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    t0 = time.perf_counter()
    r = httpx.post(url, json=body, headers=headers, timeout=60)
    if r.status_code == 400 and response_format:  # structured output unsupported: degrade
        body.pop("response_format")
        r = httpx.post(url, json=body, headers=headers, timeout=60)
    r.raise_for_status()
    latency = (time.perf_counter() - t0) * 1000
    data = r.json()
    text = data["choices"][0]["message"]["content"] or ""
    usage = data.get("usage") or {}
    estimated = "prompt_tokens" not in usage
    return LLMResponse(
        text=text,
        prompt_tokens=usage.get("prompt_tokens") or estimate_tokens(" ".join(m["content"] for m in messages)),
        completion_tokens=usage.get("completion_tokens") or estimate_tokens(text),
        latency_ms=latency, usage_estimated=estimated, meta={"mode": "live"})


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
