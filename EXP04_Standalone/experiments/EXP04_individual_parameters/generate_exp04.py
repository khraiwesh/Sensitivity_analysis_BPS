#!/usr/bin/env python3
"""Generate EXP04 configuration sets without running simulations."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
from src.simulation_pipeline.individual_parameter_analysis import (
    MORRIS_SEEDS,
    MORRIS_TRAJECTORY_SIZES,
    SUPPORTED_DATASETS,
    extract_exp04_parameters,
    write_individual_morris_generation,
    write_resource_number_intervention_generation,
)


MEDIUM_CONFIGURATION_G = {
    "trd_f": 0.2,
    "ad_f": 0.2,
    "rc_f": 0.2,
    "ac_f": 0.2,
    "gateway_aitchison_step": 0.23,
    "resource_quantity_f": 0.2,
    "resource_allocation_seed": 7,
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_dataset(
    dataset: str,
) -> tuple[dict[str, Any], Path, dict[str, str]]:
    manifest_path = REPOSITORY_ROOT / "models" / "model_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = manifest.get("models", {}).get(dataset)
    if not entry:
        raise ValueError(f"No model fingerprint is registered for {dataset}.")

    model_path = REPOSITORY_ROOT / "models" / entry["json"]
    bpmn_path = REPOSITORY_ROOT / "models" / entry["bpmn"]
    for path, hash_key in (
        (model_path, "json_sha256"),
        (bpmn_path, "bpmn_sha256"),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"Registered model file is missing: {path}")
        if _sha256(path) != entry[hash_key]:
            raise ValueError(f"Model fingerprint mismatch for {path}.")
    return (
        json.loads(model_path.read_text(encoding="utf-8")),
        bpmn_path,
        {
            "json_sha256": entry["json_sha256"],
            "bpmn_sha256": entry["bpmn_sha256"],
        },
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate EXP04 configurations only; this command never simulates."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    morris = commands.add_parser("morris", help="Generate conditional Morris files.")
    morris.add_argument("--dataset", choices=SUPPORTED_DATASETS, required=True)
    morris.add_argument("--group", choices=("TRD", "RC", "GW", "AD", "AC"), required=True)
    morris.add_argument(
        "--trajectories",
        type=int,
        choices=MORRIS_TRAJECTORY_SIZES,
        required=True,
    )
    morris.add_argument(
        "--sampling-seed", type=int, choices=MORRIS_SEEDS, required=True
    )
    morris.add_argument("--calendar-seed", type=int, default=100)
    morris.add_argument("--output", type=Path, required=True)

    resource_numbers = commands.add_parser(
        "rn", help="Generate paired resource-capacity interventions."
    )
    resource_numbers.add_argument("--dataset", choices=SUPPORTED_DATASETS, required=True)
    resource_numbers.add_argument(
        "--simulation-seeds", type=int, nargs="+", required=True
    )
    resource_numbers.add_argument("--calendar-seed", type=int, default=100)
    resource_numbers.add_argument("--output", type=Path, required=True)
    return parser


def main() -> int:
    args = _parser().parse_args()
    data, bpmn_path, fingerprint = load_dataset(args.dataset)
    extracted = extract_exp04_parameters(
        data, bpmn_path=bpmn_path, calendar_seed=args.calendar_seed
    )

    if args.command == "morris":
        from src.simulation_pipeline.individual_parameter_analysis import (
            build_individual_morris_design,
        )

        design = build_individual_morris_design(
            dataset=args.dataset,
            group=args.group,
            data=data,
            bpmn_path=bpmn_path,
            n_trajectories=args.trajectories,
            seed=args.sampling_seed,
            calendar_seed=args.calendar_seed,
            configuration_g=ConfigurationGMagnitudes.from_mapping(
                MEDIUM_CONFIGURATION_G
            ),
            extracted_parameters=extracted,
        )
        manifest = write_individual_morris_generation(
            args.output,
            data,
            design,
            model_fingerprint=fingerprint,
        )
    else:
        tables, _ = extracted
        manifest = write_resource_number_intervention_generation(
            args.output,
            data,
            tables["resource_numbers"],
            dataset=args.dataset,
            simulation_seeds=args.simulation_seeds,
            model_fingerprint=fingerprint,
        )

    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
