"""Step 1 - data pipeline: per-customer payment-delay summary (input of the score).

Output ``customer_delay_summary``: customer_id, n_credits, n_payments, mean_delay_days,
max_delay_days, share_late_30, for customers whose CURRENT region (latest
``created_at``) is ``region``.

Business rules (fixed, checked by the tests):
- one row per customer_id, the latest ``created_at`` wins (defect D1);
- payments whose credit is unknown are dropped (D4);
- delay_days = max(0, paid_date or REF_DATE - due_date) (D3 gives negative raw delays);
- payments due after REF_DATE are excluded.

    uv run python -m frugal.pipeline --version slow            # the starting point
    uv run python -m frugal.pipeline --version fast            # the optimised version
    uv run python -m frugal.pipeline --compare                 # slow and fast outputs side by side
    uv run python -m cProfile -s cumtime -m frugal.pipeline --version slow --repeats 1
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from frugal import REF_DATE, ROOT, data_dir
from frugal.measure import duckdb_io, measure

REGION = "Corse"
REF = pd.Timestamp(REF_DATE)
COLS = ["customer_id", "n_credits", "n_payments", "mean_delay_days", "max_delay_days", "share_late_30"]


# --------------------------------------------------------------------------- slow (starting point)
def slow_pipeline(data: Path, region: str = REGION, timings: dict | None = None) -> pd.DataFrame:
    """The version found in the repository at the start of step 1. Same result, much more work.

    ``timings`` (optional dict) receives the seconds spent in each part, to show where the time goes.
    """
    t = {"1. read the 3 CSV files (all columns)": 0.0, "2. one query per customer (N+1)": 0.0,
         "3. delay computed row by row (apply)": 0.0, "4. the rest": 0.0}
    start = time.perf_counter()
    t0 = time.perf_counter()
    customers = pd.read_csv(data / "customers.csv", parse_dates=["created_at"])
    credits = pd.read_csv(data / "credits.csv", parse_dates=["start_date"])
    payments = pd.read_csv(data / "payments.csv", parse_dates=["due_date", "paid_date"])
    t["1. read the 3 CSV files (all columns)"] += time.perf_counter() - t0

    customers = customers.sort_values("created_at").drop_duplicates("customer_id", keep="last")

    con = duckdb.connect()
    con.register("customers", customers)
    con.register("credits", credits)
    con.register("payments", payments)
    cohort = con.execute("""
        SELECT DISTINCT *
        FROM customers c
        JOIN credits cr ON c.customer_id = cr.customer_id
        WHERE c.region = ?
    """, [region]).df()

    rows = []
    for cid in sorted(cohort["customer_id"].unique()):
        t0 = time.perf_counter()
        p = con.execute("""
            SELECT DISTINCT *
            FROM payments p
            JOIN credits cr ON p.credit_id = cr.credit_id
            WHERE cr.customer_id = ?
        """, [int(cid)]).df()
        t["2. one query per customer (N+1)"] += time.perf_counter() - t0
        p = p[p["due_date"] <= REF]
        if p.empty:
            continue
        t0 = time.perf_counter()
        p["delay_days"] = p.apply(
            lambda r: max(0, ((r["paid_date"] if pd.notna(r["paid_date"]) else REF) - r["due_date"]).days),
            axis=1)
        t["3. delay computed row by row (apply)"] += time.perf_counter() - t0
        rows.append({
            "customer_id": int(cid),
            "n_credits": p["credit_id"].nunique(),
            "n_payments": len(p),
            "mean_delay_days": p["delay_days"].mean(),
            "max_delay_days": p["delay_days"].max(),
            "share_late_30": (p["delay_days"] > 30).mean(),
        })
    con.close()
    t["4. the rest"] = time.perf_counter() - start - sum(t.values())
    if timings is not None:
        timings.update(t)
    return pd.DataFrame(rows, columns=COLS)


# --------------------------------------------------------------------------- fast (after step 1)
FAST_SQL = """
WITH cust AS (            -- D1: one row per customer, latest created_at wins
    SELECT customer_id, region
    FROM read_parquet('{d}/customers.parquet')
    QUALIFY row_number() OVER (PARTITION BY customer_id ORDER BY created_at DESC) = 1
),
cohort AS (SELECT customer_id FROM cust WHERE region = $region),
cred AS (                 -- filter before join
    SELECT credit_id, customer_id
    FROM read_parquet('{d}/credits.parquet')
    WHERE customer_id IN (SELECT customer_id FROM cohort)
),
pay AS (                  -- D4: orphans dropped by the inner join; D3: greatest(0, ...)
    SELECT c.customer_id, p.credit_id, p.due_date, p.paid_date,
           greatest(0, date_diff('day', p.due_date, coalesce(p.paid_date, DATE '{ref}'))) AS delay_days
    FROM read_parquet('{d}/payments.parquet') p
    JOIN cred c USING (credit_id)
    WHERE p.due_date <= DATE '{ref}'
)
SELECT customer_id,
       count(DISTINCT credit_id)      AS n_credits,
       count(*)                       AS n_payments,
       avg(delay_days)                AS mean_delay_days,
       max(delay_days)                AS max_delay_days,
       avg((delay_days > 30)::DOUBLE) AS share_late_30
