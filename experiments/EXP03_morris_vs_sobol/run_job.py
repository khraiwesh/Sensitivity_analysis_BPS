"""Preflight or execute one independently identified EXP03 job."""

import argparse
import inspect
import json
import sys
import uuid
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "EXP01_independent_seeds"))
from experiment_common import (
    PACKAGE, check_dependencies, check_package_and_baseline, load_samples,
    read_json, sha256, validate_design, verify_models,
)
from run_experiment import run_command

sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.simulation.recovery_records import (
    atomic_json, digest, exclusive_lock, read_record, sample_identity,
)
from src.simulation_pipeline.simulation.simulate_samples import simulate_samples as backend_simulate_samples
from prepare_jobs import require_local

GROUP_NAMES = {
    "TRD": "Tasks and Resources Distributions", "AD": "Arrival Distribution",
    "RC": "Resource Calendars", "AC": "Arrival Calendar",
    "RN": "Resource Numbers", "GW": "Gateways",
}


def _write_new(path, data):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def load_job(manifest_path, job_id):
    manifest_path = Path(manifest_path).resolve()
    manifest = read_json(manifest_path)
    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("jobs"), list):
        raise ValueError("Invalid job manifest.")
    entries = [entry for entry in manifest["jobs"] if entry["id"] == job_id]
    if len(entries) != 1:
        raise ValueError("Job ID is missing or duplicated.")
    path = (manifest_path.parent / entries[0]["path"]).resolve()
    if not path.is_relative_to(manifest_path.parent) or sha256(path) != entries[0]["sha256"]:
        raise ValueError("Job manifest fingerprint differs.")
    job = read_json(path)
    if job.get("schema_version") != 1 or job.get("id") != job_id:
        raise ValueError("Job identity differs from manifest.")
    output = Path(job["output_dir"]).resolve()
    if output.is_relative_to(PACKAGE) or manifest_path.is_relative_to(output):
        raise ValueError("Job output must be isolated from the package and manifest.")
    return job, sha256(path), sha256(manifest_path)


def _verify_model(job):
    model = job["model"]
    for kind in ("bpmn", "json"):
        require_local(model[kind])
    verify_models({job["dataset"]: model})


def _validate_sobol(problem, matrix, count, groups):
    names = problem["names"]
    labels = problem["groups"]
    if (problem["num_vars"] != len(names) or len(set(names)) != len(names) or len(labels) != len(names)
            or len(problem["bounds"]) != len(names)
            or any(bound != [0.05, 0.95] for bound in problem["bounds"])
            or set(labels) != groups):
        raise ValueError("Invalid Sobol problem definition.")
    x = np.asarray(matrix, dtype=float)
    order = list(dict.fromkeys(labels))
    if x.shape != (count, len(names)) or not np.isfinite(x).all():
        raise ValueError("Invalid Sobol sample matrix.")
    if np.any(x < 0.05 - 1e-12) or np.any(x > 0.95 + 1e-12):
        raise ValueError("Sobol coordinates outside bounds.")
    labels = np.asarray(labels, dtype=object)
    block = len(order) + 2
    for start in range(0, count, block):
        a, b = x[start], x[start + block - 1]
        for index, group in enumerate(order, 1):
            if not np.array_equal(x[start + index], np.where(labels == group, b, a)):
                raise ValueError(f"Invalid Sobol hybrid for {group}.")


