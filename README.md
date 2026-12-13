# outage-root-cause

[![ci](https://github.com/hruthik29/outage-root-cause/actions/workflows/ci.yml/badge.svg)](https://github.com/hruthik29/outage-root-cause/actions/workflows/ci.yml)

Names the service that caused an outage, from metrics alone.

When one service fails, its neighbours spike too, so ranking by the biggest spike blames
bystanders. This tool looks for the service whose metrics moved and **stayed** moved. It needs no
training, service map or language model.

**[Diagnose a real outage yourself](https://hruthik29.github.io/outage-root-cause/)**

![Five services during an outage, with the cause marked](docs/screenshot.png)

## At a glance

| | |
|---|---|
| **Problem** | In an outage every graph moves, and the loudest one is often a bystander |
| **Approach** | Rank services by how far their metrics moved and stayed moved, ignoring the minutes before the alert |
| **Built with** | Python, pandas and NumPy |
| **Tested on** | 735 recorded outages, 360 of them unseen until the method was fixed |

In this outage `checkoutservice` broke. This method ranks it first. Ranking by the biggest spike puts it fourth:

<img src="docs/diagnosis.png" width="680" alt="The service that broke is ranked first, while the biggest spike points elsewhere">

## Results

Measured on [RCAEval](https://github.com/phamquiluan/RCAEval): 735 recordings of three real
microservice systems, each with one injected fault. The method was built on RE1 only. RE2 and RE3
were opened once it was fixed.

How often the true cause is ranked first (and in the top three):

| Recordings | Outages | This method | Biggest spike | Biggest spike, robust |
|---|---|---|---|---|
| RE1, used to build it | 375 | 92% (97%) | 56% (86%) | 25% (73%) |
| **RE2, unseen** | 270 | **93% (97%)** | 76% (92%) | 29% (87%) |
| RE3, unseen, code bugs | 90 | 74% (93%) | 72% (94%) | 13% (83%) |

Those numbers assume an alert that fires the moment the fault starts. Real ones are late, and by
then the fault is part of what looks normal. On RE2:

| Alert is late by | 0 | 1 min | 2 min | 3 min |
|---|---|---|---|---|
| **This method** | **93%** | **93%** | **94%** | **92%** |
| This method, not skipping the minutes before the alert | 93% | 94% | 88% | 79% |
| Biggest spike | 76% | 23% | 10% | 7% |
| Biggest spike, robust | 29% | 26% | 25% | 22% |

<img src="docs/late-alerts.png" width="680" alt="Accuracy as the alert gets later: this method stays near 93% and the spike method falls to 7%">

The baselines are my own short implementations. "Biggest spike" is the largest deviation from the
mean in standard deviations; "robust" uses the median and interquartile range, like the scoring
step in BARO. Neither stands in for a full published method.

## Use it

```sh
uvx --from git+https://github.com/hruthik29/outage-root-cause outage-root-cause diagnose metrics.csv --alert 1705353900
```

The file has a `time` column in seconds, then one column per metric named `service_metric`, such as
`checkout_latency`.

## How it works

1. Take normal behaviour from before the alert, skipping the last five minutes.
2. Take the first five minutes after it.
3. For each metric, divide the change in its median by its normal range. A median ignores brief
   spikes. The range has a floor of 20% of the metric's level, so a flat line that twitches does
   not look infinite.
4. Add up the logs of those changes for each service, and rank.

## Limits

- **Lost packets are hard**: 67% on RE2, against 89% for delays and 100% for the rest.
- **Code bugs are barely better than the spike method** (RE3 above).
- **It needs about a minute.** With 30 seconds of data it scores 58%, and the spike method 74%.
- It assumes one cause, and that the cause is a service that reports metrics.
- The test systems are demo applications with injected faults and steady load. Real outages are
  messier, and a traffic surge that lasts would look like a fault.

## Where things are

| Path | What it does |
|---|---|
| [`src/outage_root_cause/diagnose.py`](src/outage_root_cause/diagnose.py) | The method |
| [`src/outage_root_cause/cli.py`](src/outage_root_cause/cli.py) | The command |
| [`src/outage_root_cause/benchmark.py`](src/outage_root_cause/benchmark.py) | The baselines and the scoring |
| [`results/rcaeval.csv`](results/rcaeval.csv) | The rank of the true cause in every outage |
| [`site/`](site/) | The browser demo |

## Development

```sh
uv sync
uv run ruff check . && uv run mypy && uv run pytest
uv run outage-root-cause benchmark data    # with RCAEval downloaded into data/
```

Every case's result is in [`results/rcaeval.csv`](results/rcaeval.csv). Recordings on the demo page
come from RCAEval, © Luan Pham and co-authors, MIT licence.