FROM pay
GROUP BY customer_id
ORDER BY customer_id
"""

COHORT_PAYMENTS_SQL = FAST_SQL.split("SELECT customer_id,\n       count(")[0] + \
    "SELECT customer_id, credit_id, due_date, paid_date FROM pay"


REFERENCE_WORKLOAD_SQL = "SELECT count(*), avg(amount_due) FROM read_parquet('{d}/payments.parquet')"


def reference_workload(data: Path) -> None:
    """Fixed query run in the same job as the pipeline, to normalise the machine's speed (never edit it)."""
    con = duckdb.connect()
    con.execute(REFERENCE_WORKLOAD_SQL.format(d=data.as_posix())).fetchall()
    con.close()


def fast_pipeline(data: Path, region: str = REGION) -> pd.DataFrame:
    """Parquet + column projection, one set-based query, filter before join, no DISTINCT *."""
    regression = os.environ.get("FRUGAL_REGRESSION")   # step 3: inject a regression, see the guard fail
    con = duckdb.connect()
    if regression == "dedup":   # "simpler" dedup that forgets the business rule (latest created_at wins)
        sql = FAST_SQL.replace("""    SELECT customer_id, region
    FROM read_parquet('{d}/customers.parquet')
    QUALIFY row_number() OVER (PARTITION BY customer_id ORDER BY created_at DESC) = 1""",
                               """    SELECT DISTINCT customer_id, region FROM read_parquet('{d}/customers.parquet')""")
        df = con.execute(sql.format(d=data.as_posix(), ref=REF_DATE), {"region": region}).df()
        con.close()
        return df
    if regression == "apply":   # step 3: an innocent-looking "simplification"
        p = con.execute(COHORT_PAYMENTS_SQL.format(d=data.as_posix(), ref=REF_DATE), {"region": region}).df()
        con.close()
        p["delay_days"] = p.apply(
            lambda r: max(0, ((r["paid_date"] if pd.notna(r["paid_date"]) else REF) - r["due_date"]).days),
            axis=1)
        out = p.groupby("customer_id").agg(
            n_credits=("credit_id", "nunique"), n_payments=("credit_id", "size"),
            mean_delay_days=("delay_days", "mean"), max_delay_days=("delay_days", "max"),
            share_late_30=("delay_days", lambda d: (d > 30).mean())).reset_index()
        return out[COLS]
    df = con.execute(FAST_SQL.format(d=data.as_posix(), ref=REF_DATE), {"region": region}).df()
    con.close()
    return df


build_summary = fast_pipeline   # the version the rest of the solution uses


# --------------------------------------------------------------------------- reference and helpers
def reference_summary(data: Path, region: str = REGION) -> pd.DataFrame:
    """Independent implementation of the business rules, used by the tests (never optimise it)."""
    con = duckdb.connect(str(data / "frugal.duckdb"), read_only=True)
    df = con.execute(f"""
        WITH cust AS (
            SELECT customer_id, arg_max(region, created_at) AS region FROM customers GROUP BY 1
        ), p AS (
            SELECT cr.customer_id, p.credit_id,
                   greatest(0, date_diff('day', p.due_date, coalesce(p.paid_date, DATE '{REF_DATE}'))) AS d
            FROM payments p JOIN credits cr ON cr.credit_id = p.credit_id
            WHERE p.due_date <= DATE '{REF_DATE}'
        )
        SELECT p.customer_id, count(DISTINCT credit_id) n_credits, count(*) n_payments,
               avg(d) mean_delay_days, max(d) max_delay_days,
               avg(CASE WHEN d > 30 THEN 1.0 ELSE 0 END) share_late_30
        FROM p JOIN cust USING (customer_id) WHERE cust.region = ?
        GROUP BY 1 ORDER BY 1
    """, [region]).df()
    con.close()
    return df


def max_abs_diff(out: pd.DataFrame, ref: pd.DataFrame) -> float:
    """inf when rows differ, else the largest absolute difference over all metric columns."""
    out = out[COLS].sort_values("customer_id").reset_index(drop=True)
    ref = ref[COLS].sort_values("customer_id").reset_index(drop=True)
    if len(out) != len(ref) or not (out["customer_id"].to_numpy() == ref["customer_id"].to_numpy()).all():
        return float("inf")
    return float(max(np.max(np.abs(out[c].to_numpy(float) - ref[c].to_numpy(float))) for c in COLS[1:]))


def explain_diff(out: pd.DataFrame, ref: pd.DataFrame) -> list[str]:
    """Human-readable reasons why ``out`` differs from the reference (empty when identical)."""
    extra = sorted(set(out["customer_id"]) - set(ref["customer_id"]))
    missing = sorted(set(ref["customer_id"]) - set(out["customer_id"]))
    lines = []
    if extra:
        lines.append(f"{len(extra)} customers that should NOT be there, e.g. {extra[:5]}")
    if missing:
        lines.append(f"{len(missing)} customers missing, e.g. {missing[:5]}")
    if not lines:
        m = out[COLS].merge(ref[COLS], on="customer_id", suffixes=("", "_ref"))
        for c in COLS[1:]:
            bad = int((~np.isclose(m[c].astype(float), m[c + "_ref"].astype(float), atol=1e-9)).sum())
            if bad:
                lines.append(f"{bad} customers with a different {c}")
    return lines


