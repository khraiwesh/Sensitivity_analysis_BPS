"""Prepare immutable EXP03 job descriptions; no simulations are executed."""

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "EXP01_independent_seeds"))
from experiment_common import PACKAGE, load_models, read_json, sha256

sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes

SHARED = ["TRD", "AD", "RC", "AC", "RN"]
KPIS = {"cycle_time", "processing_time", "waiting_time"}
MAGNITUDES = {"trd_f", "ad_f", "rc_f", "ac_f", "gateway_aitchison_step", "resource_quantity_f"}


def require_local(path):
    attributes = getattr(Path(path).stat(), "st_file_attributes", 0)
    if attributes & (0x1000 | 0x40000 | 0x400000):
        raise ValueError(f"Refusing to read an offline or recall-on-access file: {path}")


def _integer(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}.")
    return value


def validate_plan(plan):
    required = {
        "datasets", "methods", "sampling_seeds", "calendar_seed",
        "resource_allocation_seed", "simulation_seed", "cases", "replications",
        "max_workers", "completion_diagnostics", "kpis", "configuration_g",
    }
    allowed = required | {"morris_trajectories", "morris_levels", "sobol_n"}
    if not isinstance(plan, dict) or set(plan) - allowed or required - set(plan):
        raise ValueError("Plan has missing or unrecognized fields.")
    for name in ("datasets", "methods", "sampling_seeds", "kpis"):
        values = plan[name]
        if not isinstance(values, list) or not values or len(set(values)) != len(values):
            raise ValueError(f"{name} must be a nonempty list without duplicates.")
    if any(not isinstance(dataset, str) or not dataset or
           not all(c.isalnum() or c in "_-" for c in dataset) for dataset in plan["datasets"]):
        raise ValueError("Invalid dataset identifier.")
    if set(plan["methods"]) - {"morris", "sobol"} or set(plan["kpis"]) - KPIS:
        raise ValueError("Unrecognized method or KPI.")
    for seed in plan["sampling_seeds"]:
        _integer(seed, "sampling seed")
        if seed > 2**32 - 1:
            raise ValueError("Sampling seed exceeds uint32.")
    for key in ("calendar_seed", "resource_allocation_seed", "simulation_seed"):
        _integer(plan[key], key)
    for key in ("cases", "replications", "max_workers"):
        _integer(plan[key], key, 1)
    if plan["simulation_seed"] + plan["replications"] - 1 > 2**32 - 1:
        raise ValueError("Simulation seed schedule exceeds uint32.")
    if plan["completion_diagnostics"] is not True:
        raise ValueError("EXP03 requires completion diagnostics.")
    if "morris" in plan["methods"]:
        _integer(plan.get("morris_trajectories"), "morris_trajectories", 1)
        if plan.get("morris_levels") != 4:
            raise ValueError("EXP03 requires the four-level reference design.")
    if "sobol" in plan["methods"]:
        n = _integer(plan.get("sobol_n"), "sobol_n", 1)
        if n & (n - 1):
            raise ValueError("sobol_n must be a power of two.")
    if not isinstance(plan["configuration_g"], dict) or set(plan["configuration_g"]) != MAGNITUDES:
        raise ValueError("configuration_g must specify exactly the six perturbation magnitudes.")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
           for v in plan["configuration_g"].values()):
        raise ValueError("Perturbation magnitudes must be finite numbers.")
    ConfigurationGMagnitudes.from_mapping({
        **plan["configuration_g"],
        "resource_allocation_seed": plan["resource_allocation_seed"],
    })
    return plan


def prepare(plan_path, registry_path, jobs_dir, output_root):
    plan_path, registry_path = Path(plan_path).resolve(), Path(registry_path).resolve()
    jobs_dir, output_root = Path(jobs_dir).resolve(), Path(output_root).resolve()
    if (jobs_dir.is_relative_to(PACKAGE) or output_root.is_relative_to(PACKAGE)
            or jobs_dir == output_root or jobs_dir.is_relative_to(output_root)
            or output_root.is_relative_to(jobs_dir)):
        raise ValueError("Choose separate job and output directories outside the package.")
    if jobs_dir.exists():
        raise FileExistsError(f"Jobs directory already exists: {jobs_dir}")
    require_local(plan_path)
    require_local(registry_path)
    plan = validate_plan(read_json(plan_path))
    registry = read_json(registry_path)
    for dataset in plan["datasets"]:
        for kind in ("bpmn", "json"):
            require_local((registry_path.parent / registry[dataset][kind]).resolve())
    models = load_models(registry_path, plan["datasets"])
    jobs = []
    for dataset, method, seed, variant in itertools.product(
        plan["datasets"], plan["methods"], plan["sampling_seeds"], ("with_gateway", "without_gateway")
    ):
        groups = SHARED + (["GW"] if variant == "with_gateway" else [])
        size = plan["morris_trajectories"] if method == "morris" else plan["sobol_n"]
        rows = size * (len(groups) + (1 if method == "morris" else 2))
        job_id = f"{dataset}_{method}_s{seed}_{variant}"
        destination = output_root / job_id
        if destination.exists():
            raise FileExistsError(f"Job output already exists: {destination}")
        job = {
            "schema_version": 1, "id": job_id, "dataset": dataset, "method": method,
            "variant": variant, "parameter_groups": groups, "sampling_seed": seed,
            "calendar_seed": plan["calendar_seed"], "resource_allocation_seed": plan["resource_allocation_seed"],
            "simulation_seed": plan["simulation_seed"], "cases": plan["cases"],
            "replications": plan["replications"], "max_workers": plan["max_workers"],
            "completion_diagnostics": True, "kpis": plan["kpis"],
            "configuration_g": plan["configuration_g"], "sample_size": size,
            "morris_levels": 4 if method == "morris" else None,
            "gateway_reference_morris_delta": 0.6 if method == "sobol" else None,
            "expected_configurations": rows, "expected_simulations": rows * plan["replications"],
            "model": models[dataset], "output_dir": str(destination),
        }
        jobs.append(job)
    jobs_dir.mkdir(parents=True)
    entries = []
    for job in jobs:
        path = jobs_dir / (job["id"] + ".json")
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(job, stream, indent=2, allow_nan=False)
            stream.write("\n")
        entries.append({"id": job["id"], "path": path.name, "sha256": sha256(path)})
    result = {"schema_version": 1, "plan_sha256": sha256(plan_path),
              "registry_sha256": sha256(registry_path), "jobs": entries}
    with (jobs_dir / "jobs.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--outputs", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.plan, args.models, args.jobs, args.outputs)
    print(f"Prepared {len(result['jobs'])} independent jobs.")


if __name__ == "__main__":
    main()
