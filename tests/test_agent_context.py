"""Step 4b guard - the versioned context file stays short and keeps saying what the tasks need."""

import sys

import pytest
import yaml

from frugal import ROOT
from frugal.config import get
from frugal.llm_client import estimate_tokens

sys.path.insert(0, str(ROOT / "agent_lab"))
from measure_context import covered  # noqa: E402

pytestmark = pytest.mark.perf
AGENTS = ROOT / "AGENTS.md"


@pytest.fixture(scope="module")
def context() -> str:
    if not AGENTS.exists():
        pytest.skip("no AGENTS.md yet (written in step 4b)")
    return AGENTS.read_text(encoding="utf-8")


def test_context_token_budget(context):
    tokens = estimate_tokens(context)
    assert tokens <= get("budgets.agent_context.max_tokens"), f"AGENTS.md is {tokens} tokens"


def test_context_covers_every_task(context):
    spec = yaml.safe_load((ROOT / "agent_lab" / "tasks.yaml").read_text(encoding="utf-8"))
    needed = {f for t in spec["tasks"].values() for f in t["needs"]}
    missing = [spec["facts"][f]["say"] for f in sorted(needed) if not covered(context, spec["facts"][f])]
    assert not missing, f"AGENTS.md does not say: {missing}"