def compare_saved(folder: Path) -> None:
    """Show the saved slow and fast outputs side by side: same customers, same numbers?"""
    paths = {v: folder / f"summary_{v}.csv" for v in ("slow", "fast")}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        raise SystemExit(f"run both versions first, missing: {missing}")
    slow, fast = (pd.read_csv(paths[v]) for v in ("slow", "fast"))
    both = slow.merge(fast, on="customer_id", how="outer", suffixes=("_slow", "_fast"), indicator=True)
    same = both["_merge"] == "both"
    for c in COLS[1:]:
        same &= np.isclose(both[f"{c}_slow"], both[f"{c}_fast"], atol=1e-9)
    cols = ["customer_id"] + [f"{c}_{v}" for c in ("n_payments", "mean_delay_days", "share_late_30") for v in ("slow", "fast")]
    print("Same customers, same numbers? First 5 customers, slow vs fast:\n")
    print(both[cols].head(5).round(3).to_string(index=False))
    print(f"\nIdentical rows: {int(same.sum()):,} / {len(both):,} "
          f"({'IDENTICAL' if same.all() else 'DIFFERENT'})")


def reads(version: str, data: Path, region: str = REGION) -> dict[str, int]:
    """Rows and bytes read from storage: the "rows read" proxy of step 1."""
    if version == "slow":   # pandas reads every row and column of the three CSV exports
        tables = json.loads((data / "manifest.json").read_text())["tables"]
        return {"rows_scanned": sum(tables[t] for t in ("customers", "credits", "payments")),
                "bytes_read": sum((data / f"{t}.csv").stat().st_size for t in ("customers", "credits", "payments"))}
    con = duckdb.connect()
    io = duckdb_io(con, FAST_SQL.format(d=data.as_posix(), ref=REF_DATE), {"region": region})
    con.close()
    return io


def main(argv: list[str] | None = None) -> None:
    from frugal.trace import log_run

    ap = argparse.ArgumentParser(description="Step 1 - measure the delay-summary pipeline")
    ap.add_argument("--version", choices=["slow", "fast"], default="fast")
    ap.add_argument("--region", default=REGION)
    ap.add_argument("--repeats", type=int, default=None, help="default: 1 for slow, 5 for fast")
    ap.add_argument("--no-trace", action="store_true")
    ap.add_argument("--compare", action="store_true", help="compare the saved slow and fast outputs")
    args = ap.parse_args(argv)
    data = data_dir()
    out_dir = ROOT / "results"
    if args.compare:
        return compare_saved(out_dir)
    fn = slow_pipeline if args.version == "slow" else fast_pipeline
    repeats = args.repeats or (1 if args.version == "slow" else 5)

    timings: dict = {}
    run = (lambda: slow_pipeline(data, args.region, timings)) if args.version == "slow" else (lambda: fn(data, args.region))
    m = measure(run, repeats=repeats, warmup=0 if repeats == 1 else 1, track_memory=args.version == "fast")
    io = reads(args.version, data, args.region)
    ref = reference_summary(data, args.region)
    diff = max_abs_diff(m.result, ref)
    same = diff <= 1e-9
    out_dir.mkdir(exist_ok=True)
    out_csv = out_dir / f"summary_{args.version}.csv"
    m.result.to_csv(out_csv, index=False)

    print(f"OUTPUT - one row per customer ({len(m.result):,} customers), first 5:")
    print(m.result.head(5).round(3).to_string(index=False))
    print(f"   -> {out_csv.relative_to(ROOT)}")
    mem = f", peak Python memory {m.peak_mb:.1f} MB" if args.version == "fast" else ""
    print(f"\nCOST ({args.version})")
    print(f"   time   : median {m.median_s:.3f} s over {repeats} run(s){mem}")
    print(f"   read   : {io['rows_scanned']:,} rows, {io['bytes_read'] / 1e6:,.0f} MB")
    if timings:
        total = sum(timings.values())
        print("   where the time goes (last run):")
        for part, sec in timings.items():
            print(f"      {part:<40} {sec:6.2f} s  {sec / total:4.0%}")
    print(f"\nQUALITY - compared with an independent reference implementation ({len(ref):,} customers)")
    print(f"   same result as the reference: {'YES' if same else 'NO'} (max abs diff {diff:.1e})")
    for line in explain_diff(m.result, ref):
        print(f"   ! {line}")
    if not args.no_trace:
        log_run("step1_pipeline", model="none",
                params={"version": args.version, "region": args.region, "repeats": repeats},
                metrics={"median_s": round(m.median_s, 4), "p90_s": round(m.p90_s, 4),
                         "peak_py_mb": round(m.peak_mb, 1) if args.version == "fast" else None,
                         **io, "n_customers": len(m.result), "same_as_reference": same})
        print("\n   -> logged in trace/runs.jsonl")


if __name__ == "__main__":
    main()
