"""Accuracy on RCAEval: 735 faults injected into three real microservice systems.

RE1 was used to build the method. RE2 and RE3 were opened once it was fixed.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from outage_root_cause.diagnose import Floats, diagnose, split

Ranker = Callable[[pd.DataFrame, float, float], list[str]]


def cases(folder: Path, suite: str | None = None) -> Iterator[tuple[Any, pd.DataFrame]]:
    index = pd.read_parquet(folder / "cases.parquet")
    for case in index.itertuples():
        if suite is None or case.suite == suite:
            found = next(folder.rglob(f"{case.case}/metrics.parquet"))
            metrics = pd.read_parquet(found)
            # Some RE1 files carry a second `time` column.
            yield case, metrics.loc[:, ~metrics.columns.duplicated()]


def steady_shift(metrics: pd.DataFrame, alert: float, window: float) -> list[str]:
    return [s.service for s in diagnose(metrics, alert, window=window)]


def without_gap(metrics: pd.DataFrame, alert: float, window: float) -> list[str]:
    return [s.service for s in diagnose(metrics, alert, window=window, gap=0)]


def biggest_spike(metrics: pd.DataFrame, alert: float, window: float) -> list[str]:
    """The usual baseline: largest deviation from the mean, in standard deviations."""
    before, during = split(metrics, alert, 0, window)
    return _by_best(before, _spike(before.to_numpy(float), during.to_numpy(float), robust=False))


def biggest_spike_robust(metrics: pd.DataFrame, alert: float, window: float) -> list[str]:
    """The same with median and interquartile range, the scoring step used by BARO."""
    before, during = split(metrics, alert, 0, window)
    return _by_best(before, _spike(before.to_numpy(float), during.to_numpy(float), robust=True))


def _spike(before: Floats, during: Floats, *, robust: bool) -> Floats:
    if robust:
        centre = np.median(before, axis=0)
        spread = np.subtract(*np.percentile(before, [75, 25], axis=0))
    else:
        centre, spread = before.mean(axis=0), before.std(axis=0)
    unit = np.where(spread == 0, 1, spread)
    return np.asarray(np.max(np.abs(during - centre) / unit, axis=0), dtype=np.float64)


def _by_best(before: pd.DataFrame, scores: Floats) -> list[str]:
    best: dict[str, float] = defaultdict(float)
    for column, score in zip(before.columns, scores, strict=True):
        service = str(column).rpartition("_")[0]
        best[service] = max(best[service], float(score))
    return sorted(best, key=lambda s: (-best[s], s))


METHODS: dict[str, Ranker] = {
    "this method": steady_shift,
    "biggest spike": biggest_spike,
    "biggest spike, robust": biggest_spike_robust,
}


def ranks(
    folder: Path, methods: dict[str, Ranker], *, window: float = 300, late: float = 0
) -> pd.DataFrame:
    """Where each method placed the true cause; 1 is first. `late` delays the alert."""
    rows = []
    for case, metrics in cases(folder):
        for name, method in methods.items():
            order = method(metrics, case.inject_time + late, window)
            cause = case.root_cause_service
            rows.append(
                {
                    "case": case.case,
                    "suite": case.suite,
                    "system": case.system_name,
                    "fault": case.fault,
                    "method": name,
                    "rank": order.index(cause) + 1 if cause in order else 10_000,
                }
            )
    return pd.DataFrame(rows)


def accuracy(found: pd.DataFrame, *by: str) -> pd.DataFrame:
    """Top-1 and top-3 accuracy, and Avg@5: the mean of top-1 to top-5."""
    grouped = found.groupby([*by, "method"])["rank"]
    return pd.DataFrame(
        {
            "top1": grouped.apply(lambda r: (r <= 1).mean()),
            "top3": grouped.apply(lambda r: (r <= 3).mean()),
            "avg5": grouped.apply(lambda r: np.mean([(r <= k).mean() for k in range(1, 6)])),
            "cases": grouped.size(),
        }
    ).round(3)
