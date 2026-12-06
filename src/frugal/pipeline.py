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
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from frugal import REF_DATE, ROOT, data_dir
from frugal.measure import measure

REGION = "Corse"
REF = pd.Timestamp(REF_DATE)
COLS = ["customer_id", "n_credits", "n_payments", "mean_delay_days", "max_delay_days", "share_late_30"]
SOURCES = ("customers", "credits", "payments")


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
    cohort = customers[customers["region"] == region].merge(credits, on="customer_id")

    rows = []
    for cid in sorted(cohort["customer_id"].unique()):
        t0 = time.perf_counter()
        # one "query" per customer: every call goes through the 5.6 million payments again
        p = payments.merge(credits[credits["customer_id"] == cid], on="credit_id")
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
    t["4. the rest"] = time.perf_counter() - start - sum(t.values())
    if timings is not None:
        timings.update(t)
    return pd.DataFrame(rows, columns=COLS)


# --------------------------------------------------------------------------- fast (after step 1)
# Same rules, three habits: read only the needed columns (Parquet), filter at the source
# BEFORE joining, compute on whole columns in one pass (no loop, no apply).
READ_COLUMNS = {"customers": ["customer_id", "region", "created_at"],
                "credits": ["credit_id", "customer_id"],
                "payments": ["credit_id", "due_date", "paid_date"]}


def fast_read(data: Path, region: str = REGION, dedup: str = "latest") -> dict[str, pa.Table]:
    """The three reads of the fast pipeline: projected columns, filters pushed to the Parquet reader."""
    customers = ds.dataset(data / "customers.parquet")
    # only a customer with at least one record in the region can have it as CURRENT region
    candidates = customers.to_table(columns=["customer_id"], filter=pc.field("region") == region)
    cust = customers.to_table(columns=READ_COLUMNS["customers"],
                              filter=pc.field("customer_id").isin(candidates["customer_id"])).to_pandas()
    if dedup == "latest":       # D1: one row per customer, latest created_at wins
        cust = cust.sort_values("created_at").drop_duplicates("customer_id", keep="last")
    else:                       # step 1 "your turn": a "simpler" dedup that forgets the business rule
        cust = cust[["customer_id", "region"]].drop_duplicates()
    cohort = pa.array(cust.loc[cust["region"] == region, "customer_id"].to_numpy())
    cred = ds.dataset(data / "credits.parquet").to_table(
        columns=READ_COLUMNS["credits"], filter=pc.field("customer_id").isin(cohort))
    pay = ds.dataset(data / "payments.parquet").to_table(
        columns=READ_COLUMNS["payments"],
        filter=pc.field("credit_id").isin(cred["credit_id"])          # D4: orphans never match
        & (pc.field("due_date") <= pa.scalar(REF.to_datetime64(), pa.timestamp("us"))))
    return {"customers": pa.Table.from_pandas(cust, preserve_index=False), "credits": cred, "payments": pay}


def fast_pipeline(data: Path, region: str = REGION) -> pd.DataFrame:
    """Parquet + column projection, filter before join, one vectorised pass, no loop."""
    regression = os.environ.get("FRUGAL_REGRESSION")   # step 3: inject a regression, see the guard fail
    t = fast_read(data, region, dedup="distinct" if regression == "dedup" else "latest")
    p = t["payments"].to_pandas().merge(t["credits"].to_pandas(), on="credit_id")
    if regression == "apply":   # step 3: an innocent-looking "simplification"
        p["delay_days"] = p.apply(
            lambda r: max(0, ((r["paid_date"] if pd.notna(r["paid_date"]) else REF) - r["due_date"]).days),
            axis=1)
    else:                       # D3: a delay is never negative; unpaid counts until REF_DATE
        p["delay_days"] = (p["paid_date"].fillna(REF) - p["due_date"]).dt.days.clip(lower=0)
    p["late_30"] = (p["delay_days"] > 30).astype(float)
    out = p.groupby("customer_id").agg(
        n_credits=("credit_id", "nunique"), n_payments=("credit_id", "size"),
        mean_delay_days=("delay_days", "mean"), max_delay_days=("delay_days", "max"),
        share_late_30=("late_30", "mean")).reset_index()
    return out[COLS]


build_summary = fast_pipeline   # the version the rest of the solution uses


def reference_workload(data: Path) -> None:
    """Fixed read run in the same job as the pipeline, to normalise the machine's speed (never edit it)."""
    t = pq.read_table(data / "payments.parquet", columns=["credit_id", "due_date", "paid_date", "amount_due"])
    pc.mean(t["amount_due"]).as_py(), pc.max(t["due_date"]).as_py(), pc.count(t["paid_date"]).as_py()


# --------------------------------------------------------------------------- reference and helpers
REFERENCE_SQL = f"""
WITH cust AS (            -- latest record of each customer
    SELECT customer_id, region FROM (
        SELECT customer_id, region,
               row_number() OVER (PARTITION BY customer_id ORDER BY created_at DESC) AS rn
        FROM customers) WHERE rn = 1
), p AS (
    SELECT cr.customer_id, p.credit_id,
           max(0, CAST(julianday(coalesce(p.paid_date, '{REF_DATE}')) - julianday(p.due_date) AS INTEGER)) AS d
    FROM payments p JOIN credits cr ON cr.credit_id = p.credit_id
    WHERE p.due_date <= '{REF_DATE}' AND cr.customer_id IN (SELECT customer_id FROM cust WHERE region = ?)
)
SELECT customer_id, count(DISTINCT credit_id) AS n_credits, count(*) AS n_payments,
       avg(d) AS mean_delay_days, max(d) AS max_delay_days,
       avg(CASE WHEN d > 30 THEN 1.0 ELSE 0 END) AS share_late_30
FROM p GROUP BY customer_id ORDER BY customer_id
"""


def reference_summary(data: Path, region: str = REGION) -> pd.DataFrame:
    """Independent implementation of the business rules in plain SQL (SQLite), used by the tests.
    Never optimise it: its only job is to be obviously right."""
    con = sqlite3.connect(f"file:{(data / 'frugal.sqlite').as_posix()}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(REFERENCE_SQL, con, params=[region])
    finally:
        con.close()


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
    """Rows and bytes read from storage: the "rows read" proxy of step 1.

    slow: pandas parses every row and column of the three CSV exports.
    fast: rows the Parquet reader hands back after its filters, and the compressed size of the
    columns it had to open (Parquet metadata). Deterministic: the same on every machine.
    """
    if version == "slow":
        tables = json.loads((data / "manifest.json").read_text())["tables"]
        return {"rows_scanned": sum(tables[t] for t in SOURCES),
                "bytes_read": sum((data / f"{t}.csv").stat().st_size for t in SOURCES)}
    rows = sum(t.num_rows for t in fast_read(data, region).values())
    nbytes = 0
    for name, cols in READ_COLUMNS.items():
        meta = pq.ParquetFile(data / f"{name}.parquet").metadata
        for rg in range(meta.num_row_groups):
            for c in range(meta.num_columns):
                col = meta.row_group(rg).column(c)
                if col.path_in_schema in cols:
                    nbytes += col.total_compressed_size
    return {"rows_scanned": rows, "bytes_read": nbytes}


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
