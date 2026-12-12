"""Which service broke? Ranked by how far, and for how long, its metrics moved.

When one service fails, its neighbours spike too. Ranking by the biggest spike therefore blames
bystanders, and gets worse the longer you watch, because every service spikes eventually. The
cause is the service whose metrics moved and *stayed* moved.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import pandas as pd

Floats = npt.NDArray[np.float64]

# Chosen on RCAEval RE1. Not changed after RE2 and RE3 were opened.
QUIET_FLOOR = 0.2  # a metric must move by a fifth of its own level to count as one unit
GAP_SECONDS = 300  # alerts fire late, so the minutes just before one are not "normal"
WINDOW_SECONDS = 300  # how much of the incident to read


@dataclass(frozen=True)
class Evidence:
    metric: str
    shift: float  # sustained move, in units of the metric's normal variation
    before: float
    during: float


@dataclass(frozen=True)
class Suspect:
    service: str
    score: float
    evidence: tuple[Evidence, ...]  # strongest first


def sustained_shift(before: Floats, during: Floats) -> Floats:
    """How far each column's typical value moved, relative to how much it normally varies."""
    usual = np.median(before, axis=0)
    spread = np.subtract(*np.percentile(before, [90, 10], axis=0))
    unit = np.maximum(spread, np.maximum(QUIET_FLOOR * np.abs(usual), 1e-9))
    return np.asarray(np.abs(np.median(during, axis=0) - usual) / unit, dtype=np.float64)


def split(
    metrics: pd.DataFrame, alert: float, gap: float = GAP_SECONDS, window: float = WINDOW_SECONDS
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Rows from normal running, and rows from the incident. `time` is in seconds."""
    time = metrics["time"]
    values = metrics.drop(columns="time").ffill().fillna(0.0)
    history = alert - time.min()
    # With little history, half of it is better than none.
    before = values[time < alert - min(gap, history / 2)]
    during = values[(time >= alert) & (time < alert + window)]
    if len(before) < 10 or len(during) < 10:
        raise ValueError("needs at least 10 samples before the alert and 10 after it")
    return before, during


def diagnose(
    metrics: pd.DataFrame,
    alert: float,
    *,
    gap: float = GAP_SECONDS,
    window: float = WINDOW_SECONDS,
) -> list[Suspect]:
    """Rank services, most likely cause first.

    `metrics` has a `time` column in seconds and one column per metric, named `service_metric`.
    """
    before, during = split(metrics, alert, gap, window)
    shifts = sustained_shift(before.to_numpy(float), during.to_numpy(float))
    groups: dict[str, list[Evidence]] = defaultdict(list)
    for i, column in enumerate(before.columns):
        service, _, metric = str(column).rpartition("_")
        if not service:
            raise ValueError(f"column {column!r} is not named service_metric")
        groups[service].append(
            Evidence(
                metric,
                float(shifts[i]),
                float(np.median(before.iloc[:, i])),
                float(np.median(during.iloc[:, i])),
            )
        )
    suspects = [
        # A log, so several metrics moving together can outweigh one that moved enormously.
        Suspect(
            service,
            float(sum(np.log1p(e.shift) for e in evidence)),
            tuple(sorted(evidence, key=lambda e: -e.shift)),
        )
        for service, evidence in groups.items()
    ]
    return sorted(suspects, key=lambda s: (-s.score, s.service))