def validate_preflight(job, allocation, workers):
    allocation = Path(allocation)
    inputs = allocation / "sensitivity_analysis_inputs"
    sa = read_json(inputs / "sa_config.json")
    if job["method"] == "sobol":
        design = read_json(inputs / "sampling_design.json")
        _validate_sobol(design["problem"], design["samples"], job["expected_configurations"],
                        {GROUP_NAMES[g] for g in job["parameter_groups"]})
        if sa["problem"] != design["problem"] or sa["calc_second_order"] is not False:
            raise ValueError("Sobol analysis settings do not match the design.")
    else:
        design = {"problem": sa["problem"], "samples": sa["samples"]}
        validate_design(design, job["sample_size"], job["morris_levels"],
                        {GROUP_NAMES[g] for g in job["parameter_groups"]})
    if (sa["expected_total_samples"] != job["expected_configurations"]
            or sa["is_sobol"] != (job["method"] == "sobol")
            or sa["simulation_seed"] != job["simulation_seed"]):
        raise ValueError("Unexpected sample count.")
    samples = load_samples(allocation)
    if set(samples) != {str(index) for index in range(job["expected_configurations"])}:
        raise ValueError("Incomplete or unexpected generated sample IDs.")
    user = read_json(allocation / "user_config.json")
    expected = {
        "is_sobol": job["method"] == "sobol", "is_groups": True,
        "is_gateway": "GW" in job["parameter_groups"],
        "seed": job["sampling_seed"], "calendar_seed": job["calendar_seed"],
        "effective_calendar_seed": job["calendar_seed"],
        "simulation_seed": job["simulation_seed"], "cases_list": [job["cases"]],
        "replication_runs": job["replications"], "completion_diagnostics": True,
        "configuration_mode": "G",
        "is_arrival_distribution": True, "is_arrival_calendar": True,
        "is_tasks_resources": True, "is_resource_calendars": True,
        "is_resource_numbers": True, "num_levels": 4, "generate_only": True,
        "n_jobs": workers,
        "n_samples": job["sample_size"] if job["method"] == "sobol" else None,
        "n_trajectories": job["sample_size"] if job["method"] == "morris" else None,
    }
    if any(user.get(key) != value for key, value in expected.items()):
        raise ValueError("Preflight settings differ from job identity.")
    magnitudes = {**job["configuration_g"], "resource_allocation_seed": job["resource_allocation_seed"]}
    if user.get("configuration_g") != magnitudes:
        raise ValueError("Preflight perturbation settings differ.")
    if job["method"] == "sobol" and user.get("gateway_reference_morris_delta") != 0.6:
        raise ValueError("Sobol gateway reference step differs.")
    if "GW" not in job["parameter_groups"]:
        baseline = read_json(job["model"]["json"])["gateway_branching_probabilities"]
        if any(config.get("gateway_branching_probabilities") != baseline for config in samples.values()):
            raise ValueError("Five-group preflight changed baseline gateways.")
    return design, samples


def _config(job):
    return {
        "dataset": job["dataset"], "bpmn_path": job["model"]["bpmn"],
        "json_path": job["model"]["json"], "output_dir": str(Path(job["output_dir"]) / "simulation"),
        "method": job["method"], "parameter_groups": job["parameter_groups"],
        "n_trajectories": job["sample_size"] if job["method"] == "morris" else None,
        "num_levels": 4, "n_samples": job["sample_size"] if job["method"] == "sobol" else None,
        "calc_second_order": False, "gateway_reference_morris_delta": job["gateway_reference_morris_delta"],
        "seed": job["sampling_seed"], "calendar_seed": job["calendar_seed"],
        "resource_allocation_seeds": [job["resource_allocation_seed"]],
        "simulation_seed": job["simulation_seed"], "replication_runs": job["replications"],
        "cases_list": [job["cases"]], "completion_diagnostics": True,
        "resume_completed_chunks": False, "kpis": job["kpis"],
        "configuration_g": job["configuration_g"],
    }


def _artifacts(allocation):
    files = sorted((allocation / "samples").glob("*.json"))
    files += [allocation / "sensitivity_analysis_inputs" / "sa_config.json",
              allocation / "configuration_g_diagnostics.json", allocation / "user_config.json"]
    design = allocation / "sensitivity_analysis_inputs" / "sampling_design.json"
    if design.exists():
        files.append(design)
    return {path.relative_to(allocation).as_posix(): sha256(path) for path in files}


def preflight(job, job_hash, manifest_hash, workers):
    if workers < 1 or workers > job["max_workers"]:
        raise ValueError("Workers exceed the job limit.")
    root = Path(job["output_dir"]).resolve()
    if root.is_relative_to(PACKAGE) or root.exists():
        raise ValueError("Choose a fresh output directory outside the package.")
    provenance = check_package_and_baseline()
    environment = check_dependencies()
    _verify_model(job)
    root.mkdir(parents=True)
    config = _config(job)
    pre_config = root / "preflight_config.json"
    _write_new(pre_config, config)
    result = run_command(pre_config, root / "preflight", workers, root / "preflight.log", True)
    if result["returncode"] != 0:
        raise RuntimeError(f"Preflight failed; inspect {root / 'preflight.log'}.")
    allocation = root / "preflight" / f"allocation_seed_{job['resource_allocation_seed']}"
    design, samples = validate_preflight(job, allocation, workers)
    expected_path = root / "expected_design.json"
    _write_new(expected_path, design)
    config["expected_sampling_design_path"] = str(expected_path)
    simulation_config = root / "simulation_config.json"
    _write_new(simulation_config, config)
    state = {
        "schema_version": 1, "status": "preflight_passed", "job": job,
        "job_sha256": job_hash, "manifest_sha256": manifest_hash,
        "provenance": provenance, "environment": environment, "workers": workers,
        "artifacts": _artifacts(allocation), "simulation_config_sha256": sha256(simulation_config),
        "expected_design_sha256": sha256(expected_path),
        "configuration_hashes": {key: digest(value) for key, value in samples.items()},
        "preflight_wall_seconds": result["wall_seconds"],
    }
    _write_new(root / "preflight.json", state)
    return state


