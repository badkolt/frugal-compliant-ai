"""Step 3 - quality and performance guard. Run: uv run pytest -m perf -v

Every threshold comes from requirements.yaml. Design choices:
- time is RELATIVE to a fixed reference query run in the same job (median of 5), so a
  slow or shared CI runner does not make the test flaky;
- rows read and model size are deterministic: the most reliable budgets;
- a quality test sits next to every performance test: a faster result that is wrong
  (or a cheaper model below the threshold) must fail too.

Try it: FRUGAL_REGRESSION=apply uv run pytest -m perf   (slower, same result)
        FRUGAL_REGRESSION=dedup uv run pytest -m perf   (faster-looking, wrong result)
"""

import json
import pickle

import pandas as pd
import pytest

from frugal import ROOT, pipeline
from frugal.config import get
from frugal.measure import measure
from frugal.trace import last_run, read_runs

pytestmark = pytest.mark.perf


# --------------------------------------------------------------------------- step 1: pipeline
def test_pipeline_same_result_as_reference(data):
    diff = pipeline.max_abs_diff(pipeline.build_summary(data), pipeline.reference_summary(data))
    assert diff <= get("quality.pipeline.max_abs_diff_vs_reference"), \
        f"optimised pipeline changed the result (max abs diff {diff}) - dedup rule? join semantics?"


def test_pipeline_time_relative_to_reference(data):
    ref = measure(lambda: pipeline.reference_workload(data), repeats=5, warmup=1, track_memory=False)
    cand = measure(lambda: pipeline.build_summary(data), repeats=5, warmup=1, track_memory=False)
    ratio = cand.median_s / ref.median_s
    budget = get("budgets.pipeline.max_time_ratio_vs_reference")
    print(f"\nreference {ref}\ncandidate {cand}\nratio {ratio:.1f} (budget {budget})")
    assert ratio <= budget, f"pipeline takes {ratio:.1f}x the reference query (budget {budget}x)"


def test_pipeline_rows_read(data):
    io = pipeline.reads("fast", data)
    tables = json.loads((data / "manifest.json").read_text())["tables"]
    share = io["rows_scanned"] / sum(tables[t] for t in ("customers", "credits", "payments"))
    budget = get("budgets.pipeline.max_rows_scanned_share")
    assert share <= budget, f"pipeline reads {share:.0%} of the source rows (budget {budget:.0%})"


def test_pipeline_peak_memory(data):
    m = measure(lambda: pipeline.build_summary(data), repeats=1, warmup=0)
    budget = get("budgets.pipeline.max_peak_py_mb")
    assert m.peak_mb <= budget, f"peak Python memory {m.peak_mb:.1f} MB (budget {budget} MB)"


# --------------------------------------------------------------------------- step 2: score
@pytest.fixture(scope="module")
def chosen_model():
    run = last_run("step2_model")
    if run is None:
        pytest.skip("no model selected yet: uv run python -m frugal.model_select")
    return run


def test_score_quality_out_of_time(chosen_model, data):
    """Re-score the saved model on the fixed out-of-time months: the threshold is a floor."""
    from sklearn.metrics import brier_score_loss, roc_auc_score

    from frugal.model_select import TARGET, load, oot_split
    with (ROOT / "results" / "model.pkl").open("rb") as fh:
        model = pickle.load(fh)
    _, test = oot_split(load())
    p = model.predict_proba(test[chosen_model["params"]["features"]])[:, 1]
    gini = 2 * roc_auc_score(test[TARGET], p) - 1
    brier = brier_score_loss(test[TARGET], p)
    assert gini >= get("quality.score.min_gini_oot"), f"Gini {gini:.3f} below the threshold"
    assert brier <= get("quality.score.max_brier"), f"Brier {brier:.4f} above the threshold"


def test_score_no_forbidden_feature(chosen_model):
    used = set(chosen_model["params"]["features"])
    forbidden = used & set(get("quality.score.forbidden_features"))
    assert not forbidden, f"model uses features known only after default: {forbidden}"


def test_score_cost(chosen_model):
    m = chosen_model["metrics"]
    assert m["fit_s"] <= get("budgets.score.max_fit_s"), f"fit takes {m['fit_s']} s"
    n = len(chosen_model["params"]["features"])
    assert n <= get("budgets.score.max_features"), f"{n} features (budget {get('budgets.score.max_features')})"


# --------------------------------------------------------------------------- traces
def test_every_run_is_traced_with_required_fields():
    runs = read_runs()
    if not runs:
        pytest.skip("no run logged yet")
    required = get("trace.required_fields")
    bad = [r.get("run_id", "?") for r in runs if any(f not in r for f in required)]
    assert not bad, f"runs missing required trace fields: {bad}"


def test_model_card_matches_last_run(chosen_model):
    path = ROOT / "MODEL_CARD.md"
    assert path.exists(), "no MODEL_CARD.md: uv run python -m frugal.model_select generates it"
    card = path.read_text(encoding="utf-8")
    assert chosen_model["run_id"] in card, "MODEL_CARD.md is older than the last model run: regenerate it"
    assert pd.notna(chosen_model["metrics"]["gini"])
