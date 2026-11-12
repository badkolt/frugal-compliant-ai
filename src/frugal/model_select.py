"""Step 2 - choose the default-risk model by cost AND quality.

    uv run python -m frugal.model_select --baseline   # the starting point: all data, all features, random split
    uv run python -m frugal.model_select              # honest selection + MODEL_CARD.md + trace

Selection rule (``requirements.yaml``): among the configurations whose out-of-time
Gini is within ``elbow_tolerance_gini`` of the best one, keep the SIMPLEST
(logistic regression before boosting, then fewest features, then fewest rows).
"""

from __future__ import annotations

import argparse
import json
import pickle
import time
from datetime import date
from pathlib import Path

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


def univariate_auc(train: pd.DataFrame, feats: list[str]) -> pd.Series:
    y = train[TARGET]
    auc = {f: roc_auc_score(y, train[f].fillna(train[f].median())) for f in feats}
    return (pd.Series(auc) - 0.5).abs().add(0.5).sort_values(ascending=False)


def rank_features(train: pd.DataFrame, feats: list[str], max_corr: float = 0.9) -> list[str]:
    """Univariate AUC ranking, near-duplicates (|corr| > max_corr with a kept feature) pushed last."""
    auc = univariate_auc(train, feats)
    corr = train[feats].sample(20_000, random_state=0).corr().abs()
    kept: list[str] = []
    for f in auc.index:
        if all(corr.loc[f, k] <= max_corr for k in kept):
            kept.append(f)
    return kept + [f for f in auc.index if f not in kept]


def pick_simplest(res: pd.DataFrame, tolerance: float) -> tuple[pd.Series, pd.Series]:
    best = res.loc[res.gini.idxmax()]
    cands = res[res.gini >= best.gini - tolerance].copy()
    cands["simplicity"] = cands.model.map(SIMPLICITY)
    chosen = cands.sort_values(["simplicity", "n_features", "n_rows", "fit_s"]).iloc[0]
    return best, chosen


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
def select(df: pd.DataFrame, tolerance: float) -> dict:
    feats = features(df)
    train, test = oot_split(df)
    rows: list[dict] = []

    print("1. Leak check - univariate AUC on training months")
    auc = univariate_auc(train, feats)
    print(auc.head(4).round(3).to_string())
    leaks = [f for f, a in auc.items() if a > 0.9]
    print(f"   -> excluded (AUC > 0.9, known only after default): {leaks}")
    honest = [f for f in feats if f not in leaks]

    print("2. Same baseline model, out-of-time test (months 20-24)")
    r = evaluate("hgb", train[feats], train[TARGET], test[feats], test[TARGET], config="oot_with_leak")
    rows.append(r)
    print(f"   with leak    gini={r['gini']:.3f}")
    r = evaluate("hgb", train[honest], train[TARGET], test[honest], test[TARGET], config="oot_all_rows_all_features")
    rows.append(r)
    print(f"   without leak gini={r['gini']:.3f} fit={r['fit_s']:.1f}s  <- honest reference")

    ranked = rank_features(train, honest)
    print("3. Grid: rows x features (features ranked by univariate AUC, near-duplicates last)")
    for n in [n for n in SIZES if n is None or n < len(train)]:   # small --scale: fewer sizes
        sub = train if n is None else train.sample(n, random_state=SEED)
        for k in FEATURE_COUNTS:
            cols = ranked[:k] if k else ranked
            for name in ("logreg", "hgb"):
                r = evaluate(name, sub[cols], sub[TARGET], test[cols], test[TARGET],
                             config=f"rows_{n or 'all'}_feat_{k or 'all'}")
                r["features"] = cols
                rows.append(r)
    grid = pd.DataFrame(rows[2:])
    for name in ("logreg", "hgb"):
        g = grid[grid.model == name]
        print(f"\n   {name} - out-of-time Gini (rows x features)")
        print(g.pivot(index="n_rows", columns="n_features", values="gini").to_string().replace("\n", "\n   "))
        print(f"   {name} - fit time, s")
        print(g.pivot(index="n_rows", columns="n_features", values="fit_s").to_string().replace("\n", "\n   "))

    res = pd.DataFrame(rows)
    res["features"] = [r.get("features") or (feats if "with_leak" in r["config"] else honest) for r in rows]
    honest_res = res[res.config != "oot_with_leak"]
    best, chosen = pick_simplest(honest_res, tolerance)

    ref = honest_res[honest_res.config == "oot_all_rows_all_features"].iloc[0]
    cheap = honest_res[honest_res.gini >= best.gini - 2 * tolerance].sort_values("fit_s").iloc[0]
    print(f"\nReference: {ref.config:<26} {ref.model:<6} gini={ref.gini:.3f} fit={ref.fit_s:.2f}s "
          f"({int(ref.n_features)} features)")
    print(f"Best     : {best.config:<26} {best.model:<6} gini={best.gini:.3f} fit={best.fit_s:.2f}s")
    print(f"Chosen   : {chosen.config:<26} {chosen.model:<6} gini={chosen.gini:.3f} fit={chosen.fit_s:.2f}s "
          f"<- simplest within {100 * tolerance:.0f} Gini point of the best")
    print(f"Cheapest within {200 * tolerance:.0f} points: {cheap.config} {cheap.model} gini={cheap.gini:.3f} "
          f"fit={cheap.fit_s:.3f}s ({chosen.fit_s / max(cheap.fit_s, 1e-9):.0f}x cheaper than the chosen one)")
    gain = 100 * (best.gini - chosen.gini)
    ratio = ref.fit_s / max(chosen.fit_s, 1e-9)
    print(f"Chosen vs reference: {int(ref.n_features) - int(chosen.n_features)} fewer features, "
          f"{ratio:.1f}x less fit time, {100 * (chosen.gini - ref.gini):+.1f} Gini point")

    RESULTS.mkdir(exist_ok=True)
    res.drop(columns=["_model", "features"]).to_csv(RESULTS / "model_selection.csv", index=False)
    with (RESULTS / "model.pkl").open("wb") as fh:
        pickle.dump(chosen["_model"], fh)
    return {"best": best, "chosen": chosen, "reference": ref, "cheapest_2pt": cheap, "leaks": leaks,
            "n_candidates": len(honest_res), "fit_ratio_ref_vs_chosen": round(ratio, 1),
            "gini_gap_points": round(gain, 2)}