def verify_preflight(job, job_hash, manifest_hash):
    root = Path(job["output_dir"]).resolve()
    state = read_json(root / "preflight.json")
    if (state["status"] != "preflight_passed" or state["job"] != job
            or state["job_sha256"] != job_hash or state["manifest_sha256"] != manifest_hash):
        raise ValueError("Preflight job or manifest identity differs.")
    if check_package_and_baseline() != state["provenance"] or check_dependencies() != state["environment"]:
        raise ValueError("Package or environment changed since preflight.")
    _verify_model(job)
    allocation = root / "preflight" / f"allocation_seed_{job['resource_allocation_seed']}"
    if (_artifacts(allocation) != state["artifacts"]
            or sha256(root / "simulation_config.json") != state["simulation_config_sha256"]
            or sha256(root / "expected_design.json") != state["expected_design_sha256"]):
        raise ValueError("Preflight artifacts changed.")
    design, samples = validate_preflight(job, allocation, state["workers"])
    if design != read_json(root / "expected_design.json") or {
        key: digest(value) for key, value in samples.items()
    } != state["configuration_hashes"]:
        raise ValueError("Preflight design or configurations changed.")
    return state


def validate_completion(job, allocation):
    results = Path(allocation) / "simulation_results" / f"sim_results_{job['cases']}_cases"
    expected_ids = set(range(job["expected_configurations"]))
    for replication in range(1, job["replications"] + 1):
        run = results / f"run_{replication}"
        failures = run / "simulation_failures.jsonl"
        if failures.exists() and failures.stat().st_size:
            raise RuntimeError(f"Simulation failures recorded in {failures}.")
        observed = set()
        for path in sorted(run.glob("completion_chunk_*.json")):
            for record in read_json(path):
                sample = record["sample_id"]
                if (sample in observed or sample not in expected_ids
                        or record["replication"] != replication
                        or record["simulation_seed"] != job["simulation_seed"] + replication - 1
                        or record["requested_cases"] != job["cases"]):
                    raise RuntimeError("Completion diagnostic identity differs.")
                observed.add(sample)
        if observed != expected_ids:
            raise RuntimeError(f"Missing completion diagnostics for replication {replication}.")


def _assert_real_simulator():
    import prosimos.simulation_engine
    if prosimos.simulation_engine.run_simulation.__module__ != "prosimos.simulation_engine":
        raise RuntimeError("The simulation guard is active.")


def simulate(job, job_hash, manifest_hash, workers):
    root = Path(job["output_dir"]).resolve()
    if not root.is_dir():
        raise ValueError("Simulation requires a successful preflight.")
    with exclusive_lock(root / ".recovery-job.lock"):
        return _simulate_without_recovery(job, job_hash, manifest_hash, workers)


def _simulate_without_recovery(job, job_hash, manifest_hash, workers):
    state = verify_preflight(job, job_hash, manifest_hash)
    if workers != state["workers"]:
        raise ValueError("Workers must match the preflight.")
    _assert_real_simulator()
    root = Path(job["output_dir"]).resolve()
    if any((root / name).exists() for name in ("simulation", "simulation.log", "execution.json")):
        raise FileExistsError("Simulation output already exists.")
    result = run_command(root / "simulation_config.json", root / "simulation",
                         workers, root / "simulation.log", False)
    if result["returncode"] != 0:
        raise RuntimeError(f"Simulation failed; inspect {root / 'simulation.log'}.")
    allocation = root / "simulation" / f"allocation_seed_{job['resource_allocation_seed']}"
    actual = load_samples(allocation)
    if {key: digest(value) for key, value in actual.items()} != state["configuration_hashes"]:
        raise RuntimeError("Simulation configurations differ from preflight.")
    validate_completion(job, allocation)
    _verify_model(job)
    _write_new(root / "execution.json", {"status": "finished", **result})
    return result


