"""Verify matched EXP03 gateway-variant preflights."""

import argparse
import json
from pathlib import Path

import numpy as np

from run_job import load_job, verify_preflight
from validate_matched_design import validate as validate_sobol
from experiment_common import load_samples, read_json
from src.simulation_pipeline.sampling.gateway_projection import project_without_gateway


def validate_pair(manifest, with_id, without_id):
    a, ah, mh = load_job(manifest, with_id)
    b, bh, mh_b = load_job(manifest, without_id)
    if a["variant"] != "with_gateway" or b["variant"] != "without_gateway":
        raise ValueError("Expected with-gateway and without-gateway jobs in that order.")
    excluded = {"id", "variant", "parameter_groups", "output_dir",
                "expected_configurations", "expected_simulations"}
    if {k: v for k, v in a.items() if k not in excluded} != {
        k: v for k, v in b.items() if k not in excluded
    } or mh != mh_b:
        raise ValueError("Paired jobs differ in shared settings.")
    ast = verify_preflight(a, ah, mh)
    bst = verify_preflight(b, bh, mh)
    if ast["provenance"] != bst["provenance"] or ast["environment"] != bst["environment"]:
        raise ValueError("Paired jobs have different source or environment.")
    ar = Path(a["output_dir"]) / "preflight" / f"allocation_seed_{a['resource_allocation_seed']}"
    br = Path(b["output_dir"]) / "preflight" / f"allocation_seed_{b['resource_allocation_seed']}"
    if a["method"] == "sobol":
        return validate_sobol(ar, br, a["model"]["json"])
    source = read_json(ar / "sensitivity_analysis_inputs" / "sa_config.json")
    target = read_json(br / "sensitivity_analysis_inputs" / "sa_config.json")
    problem, matrix, retained = project_without_gateway(
        source["problem"], np.asarray(source["samples"]), a["morris_levels"]
    )
    if problem != target["problem"] or not np.array_equal(matrix, np.asarray(target["samples"])):
        raise ValueError("Five-group Morris design differs from the prescribed projection.")
    ac, bc = load_samples(ar), load_samples(br)
    baseline = read_json(a["model"]["json"])["gateway_branching_probabilities"]
    for index, source_id in enumerate(retained):
        x, y = dict(ac[str(source_id)]), dict(bc[str(index)])
        if y.pop("gateway_branching_probabilities") != baseline:
            raise ValueError(f"Gateway baseline changed for sample {index}.")
        x.pop("gateway_branching_probabilities")
        if x != y:
            raise ValueError(f"Shared configuration differs for sample {index}.")
    return {"six_group_configurations": len(ac), "five_group_configurations": len(bc),
            "matched_shared_configurations": len(retained), "gateway_baseline_exact": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--with-id", required=True)
    parser.add_argument("--without-id", required=True)
    args = parser.parse_args()
    print(json.dumps(validate_pair(args.manifest, args.with_id, args.without_id), indent=2))


if __name__ == "__main__":
    main()
