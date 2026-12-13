from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from outage_root_cause.benchmark import biggest_spike
from outage_root_cause.diagnose import diagnose

ALERT = 1200


@pytest.fixture
def incident() -> pd.DataFrame:
    """`orders` runs hot for the whole incident; `web` has one huge but brief spike."""
    rng, n = np.random.default_rng(0), 1800
    frame = pd.DataFrame({"time": np.arange(n)})
    for service in ("web", "orders", "cart"):
        frame[f"{service}_cpu"] = rng.normal(10, 0.5, n)
        frame[f"{service}_latency"] = rng.normal(50, 3, n)
    frame.loc[ALERT:, "orders_cpu"] += 25
    frame.loc[ALERT:, "orders_latency"] += 30
    frame.loc[ALERT + 60 : ALERT + 62, "web_latency"] = 9000
    return frame


def test_a_lasting_shift_outranks_a_bigger_spike(incident: pd.DataFrame) -> None:
    assert biggest_spike(incident, ALERT, 300)[0] == "web"
    first = diagnose(incident, ALERT)[0]
    assert first.service == "orders"
    assert first.evidence[0].metric == "cpu"
    assert first.evidence[0].before == pytest.approx(10, abs=0.2)
    assert first.evidence[0].during == pytest.approx(35, abs=0.2)


def test_a_late_alert_needs_the_gap(incident: pd.DataFrame) -> None:
    """Five minutes late, the fault has become part of what looks normal."""
    late = ALERT + 280
    with_gap, without = diagnose(incident, late)[0], diagnose(incident, late, gap=0)[0]
    assert with_gap.service == "orders"
    assert with_gap.score > 2 * without.score


def test_a_flat_metric_that_barely_moves_is_not_infinite(incident: pd.DataFrame) -> None:
    incident["cart_memory"] = 100.0
    incident.loc[ALERT:, "cart_memory"] = 100.5
    assert diagnose(incident, ALERT)[0].service == "orders"


def test_gaps_in_the_data_are_filled(incident: pd.DataFrame) -> None:
    incident.loc[::7, "orders_cpu"] = np.nan
    assert diagnose(incident, ALERT)[0].service == "orders"


def test_bad_input_is_refused(incident: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="samples"):
        diagnose(incident, 5)
    with pytest.raises(ValueError, match="service_metric"):
        diagnose(incident.rename(columns={"web_cpu": "cpu"}), ALERT)


def test_command_line(incident: pd.DataFrame, tmp_path: Path) -> None:
    file = tmp_path / "metrics.csv"
    incident.to_csv(file, index=False)
    command = [sys.executable, "-m", "outage_root_cause.cli", "diagnose", str(file)]
    command += ["--alert", str(ALERT)]
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("1. orders")
