"""Step 4a - evaluate the adviser assistant (a RAG we cannot open) and spend fewer tokens.

    uv run python -m frugal.blackbox_rag                        # terminal 1 (else started automatically)
    uv run python -m frugal.rag_eval --formulation vague        # how advisers ask today
    uv run python -m frugal.rag_eval --formulation all          # vague / precise / precise+filter / +small top_k

For each golden question: is the expected document among the sources (hit)? which
key facts are in the answer? how many prompt tokens? Diagnosis:
    ok          hit and every key fact found
    retrieval   expected document not among the sources -> reword, use the documents' vocabulary
    generation  document found, fact missing -> fewer / better chunks, narrower question

Every answer is logged to ``trace/rag_answers.jsonl`` (question, filters, sources,
document versions, answer, tokens): we can explain an answer later.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from frugal import ROOT, data_dir
from frugal.rag_client import ask, ensure_server, norm
from frugal.trace import TRACE_DIR, log_run

ANSWERS = TRACE_DIR / "rag_answers.jsonl"
FORMULATIONS = ["vague", "precise", "precise_filter", "precise_filter_small_k"]


def golden() -> list[dict]:
    return json.loads((data_dir() / "rag_docs" / "golden_questions.json").read_text(encoding="utf-8"))


def diagnose(hit: bool, facts_found: float) -> str:
    if not hit:
        return "retrieval"
    return "ok" if facts_found == 1 else "generation"


def query_for(q: dict, formulation: str, small_k: int) -> tuple[str, dict, int | None]:
    if os.environ.get("FRUGAL_REGRESSION") == "top_k":   # step 3/4: "more context can't hurt"
        small_k = 12
    if formulation == "vague":
        return q["question_vague"], {}, None
    if formulation == "precise":
        return q["question_precise"], {}, None
    if formulation == "precise_filter":
        return q["question_precise"], q["filters"], None
    return q["question_precise"], q["filters"], small_k


def run_one(q: dict, formulation: str, small_k: int, ask_fn=ask, log: Path | None = ANSWERS) -> dict:
    question, filters, top_k = query_for(q, formulation, small_k)
    r = ask_fn(question, filters, top_k)
    doc_ids = [s["doc_id"] for s in r["sources"]]
    found = [f for f in q["key_facts"] if norm(f) in norm(r["answer"])]
    hit = any(d in doc_ids for d in q["expected_doc_ids"])
    facts = round(len(found) / len(q["key_facts"]), 2)
    if log is not None:   # compliance: everything needed to explain this answer later
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "qid": q["qid"], "question": question, "filters": filters, "top_k": top_k or "server default",
                "sources": [s["chunk_id"] for s in r["sources"]],
                "document_versions": {s["doc_id"]: s["updated"] for s in r["sources"]},
                "answer": r["answer"], "prompt_tokens": r["usage"].get("prompt_tokens"),
                "usage_estimated": r["usage"].get("estimated", False)}, ensure_ascii=False) + "\n")
    return {"qid": q["qid"], "formulation": formulation, "hit": hit, "facts_found": facts,
            "diagnosis": diagnose(hit, facts), "prompt_tokens": r["usage"].get("prompt_tokens"),
            "latency_ms": r["latency_ms"], "n_sources": len(doc_ids), "sources": " ".join(doc_ids)}


def summarise(grid: pd.DataFrame) -> pd.DataFrame:
    """Per formulation. tokens_per_ok = all prompt tokens spent / answers that were ok (cost per useful answer)."""
    s = grid.groupby("formulation", sort=False).agg(
        hit_rate=("hit", "mean"), key_facts=("facts_found", "mean"),
        ok=("diagnosis", lambda d: (d == "ok").mean()),
        prompt_tokens_mean=("prompt_tokens", "mean"), prompt_tokens_max=("prompt_tokens", "max"),
        tokens_total=("prompt_tokens", "sum"), n_ok=("diagnosis", lambda d: int((d == "ok").sum())))
    s["tokens_per_ok"] = (s.tokens_total / s.n_ok.where(s.n_ok > 0)).round(0)
    return s.drop(columns=["tokens_total", "n_ok"])


def main(argv: list[str] | None = None) -> None:
    from frugal.config import get

    ap = argparse.ArgumentParser(description="Step 4a - evaluate the black-box RAG")
    ap.add_argument("--formulation", choices=FORMULATIONS + ["all"], default="all")
    ap.add_argument("--top-k", type=int, default=None, help="small top_k (default from requirements.yaml)")
    args = ap.parse_args(argv)
    small_k = args.top_k or int(get("budgets.rag.default_top_k"))
    ensure_server()
    forms = FORMULATIONS if args.formulation == "all" else [args.formulation]
    grid = pd.DataFrame([run_one(q, f, small_k) for f in forms for q in golden()])
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    grid.to_csv(out / "rag_grid.csv", index=False)

    wide = grid.pivot(index="qid", columns="formulation", values="diagnosis")[forms]
    print(wide.to_string(), "\n")
    summary = summarise(grid)
    print(summary.round(2).to_string(), "\n")

    best = summary.index[-1]
    s = summary.loc[best]
    checks = {
        "hit_rate": (s.hit_rate, ">=", get("quality.rag.min_hit_rate")),
        "key_facts": (s.key_facts, ">=", get("quality.rag.min_key_facts_found")),
        "prompt_tokens_mean": (s.prompt_tokens_mean, "<=", get("budgets.rag.max_prompt_tokens_mean")),
        "prompt_tokens_max": (s.prompt_tokens_max, "<=", get("budgets.rag.max_prompt_tokens_per_question")),
    }
    for name, (value, op, threshold) in checks.items():
        ok = value >= threshold if op == ">=" else value <= threshold
        print(f"[{'OK' if ok else 'KO'}] {best}: {name} = {value:.2f} (requirement {op} {threshold})")
    log_run("step4_rag", model="blackbox_rag", params={"formulations": forms, "small_top_k": small_k},
            metrics={f: {k: (None if pd.isna(v) else round(float(v), 3)) for k, v in summary.loc[f].items()}
                     for f in summary.index},
            answers_log=str(ANSWERS.relative_to(ROOT)))
    print("-> results/rag_grid.csv, trace/rag_answers.jsonl, trace/runs.jsonl")


if __name__ == "__main__":
    main()
