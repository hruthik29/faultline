"""outage-root-cause diagnose | benchmark"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from outage_root_cause.diagnose import GAP_SECONDS, WINDOW_SECONDS, diagnose


def _diagnose(args: argparse.Namespace) -> int:
    read = pd.read_parquet if args.file.suffix == ".parquet" else pd.read_csv
    metrics = read(args.file)
    if "time" not in metrics:
        print("the file needs a `time` column in seconds", file=sys.stderr)
        return 2
    try:
        suspects = diagnose(metrics, args.alert, gap=args.gap, window=args.window)
    except ValueError as problem:
        print(problem, file=sys.stderr)
        return 2
    for place, s in enumerate(suspects[: args.top], 1):
        print(f"{place}. {s.service}  (score {s.score:.1f})")
        for e in s.evidence[:3]:
            if e.shift >= 1:
                print(f"     {e.metric}: {e.before:.4g} -> {e.during:.4g}  ({e.shift:.1f}x normal)")
    return 0


def _benchmark(args: argparse.Namespace) -> int:
    from outage_root_cause.benchmark import METHODS, accuracy, ranks

    found = ranks(args.folder, METHODS, window=args.window, late=args.late)
    print(accuracy(found, "suite").to_string())
    if args.save:
        found.to_csv(args.save, index=False, lineterminator="\n")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="outage-root-cause")
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("diagnose", help="rank services for one incident")
    p.add_argument("file", type=Path, help="CSV or Parquet: time, then service_metric columns")
    p.add_argument("--alert", type=float, required=True, help="when the alert fired, in seconds")
    p.add_argument("--gap", type=float, default=GAP_SECONDS, help="seconds before it to ignore")
    p.add_argument("--window", type=float, default=WINDOW_SECONDS, help="seconds after it to read")
    p.add_argument("--top", type=int, default=3)
    p.set_defaults(run=_diagnose)
    p = commands.add_parser("benchmark", help="measure accuracy on RCAEval")
    p.add_argument("folder", type=Path)
    p.add_argument("--window", type=float, default=WINDOW_SECONDS)
    p.add_argument("--late", type=float, default=0, help="seconds by which the alert is late")
    p.add_argument("--save", type=Path, help="write every case's result to a CSV")
    p.set_defaults(run=_benchmark)
    args = parser.parse_args()
    sys.exit(args.run(args))


if __name__ == "__main__":
    main()
