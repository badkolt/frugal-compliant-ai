"""Step 4b - what does the context of a coding agent cost, and does it say what the tasks need?

    uv run python agent_lab/measure_context.py                  # every variant found
    uv run python agent_lab/measure_context.py my_context.md    # add your own file

Variants:
    A_paste_everything   README + requirements + all source code (generated here, the "just paste the repo" habit)
    B_long_handwritten   agent_lab/contexts/B_long_handwritten.md (a long, friendly, slightly stale file)
    AGENTS.md            the short, versioned context file at the project root (written in step 4b)

For each variant: tokens (estimated chars/4), coverage of the facts each task in
tasks.yaml needs, and the tokens re-sent over one week of team usage. A coding agent
sends its context file again with every turn of every conversation: a token saved in
the file is saved hundreds of times.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import yaml

from frugal import ROOT
from frugal.config import get
from frugal.llm_client import estimate_tokens
from frugal.trace import log_run

LAB = Path(__file__).resolve().parent


def paste_everything() -> str:
    files = [ROOT / "README.md", ROOT / "requirements.yaml", *sorted((ROOT / "src" / "frugal").glob("*.py")),
             *sorted((ROOT / "tests").glob("*.py"))]
    return "\n\n".join(f"### {f.relative_to(ROOT)}\n{f.read_text(encoding='utf-8')}" for f in files)


def variants(extra: list[str]) -> dict[str, str]:
    out = {"A_paste_everything": paste_everything()}
    for f in sorted((LAB / "contexts").glob("*.md")):
        out[f.stem] = f.read_text(encoding="utf-8")
    for f in [ROOT / "AGENTS.md", *map(Path, extra)]:
        if f.exists():
            out[f.name] = f.read_text(encoding="utf-8")
    return out


def covered(text: str, fact: dict) -> bool:
    return any(re.search(p, text, flags=re.I) for p in fact["patterns"])


def main(argv: list[str]) -> None:
    spec = yaml.safe_load((LAB / "tasks.yaml").read_text(encoding="utf-8"))
    facts, tasks, usage = spec["facts"], spec["tasks"], spec["usage"]
    turns_per_week = usage["developers"] * usage["conversations_per_dev_per_week"] * usage["turns_per_conversation"]
    budget_tokens = get("budgets.agent_context.max_tokens")
    min_cov = get("quality.agent_context.min_fact_coverage")

    rows, missing = [], {}
    for name, text in variants(argv).items():
        tokens = estimate_tokens(text)
        row = {"variant": name, "tokens": tokens}
        for tid, task in tasks.items():
            row[tid] = sum(covered(text, facts[f]) for f in task["needs"]) / len(task["needs"])
        row["coverage"] = min(row[t] for t in tasks)
        row["tokens_per_week"] = tokens * turns_per_week
        row["within_budget"] = tokens <= budget_tokens and row["coverage"] >= min_cov
        rows.append(row)
        missing[name] = [facts[f]["say"] for f in facts if not covered(text, facts[f])]

    df = pd.DataFrame(rows).set_index("variant")
    print(f"Usage: {turns_per_week:,} turns per week "
          f"({usage['developers']} devs x {usage['conversations_per_dev_per_week']} conversations "
          f"x {usage['turns_per_conversation']} turns). Tokens estimated (chars/4).\n")
    print(df.to_string(formatters={t: "{:.0%}".format for t in [*tasks, "coverage"]}
                       | {"tokens_per_week": "{:,}".format}))
    print(f"\nRequirement: <= {budget_tokens} tokens and every task covered at {min_cov:.0%}.")
    for name, miss in missing.items():
        if miss:
            print(f"\n{name} does not say:")
            print("\n".join(f"  - {m}" for m in miss))
    log_run("step4_agent_context", model="none", params={"usage": usage},
            metrics={n: {"tokens": int(r["tokens"]), "coverage": round(float(r["coverage"]), 2),
                         "tokens_per_week": int(r["tokens_per_week"])} for n, r in df.iterrows()})


if __name__ == "__main__":
    main(sys.argv[1:])