def recovery_context(job, state, job_hash, manifest_hash, events):
    root = Path(job["output_dir"]).resolve()
    return {
        "directory": str(root / "recovery_records"),
        "events_directory": str(events),
        "samples": state["configuration_hashes"],
        "identity": {
            "schema": "exp03-recovery-v1",
            "dataset": job["dataset"],
            "method": job["method"],
            "parameter_groups": job["parameter_groups"],
            "sample_size": job["sample_size"],
            "sampling_seed": job["sampling_seed"],
            "calendar_seed": job["calendar_seed"],
            "resource_allocation_seed": job["resource_allocation_seed"],
            "simulation_base_seed": job["simulation_seed"],
            "models": job["model"],
            "configuration_g": job["configuration_g"],
            "gateway_reference_morris_delta": job["gateway_reference_morris_delta"],
            "morris_levels": job["morris_levels"],
            "design_sha256": state["expected_design_sha256"],
            "preflight_sha256": state["artifacts"],
            "job_sha256": job_hash,
            "manifest_sha256": manifest_hash,
            "provenance": state["provenance"],
            "environment": state["environment"],
        },
    }


def validate_recovery_records(job, context, replications, allocation):
    start = inspect.signature(backend_simulate_samples).parameters["start_iso"].default
    results = Path(allocation) / "simulation_results" / f"sim_results_{job['cases']}_cases"
    for replication in range(1, replications + 1):
        run = results / f"run_{replication}"
        diagnostics = {}
        for path in run.glob("completion_chunk_*.json"):
            for record in read_json(path):
                diagnostics[record["sample_id"]] = {
                    key: value for key, value in record.items()
                    if key not in ("sample_id", "replication", "simulation_seed")
                }
        for sample in range(job["expected_configurations"]):
            identity = sample_identity(
                context, sample, context["samples"][str(sample)], replication,
                job["simulation_seed"] + replication - 1, job["cases"], start, True,
            )
            path = Path(context["directory"]) / f"replication_{replication}" / f"sample_{sample}.json"
            payload = read_record(path, identity)
            if diagnostics.get(sample) != payload["result"]["completion_summary"]:
                raise ValueError(f"Completion diagnostics differ from recovery record: {path}")


