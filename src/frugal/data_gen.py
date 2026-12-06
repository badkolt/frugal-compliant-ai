"""Synthetic data generator for the frugal AI workshop (fictional "Acme Crédit").

Usage::

    uv run python -m frugal.data_gen --scale 1             # everything (~1 min, ~2 GB RAM, ~1 GB on disk)
    uv run python -m frugal.data_gen --scale 0.2 --only relational

Writes the relational tables three times: Parquet (columnar, read by the fast pipeline),
CSV (what an extraction often delivers; the step-1 starting pipeline reads them, slowly on
purpose) and ``data/frugal.sqlite`` (a SQL database for ``frugal.sql`` and the reference); and
``data/manifest.json`` (seed, scale, row counts) from which ``data_version`` is derived.

Injected defects: D1 duplicated customer ids, D2 NULL incomes, D3 payments far
before their due date, D4 orphan payments, D6 a leaky feature in the scoring
table, D7 two versions of one procedure in the RAG corpus.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import sqlite3

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from frugal import REF_DATE, SEED, data_dir
from frugal.trace import data_version, write_manifest

PARTS = ["relational", "scoring", "rag"]

REGIONS = {  # skewed distribution, 13 metropolitan regions
    "Île-de-France": 0.19, "Auvergne-Rhône-Alpes": 0.12, "Nouvelle-Aquitaine": 0.09,
    "Occitanie": 0.09, "Hauts-de-France": 0.09, "Grand Est": 0.08,
    "Provence-Alpes-Côte d'Azur": 0.08, "Pays de la Loire": 0.06, "Bretagne": 0.05,
    "Normandie": 0.05, "Bourgogne-Franche-Comté": 0.04, "Centre-Val de Loire": 0.04,
    "Corse": 0.02,
}
EMPLOYMENT = {"cdi": 0.55, "cdd": 0.10, "independant": 0.09, "retraite": 0.18,
              "sans_emploi": 0.05, "etudiant": 0.03}
PRODUCTS = {  # name: (share, log-amount mean, durations)
    "pret_personnel": (0.35, 9.0, [24, 36, 48, 60]),
    "auto": (0.20, 9.6, [36, 48, 60, 72, 84]),
    "travaux": (0.12, 9.3, [24, 36, 48, 60]),
    "revolving": (0.25, 7.6, [12, 24]),
    "rachat_credits": (0.08, 10.2, [60, 72, 84]),
}
EXTRACTION_END = np.datetime64("2026-03-31")


# --------------------------------------------------------------------------- relational
def gen_relational(rng: np.random.Generator, scale: float) -> dict[str, pd.DataFrame]:
    """customers / credits / payments with defects D1 (dup ids), D3 (negative delays),
    D4 (orphan payments). D2 (NULL income) is also present in customers."""
    n_cust = int(200_000 * scale)
    n_cred = int(300_000 * scale)

    # customers
    ids = np.arange(1, n_cust + 1)
    income = np.round(np.exp(rng.normal(7.7, 0.45, n_cust)), 0)
    employment = rng.choice(list(EMPLOYMENT), n_cust, p=list(EMPLOYMENT.values()))
    customers = pd.DataFrame({
        "customer_id": ids,
        "birth_year": rng.integers(1945, 2004, n_cust),
        "region": rng.choice(list(REGIONS), n_cust, p=list(REGIONS.values())),
        "income_band": pd.cut(income, [0, 1500, 2500, 4000, np.inf],
                              labels=["<1500", "1500-2500", "2500-4000", ">4000"]).astype(str),
        "income_monthly": income,
        "employment": employment,
        "created_at": np.datetime64("2012-01-01") + rng.integers(0, 4930, n_cust).astype("timedelta64[D]"),
    })
    null_inc = rng.random(n_cust) < 0.05                      # D2
    customers.loc[null_inc, "income_monthly"] = np.nan
    customers.loc[null_inc, "income_band"] = "inconnu"
    # D1: 1 % duplicated ids, different created_at, region changed half of the time
    dup = customers.sample(frac=0.01, random_state=int(rng.integers(1e9))).copy()
    dup["created_at"] = dup["created_at"] + pd.to_timedelta(rng.integers(-900, 900, len(dup)), unit="D")
    moved = rng.random(len(dup)) < 0.5
    dup.loc[moved, "region"] = rng.choice(list(REGIONS), moved.sum(), p=list(REGIONS.values()))
    customers = pd.concat([customers, dup]).sample(frac=1, random_state=int(rng.integers(1e9)))
    customers = customers.reset_index(drop=True)

    # customer latent risk (used for credits / payments behaviour)
    risk_c = rng.normal(0, 1, n_cust) + np.where(np.isin(employment, ["sans_emploi", "cdd"]), 0.7, 0)

    # credits
    prod_names = list(PRODUCTS)
    product = rng.choice(prod_names, n_cred, p=[PRODUCTS[p][0] for p in prod_names])
    cust_of = rng.integers(1, n_cust + 1, n_cred)
    log_mu = np.array([PRODUCTS[p][1] for p in product])
    amount = np.round(np.exp(rng.normal(log_mu, 0.45)), -1)
    duration = np.array([rng.choice(PRODUCTS[p][2]) for p in product])
    rate = np.round(np.where(product == "revolving", rng.uniform(0.15, 0.21, n_cred),
                             rng.uniform(0.025, 0.09, n_cred)), 4)
    start = np.datetime64("2023-01-01") + rng.integers(0, 1095, n_cred).astype("timedelta64[D]")
    risk = risk_c[cust_of - 1] + rng.normal(0, 0.5, n_cred)
    is_default = rng.random(n_cred) < 1 / (1 + np.exp(-(-3.6 + 1.2 * risk)))
    start_m = start.astype("datetime64[M]")
    months_avail = (EXTRACTION_END.astype("datetime64[M]") - start_m).astype(int)
    n_pay = np.clip(np.minimum(duration, months_avail), 1, None)
    end_m = start_m + duration.astype("timedelta64[M]")
    status = np.where(is_default, "defaut",
                      np.where(end_m <= EXTRACTION_END.astype("datetime64[M]"), "solde", "en_cours"))
    credits = pd.DataFrame({
        "credit_id": np.arange(1, n_cred + 1), "customer_id": cust_of, "product": product,
        "amount": amount, "duration_months": duration, "rate": rate,
        "start_date": start, "status": status,
    })

    # payments: one per month, vectorised
    total = int(n_pay.sum())
    ci = np.repeat(np.arange(n_cred), n_pay)
    k = np.arange(total) - np.repeat(np.cumsum(n_pay) - n_pay, n_pay) + 1
    day = (start - start_m.astype("datetime64[D]")).astype(int)
    due = (start_m[ci] + k.astype("timedelta64[M]")).astype("datetime64[D]") \
        + np.minimum(day[ci], 27).astype("timedelta64[D]")
    r_m = rate / 12
    installment = np.round(amount * r_m / (1 - (1 + r_m) ** (-duration)), 2)

    p_late = 1 / (1 + np.exp(-(-2.2 + 0.9 * risk[ci])))
    u = rng.random(total)
    delay = np.where(u < p_late,
                     np.ceil(rng.exponential(np.where(rng.random(total) < 0.15, 60, 9))),
                     -rng.integers(0, 6, total)).astype(int)
    paid = due + delay.astype("timedelta64[D]")
    paid_null = np.zeros(total, dtype=bool)
    # defaulted credits stop paying after a random installment
    stop_k = np.where(is_default, rng.integers(3, 40, n_cred), 10_000)
    paid_null |= k > stop_k[ci]
    paid_null |= (due > np.datetime64(REF_DATE)) & (rng.random(total) < 0.5)
    paid_null |= paid > EXTRACTION_END
    # D3: 0.3 % paid far before due date
    d3 = (rng.random(total) < 0.003) & ~paid_null
    paid = np.where(d3, due - rng.integers(150, 400, total).astype("timedelta64[D]"), paid)
    amount_due = installment[ci]
    amount_paid = np.where(paid_null, 0.0,
                           np.where(rng.random(total) < 0.02, np.round(amount_due * 0.5, 2), amount_due))
    credit_id = ci + 1
    d4 = rng.random(total) < 0.005                             # D4: orphans
    credit_id = np.where(d4, n_cred + rng.integers(1, 100_000, total), credit_id)
    payments = pd.DataFrame({
        "payment_id": np.arange(1, total + 1), "credit_id": credit_id, "due_date": due,
        "paid_date": pd.Series(paid).where(~paid_null), "amount_due": amount_due,
        "amount_paid": amount_paid,
    })
    return {"customers": customers, "credits": credits, "payments": payments}


# --------------------------------------------------------------------------- scoring (step 2)
INFORMATIVE = ["debt_to_income", "n_late_payments_12m", "utilization_rate", "tenure_months",
               "income_stability", "n_credit_inquiries_6m", "revolving_share",
               "age_oldest_credit", "savings_ratio", "income_monthly"]


def gen_scoring(rng: np.random.Generator, n: int = 300_000,
                leak_name: str = "collections_flag_days") -> pd.DataFrame:
    """80 features: 10 informative (+3 interactions), 20 near-duplicates, 49 noise,
    1 leak (D6). D2: 5 % NULL ``income_monthly``. Target ``default_12m`` ~6 %."""
    month = rng.integers(1, 25, n)
    x = rng.normal(0, 1, (n, 10))
    x[:, 0] += 0.015 * (month - 12)                           # mild drift
    beta = 0.80 * np.array([0.55, 0.45, 0.40, -0.35, -0.30, 0.25, 0.25, -0.20, -0.20, -0.15])
    lin = x @ beta + 0.32 * x[:, 0] * x[:, 1] + 0.26 * x[:, 2] * x[:, 6] \
        + 0.45 * (x[:, 3] < -1) * x[:, 5]
    lo, hi = -8.0, 0.0                                       # intercept for ~6 % positives
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if (1 / (1 + np.exp(-(mid + lin)))).mean() < 0.06 else (lo, mid)
    y = (rng.random(n) < 1 / (1 + np.exp(-(lo + lin)))).astype(np.int8)

    cols: dict[str, np.ndarray] = {}
    for j, name in enumerate(INFORMATIVE):
        cols[name] = x[:, j]
    cols["income_monthly"] = np.round(np.exp(7.7 + 0.35 * x[:, 9]), 0)
    cols["income_monthly"][rng.random(n) < 0.05] = np.nan    # D2
    for j, name in enumerate(INFORMATIVE):                  # 20 near-duplicates, |corr|>0.9
        for suffix in ("3m_avg", "v2"):
            cols[f"{name}_{suffix}"] = x[:, j] + rng.normal(0, 0.3, n)
    for i in range(49):
        prefix = ("bureau_var", "app_var", "behav_var")[i % 3]
        cols[f"{prefix}_{i:02d}"] = rng.normal(0, 1, n)
    # D6 leak: days in collections, known only after default; immature for recent months
    maturity = np.clip((24 - month) / 6, 0.05, 0.97)
    leak = np.where((y == 1) & (rng.random(n) < maturity), rng.integers(15, 180, n), 0)
    leak = np.where((y == 0) & (rng.random(n) < 0.004), rng.integers(1, 30, n), leak)
    cols[leak_name] = leak.astype(float)

    names = list(cols)
    rng.shuffle(names)
    df = pd.DataFrame({k: cols[k].astype(np.float32) for k in names})
    df.insert(0, "snapshot_month", month.astype(np.int16))
    df.insert(0, "row_id", np.arange(n))
    df["default_12m"] = y
    return df


# --------------------------------------------------------------------------- writer
DATE_COLUMNS = {"created_at", "start_date", "due_date", "paid_date"}
SQLITE_INDEXES = ["CREATE INDEX idx_customers_id ON customers(customer_id)",
                  "CREATE INDEX idx_credits_id ON credits(credit_id)",
                  "CREATE INDEX idx_credits_customer ON credits(customer_id)",
                  "CREATE INDEX idx_payments_credit ON payments(credit_id)"]


def write_relational(tables: dict[str, pd.DataFrame], out: Path, csv: bool = True) -> None:
    """Parquet + CSV (dates as YYYY-MM-DD) + one SQLite file with indexes on the join keys."""
    out.mkdir(parents=True, exist_ok=True)
    db = out / "frugal.sqlite"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode = OFF")
    con.execute("PRAGMA synchronous = OFF")
    for name, df in tables.items():
        table = pa.Table.from_pandas(df, preserve_index=False)
        pq.write_table(table, out / f"{name}.parquet", row_group_size=122_880)
        dated = table
        for c in DATE_COLUMNS & set(df.columns):     # dates without a time part, as text
            i = dated.schema.get_field_index(c)
            dated = dated.set_column(i, c, dated[c].cast(pa.date32()))
        if csv:
            pacsv.write_csv(dated, out / f"{name}.csv")
        types = {c: "TEXT" if c in DATE_COLUMNS or pa.types.is_string(table.schema.field(c).type) or pa.types.is_large_string(table.schema.field(c).type)
                 else "INTEGER" if pa.types.is_integer(table.schema.field(c).type) else "REAL" for c in df.columns}
        con.execute(f"CREATE TABLE {name} ({', '.join(f'{c} {t}' for c, t in types.items())})")
        cols = [dated[c].cast(pa.string()) if c in DATE_COLUMNS else dated[c] for c in df.columns]
        for batch in pa.Table.from_arrays(cols, names=list(df.columns)).to_batches(500_000):
            con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(df.columns))})",
                            zip(*(col.to_pylist() for col in batch.columns)))
    for sql in SQLITE_INDEXES:
        con.execute(sql)
    con.commit()
    con.execute("ANALYZE")
    con.close()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--only", choices=PARTS, nargs="*", default=None)
    args = ap.parse_args(argv)
    out = args.out or data_dir()
    out.mkdir(parents=True, exist_ok=True)
    todo = set(args.only or PARTS)
    t0 = time.perf_counter()
    counts: dict[str, int] = {}

    if "relational" in todo:
        tables = gen_relational(np.random.default_rng(args.seed), args.scale)
        write_relational(tables, out)
        counts.update({k: len(v) for k, v in tables.items()})
        print("relational: " + ", ".join(f"{k}={len(v):,}" for k, v in tables.items()))
    if "scoring" in todo:
        df = gen_scoring(np.random.default_rng(args.seed + 1), n=int(300_000 * args.scale))
        df.to_parquet(out / "scoring_features.parquet", index=False)
        counts["scoring_features"] = len(df)
        print(f"scoring_features: {len(df):,} rows, positives={df.default_12m.mean():.3f}")
    if "rag" in todo:
        from frugal.rag_corpus import write_corpus
        counts["rag_docs"] = write_corpus(out / "rag_docs")
        print(f"rag_docs: {counts['rag_docs']} documents + golden_questions.json")
    write_manifest(out, args.seed, args.scale, counts)
    print(f"done in {time.perf_counter() - t0:.1f}s -> {out} (data_version {data_version(out)})")


if __name__ == "__main__":
    main()
