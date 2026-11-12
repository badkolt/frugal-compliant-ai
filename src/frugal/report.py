"""Step 5 - the numbers for ``fiche.md``, read from the run log (never typed by hand).

    uv run python -m frugal.report

For each step, the last logged run: what it cost, what quality it reached, against the
thresholds of ``requirements.yaml``, and whether a named person validated it.
"""

from __future__ import annotations

from frugal.config import get
from frugal.trace import data_version, last_run, read_runs, validations


def _fmt(run: dict | None) -> str:
    if run is None:
        return "  (no run logged yet)"
    v = validations().get(run["run_id"])
    who = v or "NOT VALIDATED -> uv run python -m frugal.trace validate <run_id> --by \"Name, role\""
    return f"  run {run['run_id']} | code {run['code_version']} | data {run['data_version']}\n  validated by: {who}"


def _check(label: str, value: float | None, op: str, threshold: float) -> str:
    if value is None:
        return f"  [ ? ] {label}: not measured"
    ok = value <= threshold if op == "<=" else value >= threshold
    return f"  [{'OK' if ok else 'KO'}] {label}: {value:,.3g} ({op} {threshold:,})"


def main() -> None:
    print(f"Run log: {len(read_runs())} runs, current data version {data_version()}\n")

    print("1. Development - delay-summary pipeline")
    slow, fast = None, None
    for r in reversed(read_runs()):
        if r["step"] == "step1_pipeline":
            v = r["params"]["version"]
            slow = slow or (r if v == "slow" else None)
            fast = fast or (r if v == "fast" else None)
    if slow and fast:
        s, f = slow["metrics"], fast["metrics"]
        print(f"  before: {s['median_s']:.2f} s, {s['rows_scanned']:,} rows read, {s['bytes_read'] / 1e6:,.0f} MB")
        print(f"  after : {f['median_s']:.3f} s, {f['rows_scanned']:,} rows read, {f['bytes_read'] / 1e6:,.0f} MB")
        print(f"  gain  : {s['median_s'] / f['median_s']:,.0f}x faster, "
              f"{s['rows_scanned'] / max(f['rows_scanned'], 1):,.0f}x fewer rows read, "
              f"same result: {f['same_as_reference']}")
    print(_fmt(fast))

    print("\n2. ML model - default-risk score")
    base, m = last_run("step2_baseline"), last_run("step2_model")
    if base:
        print(f"  starting point: {base['model']} {base['metrics']['n_features']} features, random split, "
              f"Gini {base['metrics']['gini']:.3f} (inflated: leak + random split)")
    if m:
        x = m["metrics"]
        print(f"  chosen: {m['model']} {m['params']['config']}, {len(m['params']['features'])} features")
        print(_check("Gini out-of-time", x["gini"], ">=", get("quality.score.min_gini_oot")))
        print(_check("Brier", x["brier"], "<=", get("quality.score.max_brier")))
        print(_check("fit time (s)", x["fit_s"], "<=", get("budgets.score.max_fit_s")))
        print(f"  vs reference (all rows, all features): Gini {x['reference_gini']:.3f}, "
              f"fit {x['reference_fit_s']:.2f} s -> {x['fit_ratio_ref_vs_chosen']}x less fit time")
        print(f"  excluded: {m.get('excluded_features')}")
    print(_fmt(m))

    print("\n3. Guard - `uv run pytest -m perf` (run it; budgets in requirements.yaml)")

    print("\n4a. Adviser assistant (RAG)")
    r = last_run("step4_rag")
    if r:
        for form, x in r["metrics"].items():
            print(f"  {form:<24} hit {x['hit_rate']:.2f} | facts {x['key_facts']:.2f} | "
                  f"{x['prompt_tokens_mean']:.0f} prompt tokens/question | tokens per ok answer {x['tokens_per_ok']}")
    print(_fmt(r))

    print("\n4b. Coding agent context")
    a = last_run("step4_agent_context")
    if a:
        for name, x in a["metrics"].items():
            print(f"  {name:<22} {x['tokens']:>7,} tokens | coverage {x['coverage']:.0%} | "
                  f"{x['tokens_per_week']:>12,} tokens/week")
    print(_fmt(a))


if __name__ == "__main__":
    main()
