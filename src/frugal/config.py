"""Read ``requirements.yaml``: quality thresholds, resource budgets, trace fields.

The file is the single place where "good enough" and "how much we accept to spend"
are written down. Code and tests read it; nobody hard-codes a threshold.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import yaml

from frugal import ROOT

PATH = ROOT / "requirements.yaml"


@lru_cache(maxsize=1)
def requirements() -> dict[str, Any]:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def get(path: str, default: Any = None) -> Any:
    """Dotted access, e.g. ``get("budgets.pipeline.max_time_ratio_vs_reference")``.

    Raises a clear error when a threshold is still ``null`` (step 0 not done yet).
    """
    node: Any = requirements()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            if default is not None:
                return default
            raise KeyError(f"requirements.yaml has no '{path}'")
        node = node[part]
    if node is None:
        if default is not None:
            return default
        raise ValueError(f"requirements.yaml: '{path}' is still empty - fill it in step 0")
    return node