def simulate_recoverable(job, job_hash, manifest_hash, workers, replications=None):
    root = Path(job["output_dir"]).resolve()
    if not (root / "preflight.json").is_file():
        raise ValueError("Recovery requires a successful preflight.")
    with exclusive_lock(root / ".recovery-job.lock"):
        state = verify_preflight(job, job_hash, manifest_hash)
        if workers != state["workers"]:
            raise ValueError("Workers must match the preflight.")
        _assert_real_simulator()
        if replications is None:
            replications = job["replications"]
        if (isinstance(replications, bool) or not isinstance(replications, int)
                or replications < job["replications"]
                or job["simulation_seed"] + replications - 1 > 2**32 - 1):
            raise ValueError("Invalid replication count for this job and seed schedule.")
        execution_path = root / "execution.json"
        previous = read_json(execution_path) if execution_path.exists() else None
        if previous is not None and not previous.get("individual_recovery"):
            raise ValueError("Existing non-recoverable execution cannot be adopted.")
        if previous is not None and previous.get("status") == "extension_preparing":
            raise ValueError("Extension preparation is incomplete; resume it before execution.")
        if previous is not None and replications < previous["replications"]:
            raise ValueError("Cannot reduce the requested replication count.")
        if previous is None and any((root / name).exists() for name in
                                    ("simulation", "simulation.log", "recovery_records")):
            raise ValueError("Existing execution or records cannot be adopted.")
        ledger_sha = previous.get("extension_ledger_sha256") if previous else None
        if ledger_sha is not None:
            ledger_path = root / "extension_ledger.json"
            require_local(ledger_path)
            if sha256(ledger_path) != ledger_sha:
                raise ValueError("Extension ledger changed.")
            ledger = read_json(ledger_path)
            start = inspect.signature(backend_simulate_samples).parameters["start_iso"].default
            checked_context = recovery_context(job, state, job_hash, manifest_hash, None)
            for replication in range(1, min(replications, ledger["source_replications"]) + 1):
                for sample in range(ledger["source_samples"]):
                    identity = sample_identity(
                        checked_context, sample, checked_context["samples"][str(sample)], replication,
                        job["simulation_seed"] + replication - 1, job["cases"], start, True,
                    )
                    path = root / "recovery_records" / f"replication_{replication}" / f"sample_{sample}.json"
                    require_local(path)
                    read_record(path, identity)
        attempt = uuid.uuid4().hex
        attempt_dir = root / "recovery_attempts" / attempt
        attempt_dir.mkdir(parents=True)
        context = recovery_context(job, state, job_hash, manifest_hash, attempt_dir / "events")
        config = read_json(root / "simulation_config.json")
        config["replication_runs"] = replications
        config["recovery_context"] = context
        config_path = attempt_dir / "config.json"
        _write_new(config_path, config)
        expected = job["expected_configurations"] * replications
        execution = {"individual_recovery": True, "replications": replications,
                     "attempt": attempt, "status": "in_progress", "scheduled": expected,
                     "reused": 0, "newly_executed": 0, "failed": 0,
                     "invalidated": 0, "pending": expected}
        if ledger_sha is not None:
            execution["extension_ledger_sha256"] = ledger_sha

        def persist():
            atomic_json(attempt_dir / "execution.json", execution)
            atomic_json(execution_path, execution)

        persist()
        output = attempt_dir / "output"
        log = attempt_dir / "simulation.log"
        outcome = run_command(config_path, output, workers, log, False)
        execution["status"] = "failed"
        execution["outcome"] = outcome
        execution["output"] = str(output)
        execution["log"] = str(log)
        persist()
        events_path = Path(context["events_directory"])
        events = [read_json(path) for path in sorted(events_path.glob("*.json"))] if events_path.exists() else []
        expected_ids = {(r, s) for r in range(1, replications + 1)
                        for s in range(job["expected_configurations"])}
        seen = set()
        for event in events:
            identity = (event.get("replication"), event.get("sample_id"))
            if identity not in expected_ids or identity in seen or event.get("status") not in ("executed", "reused", "failed"):
                raise ValueError("Invalid or duplicate recovery event.")
            seen.add(identity)
        execution.update({
            "reused": sum(event["status"] == "reused" for event in events),
            "newly_executed": sum(event["status"] == "executed" for event in events),
            "failed": sum(event["status"] == "failed" for event in events),
            "invalidated": sum(event.get("invalidated") is not None for event in events),
            "invalidation_reasons": [event for event in events if event.get("invalidated") is not None],
            "pending": expected - len(seen), "outcome": outcome,
            "output": str(output), "log": str(log),
        })
        persist()
        if outcome["returncode"] != 0 or execution["failed"] or execution["pending"]:
            raise RuntimeError(f"Recoverable execution incomplete; inspect {log}.")
        allocation = output / f"allocation_seed_{job['resource_allocation_seed']}"
        if {key: digest(value) for key, value in load_samples(allocation).items()} != state["configuration_hashes"]:
            raise RuntimeError("Simulation configurations differ from preflight.")
        validate_completion({**job, "replications": replications}, allocation)
        validate_recovery_records(job, context, replications, allocation)
        verify_preflight(job, job_hash, manifest_hash)
        execution["status"] = "finished"
        persist()
        return execution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--phase", choices=("preflight", "simulate"), required=True)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--recovery", action="store_true")
    parser.add_argument("--replications", type=int)
    args = parser.parse_args()
    if args.phase == "preflight" and (args.recovery or args.replications is not None):
        parser.error("Recovery options apply only to simulation.")
    if args.replications is not None and (not args.recovery or args.replications < 1):
        parser.error("--replications requires --recovery and a positive value.")
    job, job_hash, manifest_hash = load_job(args.manifest, args.job_id)
    if args.phase == "simulate":
        from validate_preflight_pairs import validate_pair

        prefix = job["id"].removesuffix("_" + job["variant"])
        validate_pair(args.manifest, prefix + "_with_gateway", prefix + "_without_gateway")
    if args.phase == "preflight":
        preflight(job, job_hash, manifest_hash, args.workers)
    elif args.recovery:
        simulate_recoverable(job, job_hash, manifest_hash, args.workers, args.replications)
    else:
        simulate(job, job_hash, manifest_hash, args.workers)
    print(json.dumps({"phase": args.phase, "job": job["id"], "status": "passed"}, indent=2))


if __name__ == "__main__":
    main()
