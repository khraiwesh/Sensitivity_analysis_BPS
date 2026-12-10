"""Validate generation-only first/total-order paired Sobol outputs."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

PACKAGE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.sampling.sobol_gateway_projection import (
    project_sobol_without_gateway,
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def configurations(root):
    result = {}
    for path in sorted((root / "samples").glob("samples_sobol_*.json")):
        chunk = read(path)
        if set(chunk).intersection(result):
            raise ValueError(f"Duplicate sample IDs in {path}")
        result.update(chunk)
    return result


def validate(a_root, b_root, baseline_path):
    a_root, b_root = Path(a_root), Path(b_root)
    a = read(a_root / "sensitivity_analysis_inputs" / "sampling_design.json")
    b = read(b_root / "sensitivity_analysis_inputs" / "sampling_design.json")
    problem, matrix, retained = project_sobol_without_gateway(
        a["problem"], np.asarray(a["samples"])
    )
    if b["problem"] != problem or not np.array_equal(matrix, np.asarray(b["samples"])):
        raise ValueError("Five-group design is not the exact six-group projection.")
    a_configs, b_configs = configurations(a_root), configurations(b_root)
    if set(a_configs) != {str(i) for i in range(len(a["samples"]))}:
        raise ValueError("Six-group configuration IDs are incomplete.")
    if set(b_configs) != {str(i) for i in range(len(matrix))}:
        raise ValueError("Five-group configuration IDs are incomplete.")
    baseline = read(baseline_path)["gateway_branching_probabilities"]
    for index, source in enumerate(retained):
        source_config = dict(a_configs[str(source)])
        projected_config = dict(b_configs[str(index)])
        if projected_config.pop("gateway_branching_probabilities") != baseline:
            raise ValueError(f"Gateway baseline changed for sample {index}.")
        source_config.pop("gateway_branching_probabilities")
        if source_config != projected_config:
            raise ValueError(f"Shared configuration differs for sample {index}.")
    return {"six_group_configurations": len(a_configs),
            "five_group_configurations": len(b_configs),
            "matched_shared_configurations": len(retained),
            "gateway_baseline_exact": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-gateway", required=True, type=Path)
    parser.add_argument("--without-gateway", required=True, type=Path)
    parser.add_argument("--baseline-json", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.with_gateway, args.without_gateway,
                              args.baseline_json), indent=2))


if __name__ == "__main__":
    main()
