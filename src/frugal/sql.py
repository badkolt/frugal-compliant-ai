"""Run one SQL query on the workshop data with SQLite (built into Python), and show what it cost.

    uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"
    uv run python -m frugal.sql "SELECT step, count(*) FROM runs GROUP BY step"

Tables you can query:

| table              | source                                                       |
|--------------------|--------------------------------------------------------------|
| customers, credits, payments | ``data/frugal.sqlite`` (indexed on the join keys)  |
| scoring_features   | ``data/scoring_features.parquet``, only the columns the query names |
| model_selection    | ``results/model_selection.csv``                              |
| rag_grid           | ``results/rag_grid.csv``                                     |
| runs               | ``trace/runs.jsonl`` (``params``, ``metrics``: JSON, read with ``json_extract``) |
| rag_answers        | ``trace/rag_answers.jsonl``                                  |

Dates are text ``YYYY-MM-DD``: compare them as text, compute with ``julianday()``.
Use double quotes around the query and single quotes inside it.

Printed after the result: median time over ``--repeats`` runs and the query plan
(``SCAN`` = every row read, ``SEARCH ... USING INDEX`` = only the matching rows).
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3

import pandas as pd
import pyarrow.parquet as pq

from frugal import ROOT, data_dir
from frugal.measure import measure

FILES = {"model_selection": "results/model_selection.csv", "rag_grid": "results/rag_grid.csv",
         "runs": "trace/runs.jsonl", "rag_answers": "trace/rag_answers.jsonl"}


def _named(query: str, table: str) -> bool:
    return re.search(rf"\b{table}\b", query, flags=re.I) is not None


def _load_scoring(con: sqlite3.Connection, query: str) -> None:
    """Load only the scoring columns the query names (all of them for ``SELECT *`` or when it names
    none): read what you need."""
    path = data_dir() / "scoring_features.parquet"
    names = pq.read_schema(path).names
    star = re.search(r"select\s+(distinct\s+)?\*|\.\*", query, flags=re.I) is not None
    used = [c for c in names if _named(query, c)]
    pd.read_parquet(path, columns=None if star or not used else used).to_sql("scoring_features", con, index=False)


def _load_file(con: sqlite3.Connection, table: str, rel: str) -> None:
    path = ROOT / rel
    if not path.exists():
        raise SystemExit(f"{rel} does not exist yet: run the step that writes it first")
    if path.suffix == ".csv":
        df = pd.read_csv(path)
    else:   # JSON Lines: nested values (params, metrics, sources...) stay JSON text
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        df = pd.DataFrame(rows)
        for c in df.columns:
            if df[c].map(lambda v: isinstance(v, (dict, list))).any():
                df[c] = df[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
    df.to_sql(table, con, index=False)


def connect(query: str = "") -> sqlite3.Connection:
    """In-memory SQLite with the workshop database attached and the files the query names loaded."""
    db = data_dir() / "frugal.sqlite"
    if not db.exists():
        raise SystemExit("data missing: uv run python -m frugal.data_gen --scale 1")
    con = sqlite3.connect("file::memory:", uri=True)    # uri=True: ATTACH accepts ?mode=ro
    con.execute(f"ATTACH DATABASE 'file:{db.as_posix()}?mode=ro' AS main_db")
    for t in ("customers", "credits", "payments"):
        con.execute(f"CREATE TEMP VIEW {t} AS SELECT * FROM main_db.{t}")
    if _named(query, "scoring_features"):
        _load_scoring(con, query)
    for table, rel in FILES.items():
        if _named(query, table):
            _load_file(con, table, rel)
    return con


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Run one SQL query on the workshop data and show its cost")
    ap.add_argument("query")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--max-rows", type=int, default=20)
    args = ap.parse_args(argv)
    sqlite3.enable_callback_tracebacks(False)
    con = connect(args.query)
    try:
        m = measure(lambda: pd.read_sql_query(args.query, con), repeats=args.repeats, warmup=1, track_memory=False)
        plan = [r[-1] for r in con.execute("EXPLAIN QUERY PLAN " + args.query)]
    except (sqlite3.Error, pd.errors.DatabaseError) as e:   # a typo: show SQLite's message, not a traceback
        raise SystemExit(f"SQL error: {e}")
    print(m.result.head(args.max_rows).to_string(index=False))
    if len(m.result) > args.max_rows:
        print(f"... ({len(m.result):,} rows in total)")
    print(f"\ntime: median {m.median_s * 1000:,.1f} ms over {args.repeats} runs | rows returned: {len(m.result):,}")
    print("plan: " + " | ".join(plan))


if __name__ == "__main__":
    main()
