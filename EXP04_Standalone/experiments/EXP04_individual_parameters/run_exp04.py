#!/usr/bin/env python3
"""Execute explicitly requested EXP04 Prosimos analyses."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
from src.simulation_pipeline.individual_parameter_analysis import (
    MORRIS_SEEDS,
    MORRIS_TRAJECTORY_SIZES,
    SUPPORTED_DATASETS,
    extract_exp04_parameters,
)
from src.simulation_pipeline.individual_parameter_execution import (
    run_individual_morris_analysis,
    run_resource_number_analysis,
)

from generate_exp04 import MEDIUM_CONFIGURATION_G, load_dataset


def _common_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("--dataset", choices=SUPPORTED_DATASETS, required=True)
    command.add_argument("--cases", type=int, required=True)
    command.add_argument("--replications", type=int)
    command.add_argument("--simulation-seed", type=int, default=1000)
    command.add_argument("--simulation-seeds", type=int, nargs="+")
    command.add_argument("--workers", type=int, default=1)
    command.add_argument("--batch-size", type=int)
    command.add_argument("--calendar-seed", type=int, default=100)
    command.add_argument("--store", type=Path, required=True)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run explicitly requested EXP04 Prosimos simulations. "
            "Configurations are generated on demand and are not written as a full set."
        )
    )
    commands = parser.add_subparsers(dest="command", required=True)

    morris = commands.add_parser("morris", help="Run one conditional Morris analysis.")
    _common_arguments(morris)
    morris.add_argument("--group", choices=("TRD", "RC", "GW", "AD", "AC"), required=True)
    morris.add_argument(
        "--trajectories",
        type=int,
        choices=(1, *MORRIS_TRAJECTORY_SIZES),
        required=True,
    )
    morris.add_argument(
        "--sampling-seed", type=int, choices=MORRIS_SEEDS, required=True
    )
    morris.add_argument(
        "--engineering-smoke",
        action="store_true",
        help="Required for T=1; marks a technical pilot, not a scientific design.",
    )
    morris.add_argument(
        "--extend-from",
        type=Path,
        help="Reuse a prior trajectory prefix only after exact design/configuration verification.",
    )

    rn = commands.add_parser("rn", help="Run paired RN capacity interventions.")
    _common_arguments(rn)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "morris":
        if args.trajectories == 1 and not args.engineering_smoke:
            parser.error("T=1 is reserved for engineering smoke tests; pass --engineering-smoke.")
        if args.trajectories != 1 and args.engineering_smoke:
            parser.error("--engineering-smoke is only valid with --trajectories 1.")

    data, bpmn_path, fingerprint = load_dataset(args.dataset)
    json_model_path = REPOSITORY_ROOT / "models" / "model_manifest.json"
    manifest = json.loads(json_model_path.read_text(encoding="utf-8"))
    model_json_path = REPOSITORY_ROOT / "models" / manifest["models"][args.dataset]["json"]
    configuration_g = ConfigurationGMagnitudes.from_mapping(MEDIUM_CONFIGURATION_G)

    shared = {
        "dataset": args.dataset,
        "json_model_path": model_json_path,
        "bpmn_path": bpmn_path,
        "model_fingerprint": fingerprint,
        "requested_cases": args.cases,
        "store_dir": args.store,
        "simulation_seed": args.simulation_seed,
        "simulation_seeds": args.simulation_seeds,
        "replications": args.replications,
        "calendar_seed": args.calendar_seed,
        "n_jobs": args.workers,
        "batch_size": args.batch_size,
    }

    if args.command == "morris":
        result = run_individual_morris_analysis(
            **shared,
            group=args.group,
            data=data,
            configuration_g=configuration_g,
            n_trajectories=args.trajectories,
            sampling_seed=args.sampling_seed,
            extend_from=args.extend_from,
        )
    else:
        extracted = extract_exp04_parameters(
            data, bpmn_path=bpmn_path, calendar_seed=args.calendar_seed
        )
        result = run_resource_number_analysis(
            **shared,
            data=data,
            resource_numbers=extracted[0]["resource_numbers"],
        )

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["state"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
