"""Step 4a guard - the adviser assistant keeps its quality with its token budget.

Runs the golden questions with the recommended way of asking (precise question, filter,
small top_k) against the toy RAG in-process (no server, no log). Thresholds: requirements.yaml.
Try it: FRUGAL_REGRESSION=top_k uv run pytest -m perf
"""

import pandas as pd
import pytest

from frugal.config import get
from frugal.rag_eval import golden, run_one, summarise

pytestmark = pytest.mark.perf


@pytest.fixture(scope="module")
def summary(data):
    from frugal import blackbox_rag   # builds the index on import: needs the data
    k = int(get("budgets.rag.default_top_k"))
    grid = pd.DataFrame([run_one(q, "precise_filter_small_k", k, ask_fn=blackbox_rag.ask, log=None)
                         for q in golden()])
    return summarise(grid).iloc[0]


def test_rag_quality(summary):
    assert summary.hit_rate >= get("quality.rag.min_hit_rate"), f"hit rate {summary.hit_rate:.2f}"
    assert summary.key_facts >= get("quality.rag.min_key_facts_found"), f"key facts {summary.key_facts:.2f}"


def test_rag_token_budget(summary):
    assert summary.prompt_tokens_mean <= get("budgets.rag.max_prompt_tokens_mean"), \
        f"{summary.prompt_tokens_mean:.0f} prompt tokens per question on average"
    assert summary.prompt_tokens_max <= get("budgets.rag.max_prompt_tokens_per_question"), \
        f"one question costs {summary.prompt_tokens_max:.0f} prompt tokens"
