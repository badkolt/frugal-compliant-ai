"""Run one SQL query on the workshop data with DuckDB, and show what it cost.

    uv run python -m frugal.sql "SELECT * FROM payments LIMIT 5"
    uv run python -m frugal.sql "SELECT count(*) FROM 'data/payments.csv'"
    uv run python -m frugal.sql "SELECT count(*) FROM 'data/payments.parquet'"

Tables ``customers``, ``credits`` and ``payments`` are views on the Parquet files of ``data/``.
Any file can also be queried directly by its path (``'data/x.csv'``, ``'data/x.parquet'``).
Use double quotes around the query and single quotes inside it: this works in bash, zsh and PowerShell.

Printed after the result: median time over ``--repeats`` runs, rows scanned and bytes read
(DuckDB profiler), i.e. the resources the query consumed.
"""

from __future__ import annotations

import argparse
import os
import warnings

import duckdb

from frugal import ROOT, data_dir
from frugal.measure import duckdb_io, measure

TABLES = ("customers", "credits", "payments")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for t in TABLES:
        con.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{(data_dir() / f'{t}.parquet').as_posix()}')")
    return con


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Run one SQL query on the workshop data and show its cost")
    ap.add_argument("query")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--max-rows", type=int, default=20)
    args = ap.parse_args(argv)
    warnings.filterwarnings("ignore", message=".*inplace keyword.*")  # DuckDB/pandas 3 internal notice
    os.chdir(ROOT)              # relative paths such as 'data/payments.csv' work from anywhere
    con = connect()
    try:
        m = measure(lambda: con.execute(args.query).df(), repeats=args.repeats, warmup=1, track_memory=False)
    except duckdb.Error as e:   # a typo in the query: show DuckDB's message, not a Python traceback
        raise SystemExit(f"SQL error: {e}")
    print(m.result.head(args.max_rows).to_string(index=False))
    if len(m.result) > args.max_rows:
        print(f"... ({len(m.result):,} rows in total)")
    io = duckdb_io(con, args.query)
    print(f"\ntime: median {m.median_s * 1000:,.1f} ms over {args.repeats} runs | "
          f"scanned: {io['rows_scanned']:,} rows | read from disk: {io['bytes_read'] / 1e6:,.1f} MB")


if __name__ == "__main__":
    main()
