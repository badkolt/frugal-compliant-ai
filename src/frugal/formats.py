"""CSV or Parquet: the same answer, read two ways (steps 0 and 1).

    uv run python -m frugal.formats

For ``payments``: count the rows, then average one column (``amount_due``), from the CSV
export and from the Parquet file. Prints the time and the bytes each read had to touch.
"""

from __future__ import annotations

import pandas as pd
import pyarrow.parquet as pq

from frugal import data_dir
from frugal.measure import measure


def _bytes(meta, columns: set[str]) -> int:
    return sum(meta.row_group(rg).column(c).total_compressed_size
               for rg in range(meta.num_row_groups) for c in range(meta.num_columns)
               if meta.row_group(rg).column(c).path_in_schema in columns)


def main() -> None:
    d = data_dir()
    csv, parquet = d / "payments.csv", d / "payments.parquet"
    meta = pq.ParquetFile(parquet).metadata
    cases = [
        ("count rows      CSV    ", lambda: len(pd.read_csv(csv)), csv.stat().st_size),
        ("count rows      Parquet", lambda: pq.ParquetFile(parquet).metadata.num_rows, 0),
        ("avg(amount_due) CSV    ", lambda: pd.read_csv(csv)["amount_due"].mean(), csv.stat().st_size),
        ("avg(amount_due) Parquet", lambda: pq.read_table(parquet, columns=["amount_due"])["amount_due"]
         .to_numpy().mean(), _bytes(meta, {"amount_due"})),
    ]
    print(f"payments: {meta.num_rows:,} rows | CSV {csv.stat().st_size / 1e6:,.0f} MB | "
          f"Parquet {parquet.stat().st_size / 1e6:,.0f} MB\n")
    for label, fn, nbytes in cases:
        m = measure(fn, repeats=3, warmup=1, track_memory=False)
        read = "metadata only (file footer)" if nbytes == 0 else f"{nbytes / 1e6:,.1f} MB"
        print(f"{label}  result {round(m.result, 4):>14,}  time {m.median_s * 1000:8,.1f} ms  read {read}")


if __name__ == "__main__":
    main()
