"""Measurement helpers shared by all steps.

Limits (say them out loud in the workshop):
- wall time only (``time.perf_counter``), no CPU time, no energy;
- peak memory is *Python* memory tracked by ``tracemalloc``. It does NOT see
  native allocations (SQLite, NumPy/BLAS internals, Arrow buffers) nor GPU memory.
  For a native-heavy workload, peak_mb underestimates the real footprint.
"""

from __future__ import annotations

import statistics
import time
import tracemalloc
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Measurement:
    median_s: float
    p90_s: float
    peak_mb: float
    timings_s: list[float] = field(default_factory=list)
    result: Any = None

    def row(self, **extra: Any) -> dict[str, Any]:
        """Flat dict ready for a results.csv line."""
        return {**extra, "median_s": round(self.median_s, 4), "p90_s": round(self.p90_s, 4),
                "peak_mb": round(self.peak_mb, 1), "repeats": len(self.timings_s)}

    def __str__(self) -> str:
        return (f"median={self.median_s:.3f}s p90={self.p90_s:.3f}s "
                f"peak_py_mem={self.peak_mb:.1f}MB (n={len(self.timings_s)})")


def _p90(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(0.9 * (len(ordered) - 1)))]


def measure(fn: Callable[[], Any], repeats: int = 5, warmup: int = 1,
            track_memory: bool = True) -> Measurement:
    """Run ``fn`` ``warmup`` times untimed, then ``repeats`` times timed.

    Returns median and p90 wall time, the raw timings, the last result and,
    if ``track_memory``, the peak Python memory measured on ONE extra untimed
    run (tracemalloc slows code down, so it never pollutes the timings).
    GPU and native memory are not measured.
    """
    for _ in range(warmup):
        fn()
    timings: list[float] = []
    result = None
    for _ in range(repeats):
        t0 = time.perf_counter()
        result = fn()
        timings.append(time.perf_counter() - t0)
    peak = 0
    if track_memory:
        tracemalloc.start()
        fn()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    return Measurement(statistics.median(timings), _p90(timings), peak / 1e6, timings, result)
