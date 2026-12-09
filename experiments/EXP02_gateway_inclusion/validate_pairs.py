"""Verify paired EXP02 designs and, optionally, completed job results."""

import argparse
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "EXP01_independent_seeds"))
from experiment_common import PACKAGE, load_plan, load_samples, read_json, sha256, verify_models, write_json
from validate_jobs import validate_jobs

sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.sampling.gateway_projection import project_without_gateway


def validate_pairs(jobs_root, results_root, complete=False):
    jobs_root, results_root = Path(jobs_root).resolve(), Path(results_root).resolve()
    paired = read_json(jobs_root / "paired_jobs.json")
    manifests = {}
    for variant, entry in paired["variants"].items():
        path = (jobs_root / entry["path"]).resolve()
        if not path.is_relative_to(jobs_root) or sha256(path) != entry["sha256"]:
            raise ValueError(f"Variant manifest changed: {variant}")
        manifests[variant] = path
    if set(manifests) != {"with_gateway", "without_gateway"}:
        raise ValueError("Both gateway variants are required.")
    jobs = {variant: read_json(path)["jobs"] for variant, path in manifests.items()}
    left = {job["id"]: job for job in jobs["with_gateway"]}
    right = {job["id"]: job for job in jobs["without_gateway"]}
    if (len(left) != len(jobs["with_gateway"]) or len(right) != len(jobs["without_gateway"])
            or set(left) != set(right) or len(left) != paired["paired_job_count"]):
        raise ValueError("Missing or duplicate paired jobs.")
    summaries = []
    for job_id in sorted(left):
        states = {}
        designs = {}
        configs = {}
        for variant, entries in (("with_gateway", left), ("without_gateway", right)):
            job = entries[job_id]
            plan_path = manifests[variant].parent / job["plan"]
            if sha256(plan_path) != job["plan_sha256"]:
                raise ValueError(f"Changed job plan: {variant}/{job_id}")
            state = read_json(results_root / variant / job_id / "preflight.json")
            if state.get("status") != "preflight_passed" or len(state["runs"]) != 1:
                raise ValueError(f"Invalid preflight: {variant}/{job_id}")
            if state["plan"] != load_plan(plan_path):
                raise ValueError(f"Preflight settings differ from job plan: {variant}/{job_id}")
            verify_models(state["models"])
            item = state["runs"][0]
            if (item["dataset"], item["morris_seed"], item["calendar_seed"]) != (
                job["dataset"], job["morris_seed"], job["calendar_seed"]
            ):
                raise ValueError(f"Job identity mismatch: {variant}/{job_id}")
            allocation = Path(item["preflight"]) / f"allocation_seed_{state['plan']['resource_allocation_seed']}"
            expected_samples = {name for name in item["preflight_sha256"] if name.startswith("samples/")}
            actual_samples = {path.relative_to(allocation).as_posix() for path in (allocation / "samples").glob("*.json")}
            if expected_samples != actual_samples:
                raise ValueError(f"Changed preflight sample inventory: {variant}/{job_id}")
            for name, fingerprint in item["preflight_sha256"].items():
                if sha256(allocation / name) != fingerprint:
                    raise ValueError(f"Changed preflight artifact: {variant}/{job_id}/{name}")
            states[variant] = state
            designs[variant] = read_json(allocation / "sensitivity_analysis_inputs" / "sa_config.json")
            configs[variant] = load_samples(allocation)
        a, b = states["with_gateway"], states["without_gateway"]
        if (a["models"] != b["models"] or a["provenance"] != b["provenance"]
                or a["environment"] != b["environment"]):
            raise ValueError(f"Incompatible paired provenance: {job_id}")
        shared_a = {k: v for k, v in a["plan"].items() if k != "parameter_groups"}
        shared_b = {k: v for k, v in b["plan"].items() if k != "parameter_groups"}
        if shared_a != shared_b or "GW" not in a["plan"]["parameter_groups"] or "GW" in b["plan"]["parameter_groups"]:
            raise ValueError(f"Incompatible paired settings: {job_id}")
        source, target = designs["with_gateway"], designs["without_gateway"]
        problem, matrix, retained = project_without_gateway(
            source["problem"], np.asarray(source["samples"]), a["plan"]["levels"]
        )
        if problem != target["problem"] or not np.array_equal(matrix, np.asarray(target["samples"])):
            raise ValueError(f"Five-group design is not the prescribed projection: {job_id}")
        model = read_json(a["models"][a["runs"][0]["dataset"]]["json"])
        baseline = model["gateway_branching_probabilities"]
        for target_id, source_id in enumerate(retained):
            source_config = configs["with_gateway"][str(source_id)]
            target_config = configs["without_gateway"][str(target_id)]
            if target_config["gateway_branching_probabilities"] != baseline:
                raise ValueError(f"Gateway baseline changed: {job_id}/{target_id}")
            if ({k: v for k, v in source_config.items() if k != "gateway_branching_probabilities"} !=
                    {k: v for k, v in target_config.items() if k != "gateway_branching_probabilities"}):
                raise ValueError(f"Shared configuration differs: {job_id}/{target_id}")
        summaries.append({"id": job_id, "matched_samples": len(retained), "source_sample_ids": retained})
    report = {"schema_version": 1, "valid": True, "paired_jobs": summaries}
    if complete:
        report["variants"] = {
            variant: validate_jobs(manifest, results_root / variant)
            for variant, manifest in manifests.items()
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    report = validate_pairs(args.jobs, args.results, args.complete)
    write_json(args.output, report)
    print(f"Validated {len(report['paired_jobs'])} matched job pairs.")


if __name__ == "__main__":
    main()
