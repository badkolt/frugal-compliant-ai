"""Step 2 - choose the default-risk model by cost AND quality.

    uv run python -m frugal.model_select --baseline   # the starting point: all data, all features, random split
    uv run python -m frugal.model_select              # honest selection + MODEL_CARD.md + trace

Selection rule (``requirements.yaml``): among the configurations whose out-of-time
Gini is within ``elbow_tolerance_gini`` of the best one, keep the SIMPLEST
(logistic regression before boosting, then fewest features, then fewest rows).
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from frugal import ROOT, SEED, data_dir

TARGET = "default_12m"
NON_FEATURES = ["row_id", "snapshot_month", TARGET]
TRAIN_MONTHS = range(1, 20)     # fixed out-of-time split
TEST_MONTHS = range(20, 25)
SIZES = [5_000, 20_000, 50_000, None]
FEATURE_COUNTS = [5, 10, 15, 20, 40, None]
SIMPLICITY = {"logreg": 0, "hgb": 1}
RESULTS = ROOT / "results"


# --------------------------------------------------------------------------- data and metrics
def load() -> pd.DataFrame:
    return pd.read_parquet(data_dir() / "scoring_features.parquet")


def features(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in NON_FEATURES]


def oot_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    return df[df.snapshot_month.isin(TRAIN_MONTHS)], df[df.snapshot_month.isin(TEST_MONTHS)]


def make_model(name: str):
    if name == "logreg":   # D2: NULL incomes -> median imputation
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=500))
    return HistGradientBoostingClassifier(random_state=SEED)


def evaluate(name: str, X_tr, y_tr, X_te, y_te, **info) -> dict:
    """Fit + score once.

    Memory proxy = size of the training matrix (``train_mb``). We do not wrap the fit in
    tracemalloc: it misses native memory and it serialises the OpenMP threads of
    HistGradientBoosting (measuring would distort what is measured).
    """
    model = make_model(name)
    t0 = time.perf_counter()
    model.fit(X_tr, y_tr)
    fit_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    p = model.predict_proba(X_te)[:, 1]
    pred_s = time.perf_counter() - t0
    fpr, tpr, _ = roc_curve(y_te, p)
    row = {**info, "model": name, "n_rows": len(X_tr), "n_features": X_tr.shape[1],
           "gini": round(2 * roc_auc_score(y_te, p) - 1, 4), "ks": round(float(np.max(tpr - fpr)), 4),
           "brier": round(brier_score_loss(y_te, p), 5), "fit_s": round(fit_s, 3),
           "predict_s_per_10k": round(pred_s / len(X_te) * 10_000, 4),
           "train_mb": round(X_tr.memory_usage(deep=True).sum() / 1e6, 1)}
    return row | {"_model": model}


# --------------------------------------------------------------------------- baseline (starting point)
def baseline(df: pd.DataFrame) -> dict:
    feats = features(df)
    X_tr, X_te, y_tr, y_te = train_test_split(df[feats], df[TARGET], test_size=0.2, random_state=SEED)
    r = evaluate("hgb", X_tr, y_tr, X_te, y_te, config="baseline_random_split_all")
    r.pop("_model")
    print(f"baseline  hgb, {r['n_rows']:,} rows x {r['n_features']} features, random split: "
          f"gini={r['gini']:.3f} fit={r['fit_s']:.1f}s")
    return r


# --------------------------------------------------------------------------- honest selection
# TODO step 2: leak check, out-of-time split, grid rows x features, selection rule, model card.


def main(argv: list[str] | None = None) -> None:
    from frugal.trace import log_run

    ap = argparse.ArgumentParser(description="Step 2 - choose the model by cost and quality")
    ap.add_argument("--baseline", action="store_true", help="only the naive starting point")
    args = ap.parse_args(argv)
    df = load()
    if args.baseline:
        r = baseline(df)
        log_run("step2_baseline", model="hgb", params={"split": "random", "features": "all"},
                metrics={k: r[k] for k in ("gini", "ks", "brier", "fit_s", "n_rows", "n_features")})
        return

    raise SystemExit("step 2: the honest selection is written together - run with --baseline for now")

if __name__ == "__main__":
    main()
