#!/usr/bin/env python3
"""Generate EXP04 sensitivity and hierarchical reports from recovery records."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "backend"))

from src.simulation_pipeline.individual_parameter_reporting import (
    analyze_exp04_store,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Analyze completed EXP04 recovery data offline. "
            "This command does not invoke a simulator."
        )
    )
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--screening-results",
        type=Path,
        help=(
            "EXP03 recovery-job import descriptor; source runs are revalidated "
            "and analyzed offline before screening is used."
        ),
    )
    parser.add_argument("--bootstrap-resamples", type=int, default=2000)
    parser.add_argument("--bootstrap-seed", type=int, default=100)
    parser.add_argument("--near-tie-abs-tolerance", type=float, default=0.0)
    parser.add_argument("--near-tie-rel-tolerance", type=float, default=0.01)
    parser.add_argument(
        "--impact-thresholds",
        type=Path,
        help="JSON object mapping ACT/APT/AWT to pre-specified KPI-unit thresholds.",
    )
    parser.add_argument(
        "--convergence-mu-star-relative-tolerance",
        type=float,
        help="Optional maximum relative mu-star change for convergence screening.",
    )
    parser.add_argument(
        "--convergence-minimum-spearman",
        type=float,
        help="Optional minimum Spearman correlation for convergence screening.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    thresholds = None
    if args.impact_thresholds is not None:
        thresholds = json.loads(args.impact_thresholds.read_text(encoding="utf-8"))
        if not isinstance(thresholds, dict):
            raise ValueError("--impact-thresholds must contain a JSON object.")
    summary = analyze_exp04_store(
        store_dir=args.store,
        output_dir=args.output,
        screening_results=args.screening_results,
        bootstrap_resamples=args.bootstrap_resamples,
        bootstrap_seed=args.bootstrap_seed,
        near_tie_abs_tolerance=args.near_tie_abs_tolerance,
        near_tie_rel_tolerance=args.near_tie_rel_tolerance,
        impact_thresholds=thresholds,
        convergence_mu_star_relative_tolerance=(
            args.convergence_mu_star_relative_tolerance
        ),
        convergence_minimum_spearman=args.convergence_minimum_spearman,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
