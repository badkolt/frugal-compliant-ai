"""Frugal and compliant AI - guided workshop. All data is synthetic (fictional "Acme Crédit")."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 42
REF_DATE = "2025-12-31"


def data_dir() -> Path:
    """Data folder: ``FRUGAL_DATA_DIR`` if set, else ``<project>/data``."""
    return Path(os.environ.get("FRUGAL_DATA_DIR", ROOT / "data"))
