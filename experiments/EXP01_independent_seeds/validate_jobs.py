"""Validate a completed collection of independent EXP01 jobs."""

import argparse
from pathlib import Path

from experiment_common import (
    PACKAGE, check_dependencies, check_package_and_baseline, compare_preflight, level_mappings,
    load_plan, load_samples, plan_groups, read_json, sha256, validate_design, verify_models, write_json,
)
import sys
sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.extract_parameters.build_base_calendar import (
    build_calendar_with_neighbors, infer_calendar_resolution_minutes,
)
from validate_results import validate_recovery, validate_run


def validate_jobs(manifest_path, results_root):
    manifest_path = Path(manifest_path).resolve()
    results_root = Path(results_root).resolve()
    manifest = read_json(manifest_path)
    jobs = manifest["jobs"]
    keys = [(j["dataset"], j["morris_seed"], j["calendar_seed"]) for j in jobs]
    ids = [j["id"] for j in jobs]
    if len(jobs) != manifest["job_count"] or len(set(keys)) != len(keys) or len(set(ids)) != len(ids):
        raise ValueError("Duplicate or inconsistent jobs in manifest")
    actual = {p.name for p in results_root.iterdir() if p.is_dir() and (p / "preflight.json").exists()}
    if actual != set(ids):
        raise ValueError(f"Missing or unexpected job outputs: expected={set(ids)}, actual={actual}")
    fingerprints = None
    expected_models = read_json(Path(__file__).parent / "model_fingerprints.json")
    current_source = check_package_and_baseline()["package_manifest_sha256"]
    current_dependencies = check_dependencies()
    by_dataset = {}
    summaries = []
    replication_count = None
    for job in jobs:
        plan_file = manifest_path.parent / job["plan"]
        if sha256(plan_file) != job["plan_sha256"]:
            raise ValueError(f"Job plan changed: {job['id']}")
        state = read_json(results_root / job["id"] / "preflight.json")
        execution_path = results_root / job["id"] / "execution.json"
        execution = read_json(execution_path) if execution_path.exists() else {}
        consolidated_path = (f"consolidated_results_{execution['attempt']}.json"
                             if execution.get("individual_recovery") else "consolidated_results.json")
        consolidated = read_json(results_root / job["id"] / consolidated_path)
        if not consolidated["valid"] or len(state["runs"]) != 1:
            raise ValueError(f"Job is incomplete or invalid: {job['id']}")
        if consolidated.get("preflight") != state:
            raise ValueError(f"Consolidated preflight differs: {job['id']}")
        expected_plan = load_plan(plan_file)
        if state["plan"] != expected_plan:
            raise ValueError(f"Job settings differ from manifest plan: {job['id']}")
        item = state["runs"][0]
        if (item["dataset"], item["morris_seed"], item["calendar_seed"]) != (
            job["dataset"], job["morris_seed"], job["calendar_seed"]
        ):
            raise ValueError(f"Job identity mismatch: {job['id']}")
        fingerprint = (state["provenance"]["package_manifest_sha256"],
                       state["environment"]["python"], state["environment"]["installed"],
                       state["environment"].get("platform"))
        if fingerprint[0] != current_source:
            raise ValueError(f"Current package differs from job package: {job['id']}")
        if (fingerprint[1] != current_dependencies["python"] or
                fingerprint[2] != current_dependencies["installed"] or
                (fingerprint[3] is not None and fingerprint[3] != current_dependencies.get("platform"))):
            raise ValueError(f"Current Python, platform or dependencies differ from job: {job['id']}")
        if fingerprints is None:
            fingerprints = fingerprint
        elif fingerprint != fingerprints:
            raise ValueError("Jobs use incompatible source or dependency versions")
        verify_models(state["models"])
        model = state["models"][job["dataset"]]
        for kind in ("bpmn", "json"):
            if model[f"{kind}_sha256"] != expected_models[job["dataset"]][f"{kind}_sha256"]:
                raise ValueError(f"Unexpected model fingerprint: {job['id']}")
        if execution["status"] != "finished" or len(execution["runs"]) != 1:
            raise ValueError(f"Missing completed execution: {job['id']}")
        if (execution["runs"][0]["dataset"] != job["dataset"] or
            execution["runs"][0]["id"] != item["id"]):
            raise ValueError(f"Execution identity mismatch: {job['id']}")
        effective_plan = dict(state["plan"])
        if execution.get("individual_recovery"):
            effective_plan["replications"] = execution["replications"]
            validate_recovery(state, item, execution["runs"][0], results_root / job["id"],
                              effective_plan["replications"])
        if replication_count is None:
            replication_count = effective_plan["replications"]
        elif replication_count != effective_plan["replications"]:
            raise ValueError("Jobs have incompatible replication counts")
        checked = validate_run(item, effective_plan, execution["runs"][0])
        if not checked["valid"]:
            raise ValueError(f"Job failed result revalidation: {job['id']}: {checked['errors']}")
        allocation = Path(item["preflight"]) / f"allocation_seed_{state['plan']['resource_allocation_seed']}"
        design = read_json(allocation / "sensitivity_analysis_inputs" / "sa_config.json")
        validate_design(design, state["plan"]["trajectories"], state["plan"]["levels"], plan_groups(state["plan"]))
        base = build_calendar_with_neighbors(infer_calendar_resolution_minutes(read_json(model["json"])))
        mapping = level_mappings(design, load_samples(allocation), base)
        by_dataset.setdefault(job["dataset"], {})[job["id"]] = {
            "dataset": job["dataset"], "morris_seed": job["morris_seed"],
            "calendar_seed": job["calendar_seed"], "design": design, "mappings": mapping,
        }
        job_summary = {"id": job["id"], "scheduled": checked["scheduled"],
                       "successful": checked["successful"], "valid": True}
        if execution.get("individual_recovery"):
            job_summary["execution_counts"] = {
                key: execution[key] for key in
                ("scheduled", "reused", "newly_executed", "failed", "pending", "invalidated")
            }
        summaries.append(job_summary)
    comparisons = {dataset: compare_preflight(runs) for dataset, runs in by_dataset.items()}
    return {"schema_version": 1, "valid": True, "jobs": summaries, "comparisons": comparisons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite {args.output}")
    report = validate_jobs(args.jobs, args.results)
    write_json(args.output, report)
    print(f"Validated {len(report['jobs'])} independent jobs.")


if __name__ == "__main__":
    main()
