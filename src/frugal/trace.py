"""Run log: one JSON line per run in ``trace/runs.jsonl``.

This is the engineering side of the AI Act record-keeping and technical
documentation requirements: for every run we can say later *which data*, *which
code*, *which model and parameters*, *which metrics*, and *who validated*.

    from frugal.trace import log_run
    log_run("step2_model", model="logreg", params={...}, metrics={...})

    uv run python -m frugal.trace list                                   # runs and their validation
    uv run python -m frugal.trace validate <run_id> --by "Name, role"    # human validation

The mandatory fields are listed in ``requirements.yaml`` (``trace.required_fields``);
``log_run`` refuses a record that misses one.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from frugal import ROOT, data_dir

TRACE_DIR = ROOT / "trace"
RUNS = TRACE_DIR / "runs.jsonl"
DEFAULT_REQUIRED = ["run_id", "timestamp", "step", "data_version", "code_version",
                    "model", "params", "metrics", "validated_by"]


# --------------------------------------------------------------------------- data version
def write_manifest(out: Path, seed: int, scale: float, counts: dict[str, int]) -> None:
    """Called by the data generator. Merges with an existing manifest (``--only`` runs)."""
    path = out / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else {"tables": {}}
    manifest.update({"generator": "frugal.data_gen", "seed": seed, "scale": scale})
    manifest["tables"].update(counts)
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True))


def data_version(folder: Path | None = None) -> str:
    """Short hash of the data manifest (seed, scale, row counts): same data -> same version."""
    path = (folder or data_dir()) / "manifest.json"
    if not path.exists():
        return "unknown"
    return "data-" + hashlib.sha256(path.read_bytes()).hexdigest()[:10]


# --------------------------------------------------------------------------- code version
def code_version() -> str:
    """Git commit (+ '-dirty' when the working tree has uncommitted changes)."""
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
        return sha + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "no-git"


# --------------------------------------------------------------------------- log
def _required_fields() -> list[str]:
    try:
        from frugal.config import get
        return list(get("trace.required_fields", DEFAULT_REQUIRED))
    except (FileNotFoundError, KeyError, ValueError):
        return DEFAULT_REQUIRED


def log_run(step: str, *, model: str | None = None, params: dict[str, Any] | None = None,
            metrics: dict[str, Any] | None = None, validated_by: str | None = None,
            path: Path = RUNS, **extra: Any) -> dict[str, Any]:
    """Append one record to the run log and return it.

    ``validated_by`` defaults to ``"pending (<user>)"``: a run is not validated until a
    named person records it with ``python -m frugal.trace validate`` (human oversight).
    ``extra`` keeps any step-specific field.
    """
    now = datetime.now(timezone.utc)
    record: dict[str, Any] = {
        "run_id": f"{step}-{now.strftime('%Y%m%dT%H%M%S%f')}",
        "timestamp": now.isoformat(timespec="seconds"),
        "step": step,
        "data_version": data_version(),
        "code_version": code_version(),
        "model": model or "none",
        "params": params or {},
        "metrics": metrics or {},
        "validated_by": validated_by or f"pending ({getpass.getuser()})",
        "python": platform.python_version(),
        **extra,
    }
    missing = [f for f in _required_fields() if f not in record]
    if missing:
        raise ValueError(f"trace record misses required fields {missing}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return record


def read_runs(path: Path = RUNS) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def last_run(step: str, path: Path = RUNS) -> dict[str, Any] | None:
    runs = [r for r in read_runs(path) if r["step"] == step]
    return runs[-1] if runs else None


# --------------------------------------------------------------------------- human validation
def validations(path: Path = RUNS) -> dict[str, str]:
    """run_id -> who validated it (the log is append-only: validation is a new record)."""
    return {r["validates"]: r["validated_by"] for r in read_runs(path) if r["step"] == "validation"}


def main(argv: list[str] | None = None) -> None:
    """``uv run python -m frugal.trace validate <run_id> --by "Name, role" [--note "..."]``"""
    import argparse

    ap = argparse.ArgumentParser(description="Run log - record a human validation")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("run_id")
    v.add_argument("--by", required=True, help='"Name, role"')
    v.add_argument("--note", default="")
    sub.add_parser("list")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        done = validations()
        for r in read_runs():
            if r["step"] != "validation":
                print(f"{r['run_id']:<45} {done.get(r['run_id'], 'not validated')}")
        return
    if args.run_id not in {r["run_id"] for r in read_runs()}:
        raise SystemExit(f"unknown run_id {args.run_id} (see: uv run python -m frugal.trace list)")
    log_run("validation", validated_by=args.by, validates=args.run_id, note=args.note)
    print(f"{args.run_id} validated by {args.by}")


if __name__ == "__main__":
    main()