# --------------------------------------------------------------------------- documentation
def write_model_card(sel: dict, record: dict, path: Path = ROOT / "MODEL_CARD.md") -> None:
    c, b, k = sel["chosen"], sel["reference"], sel["cheapest_2pt"]
    feats = "\n".join(f"- `{f}`" for f in c.features)
    model_limit = ("Régression logistique : effets linéaires, les interactions ne sont pas captées."
                   if c.model == "logreg" else
                   "Gradient boosting : moins lisible qu'une régression ; expliquer les principaux facteurs au conseiller.")
    path.write_text(f"""# Model card – score de risque de défaut Acme Crédit

> Générée par `uv run python -m frugal.model_select` le {date.today()} ; les sections marquées ✍️ sont écrites par des personnes.
> Run `{record['run_id']}` dans `trace/runs.jsonl`.

## Usage prévu
Estimer la probabilité qu'un crédit fasse défaut dans les 12 mois, affichée au conseiller
à côté de la demande. **Le conseiller décide** ; le score n'accorde ni ne refuse jamais seul.
Hors périmètre : refus automatique, tarification, tout usage sur d'autres personnes que les demandeurs de crédit.

## Lecture AI Act (d'ingénieur, à confirmer par la Conformité et le DPO)
Solvabilité de personnes physiques : probablement **à haut risque**. D'où : journal des runs, cette fiche,
gouvernance des données, contrôle humain, suivi de l'exactitude et de la dérive.

## Données
| | |
|---|---|
| Version des données | `{record['data_version']}` (synthétiques, `data/manifest.json`) |
| Version du code | `{record['code_version']}` |
| Entraînement | mois {TRAIN_MONTHS.start} à {TRAIN_MONTHS.stop - 1}, {int(c.n_rows):,} lignes (échantillon, graine {SEED}) |
| Test | mois {TEST_MONTHS.start} à {TEST_MONTHS.stop - 1} (hors période) |
| Exclues | {', '.join(f'`{x}` (connue seulement après le défaut)' for x in sel['leaks'])} |
| Valeurs manquantes | `income_monthly` ~5 % NULL, imputation par la médiane |

## Modèle
`{c.model}` – {int(c.n_features)} variables, configuration `{c.config}`.

{feats}

## Performance (hors période)
| Métrique | Retenu | Référence : toutes lignes, toutes variables (`{b.model}`) |
|---|---|---|
| Gini | {c.gini:.3f} | {b.gini:.3f} |
| KS | {c.ks:.3f} | {b.ks:.3f} |
| Brier | {c.brier:.4f} | {b.brier:.4f} |
| Temps d'entraînement | {c.fit_s:.2f} s | {b.fit_s:.2f} s |
| Prédiction / 10k lignes | {c.predict_s_per_10k:.4f} s | {b.predict_s_per_10k:.4f} s |
| Données d'entraînement en mémoire | {c.train_mb:.0f} Mo | {b.train_mb:.0f} Mo |

Règle de sélection : la configuration la plus simple à {100 * record['params']['elbow_tolerance_gini']:.0f} point de Gini de la meilleure,
parmi {sel['n_candidates']} candidates (régression logistique avant boosting, puis le moins de variables, puis le moins de lignes).
Par rapport à la référence : {int(b.n_features) - int(c.n_features)} variables de moins à collecter, gouverner et surveiller,
**{sel['fit_ratio_ref_vs_chosen']}x** moins de temps d'entraînement, {100 * (c.gini - b.gini):+.1f} point de Gini.

Option discutée et non retenue ✍️ : `{k.model}` `{k.config}` – Gini {k.gini:.3f}, entraînement {k.fit_s:.3f} s
(la moins chère à 2 points). À retenir seulement si le métier accepte le Gini plus faible.

## Limites ✍️
- Données synthétiques ; la performance réelle doit être remesurée sur des données réelles et gouvernées.
- Pas encore vérifié : équité entre groupes d'âge / régions, stabilité dans le temps (dérive).
- {model_limit}

## Contrôle humain ✍️
Le conseiller voit la classe de score et ses trois principaux facteurs, et peut passer outre ; les dérogations sont journalisées.

## Validation ✍️
Validé par : `{record['validated_by']}` – à remplacer par nom, rôle, date
(`uv run python -m frugal.trace validate {record['run_id']} --by "Prénom Nom, rôle"`).
""", encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    from frugal.config import get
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

    tolerance = float(get("quality.score.elbow_tolerance_gini"))
    sel = select(df, tolerance)
    c = sel["chosen"]
    record = log_run(
        "step2_model", model=c.model,
        params={"config": c.config, "n_rows": int(c.n_rows), "features": list(c.features),
                "train_months": [TRAIN_MONTHS.start, TRAIN_MONTHS.stop - 1],
                "test_months": [TEST_MONTHS.start, TEST_MONTHS.stop - 1],
                "elbow_tolerance_gini": tolerance, "seed": SEED},
        metrics={k: float(c[k]) for k in ("gini", "ks", "brier", "fit_s", "predict_s_per_10k", "train_mb")}
        | {"best_gini": float(sel["best"].gini), "best_config": f"{sel['best'].config}/{sel['best'].model}",
           "reference_gini": float(sel["reference"].gini), "reference_fit_s": float(sel["reference"].fit_s),
           "fit_ratio_ref_vs_chosen": sel["fit_ratio_ref_vs_chosen"]},
        excluded_features=sel["leaks"])
    write_model_card(sel, record)
    print(f"-> results/model_selection.csv, results/model.pkl, MODEL_CARD.md, trace/runs.jsonl")
    print(json.dumps({"chosen": f"{c.model} {c.config}", "gini": c.gini}))


if __name__ == "__main__":
    main()
