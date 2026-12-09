"""Prepare or execute an EXP01 campaign in a fresh external output directory."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from experiment_common import (
    PACKAGE, check_dependencies, check_package_and_baseline, compare_preflight,
    level_mappings, load_models, load_plan, load_samples, read_json, sha256,
    plan_groups, points_per_trajectory, recovery_context, validate_design, verify_models, write_json,
)

sys.path.insert(0, str(PACKAGE / "backend"))
from src.simulation_pipeline.extract_parameters.build_base_calendar import (
    build_calendar_with_neighbors, infer_calendar_resolution_minutes,
)
from src.simulation_pipeline.simulation.recovery_records import atomic_json, exclusive_lock


def command_environment():
    env = os.environ.copy()
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    return env


def run_command(config, output, jobs, log, generate_only):
    command = [sys.executable, str(PACKAGE / "backend" / "run_configuration_g.py"),
               "--config", str(config), "--output-dir", str(output), "--jobs", str(jobs)]
    if generate_only:
        command.append("--generate-only")
    started = time.perf_counter()
    with log.open("w", encoding="utf-8") as stream:
        result = subprocess.run(command, cwd=PACKAGE, env=command_environment(),
                                stdout=stream, stderr=subprocess.STDOUT)
    return {"returncode": result.returncode, "wall_seconds": time.perf_counter() - started}


def prepare(args):
    plan = load_plan(args.plan)
    if args.jobs < 1 or args.jobs > plan["max_workers"]:
        raise ValueError(f"--jobs must be between 1 and {plan['max_workers']}")
    output = args.output.resolve()
    if output.is_relative_to(PACKAGE):
        raise ValueError("Choose an output directory outside the standalone package")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    provenance = check_package_and_baseline(args.baseline_dir)
    environment = check_dependencies()
    models = load_models(args.models, plan["datasets"])
    output.mkdir(parents=True)
    state = {"plan": plan, "models": models, "provenance": provenance,
             "environment": environment, "jobs": args.jobs, "runs": []}
    checks_by_dataset = {}
    for dataset in plan["datasets"]:
        data = read_json(models[dataset]["json"])
        base = build_calendar_with_neighbors(infer_calendar_resolution_minutes(data))
        checks_by_dataset[dataset] = {}
        for pair in plan["combinations"]:
            suffix = (Path(dataset) / f"morris_{pair['morris_seed']}" /
                      f"calendar_{pair['calendar_seed']}" /
                      f"cases_{plan['cases']}_replications_{plan['replications']}")
            pre = output / "preflight" / suffix
            result = output / "runs" / suffix
            config_dir = output / "configs" / suffix
            config_dir.mkdir(parents=True)
            config = {
                "dataset": dataset, "bpmn_path": models[dataset]["bpmn"],
                "json_path": models[dataset]["json"], "output_dir": str(result),
                "method": "morris", "n_trajectories": plan["trajectories"],
                "num_levels": plan["levels"], "n_samples": None,
                "calc_second_order": False, "seed": pair["morris_seed"],
                "calendar_seed": pair["calendar_seed"],
                "simulation_seed": plan["simulation_seed"],
                "replication_runs": plan["replications"], "cases_list": [plan["cases"]],
                "resource_allocation_seeds": [plan["resource_allocation_seed"]],
                "generate_only": False, "resume_completed_chunks": False,
                "completion_diagnostics": plan.get("completion_diagnostics", False),
                "kpis": plan["kpis"], "configuration_g": plan["configuration_g"],
            }
            if "parameter_groups" in plan:
                config["parameter_groups"] = plan["parameter_groups"]
            pre_config = config_dir / "preflight.json"
            write_json(pre_config, config)
            print(f"Preflight {dataset} {pair['id']} (M={pair['morris_seed']}, C={pair['calendar_seed']})", flush=True)
            execution = run_command(pre_config, pre, args.jobs, config_dir / "preflight.log", True)
            if execution["returncode"] != 0:
                raise RuntimeError(f"Preflight failed; inspect {config_dir / 'preflight.log'}")
            allocation = pre / f"allocation_seed_{plan['resource_allocation_seed']}"
            design = read_json(allocation / "sensitivity_analysis_inputs" / "sa_config.json")
            design_info = validate_design(design, plan["trajectories"], plan["levels"], plan_groups(plan))
            samples = load_samples(allocation)
            if set(samples) != {str(index) for index in range(plan["trajectories"] * points_per_trajectory(plan))}:
                raise ValueError("Preflight generated an incomplete sample set")
            mappings = level_mappings(design, samples, base)
            label = f"{dataset}:{pair['id']}"
            checks_by_dataset[dataset][label] = {
                "dataset": dataset, **pair, "design": design, "mappings": mappings,
            }
            persisted_design = config_dir / "expected_design.json"
            write_json(persisted_design, {"problem": design["problem"], "samples": design["samples"]})
            config["expected_sampling_design_path"] = str(persisted_design)
            sim_config = config_dir / "simulation.json"
            write_json(sim_config, config)
            state["runs"].append({
                "dataset": dataset, **pair, "preflight": str(pre), "output": str(result),
                "config": str(sim_config), "config_sha256": sha256(sim_config),
                "expected_design_sha256": sha256(persisted_design),
                "preflight_sha256": {
                    path.relative_to(allocation).as_posix(): sha256(path)
                    for path in [
                        *(allocation / "samples").glob("*.json"),
                        allocation / "sensitivity_analysis_inputs" / "sa_config.json",
                        allocation / "configuration_g_diagnostics.json",
                    ]
                },
                "preflight_wall_seconds": execution["wall_seconds"], "design": design_info,
            })
    comparisons = {}
    for dataset, runs in checks_by_dataset.items():
        comparisons[dataset] = compare_preflight(runs)
    state["preflight_comparisons"] = comparisons
    state["expected_simulations"] = len(state["runs"]) * plan["trajectories"] * points_per_trajectory(plan) * plan["replications"]
    state["status"] = "preflight_passed"
    write_json(output / "preflight.json", state)
    print(f"Preflight passed; planned simulations: {state['expected_simulations']}", flush=True)


def simulate(args):
    output = args.output.resolve()
    state = read_json(output / "preflight.json")
    if state["status"] != "preflight_passed":
        raise ValueError("No successful preflight found")
    if args.jobs != state["jobs"]:
        raise ValueError("Worker count must match the preflight")
    current = check_package_and_baseline(args.baseline_dir)
    if current["package_manifest_sha256"] != state["provenance"]["package_manifest_sha256"] or current["source_sha256"] != state["provenance"]["source_sha256"]:
        raise ValueError("Package changed since preflight")
    if check_dependencies()["installed"] != state["environment"]["installed"]:
        raise ValueError("Installed dependencies changed since preflight")
    verify_models(state["models"])
    import prosimos.simulation_engine
    if prosimos.simulation_engine.run_simulation.__module__ != "prosimos.simulation_engine":
        raise RuntimeError("Prosimos simulation is replaced or guarded; disable the offline guard")
    if (output / "execution.json").exists() or any(Path(run["output"]).exists() for run in state["runs"]):
        raise FileExistsError("Simulation output already exists; choose a fresh preflight directory")
    executions = []
    for item in state["runs"]:
        allocation = Path(item["preflight"]) / f"allocation_seed_{state['plan']['resource_allocation_seed']}"
        preflight_hashes = item.get("preflight_sha256", {})
        if preflight_hashes:
            actual_samples = {path.relative_to(allocation).as_posix() for path in (allocation / "samples").glob("*.json")}
            if actual_samples != {name for name in preflight_hashes if name.startswith("samples/")}:
                raise ValueError("Preflight sample inventory changed")
        for relative, expected_hash in preflight_hashes.items():
            if sha256(allocation / relative) != expected_hash:
                raise ValueError(f"Preflight artifact changed: {relative}")
        config = Path(item["config"])
        if sha256(config) != item["config_sha256"]:
            raise ValueError(f"Simulation configuration changed: {config}")
        if sha256(read_json(config)["expected_sampling_design_path"]) != item["expected_design_sha256"]:
            raise ValueError("Expected design changed since preflight")
        log = config.parent / "simulation.log"
        print(f"Simulating {item['dataset']} {item['id']}", flush=True)
        outcome = run_command(config, Path(item["output"]), args.jobs, log, False)
        executions.append({"dataset": item["dataset"], "id": item["id"], **outcome, "log": str(log)})
        write_json(output / "execution.json", {"runs": executions, "status": "in_progress"})
        print(f"Finished {item['id']}: exit={outcome['returncode']}, wall={outcome['wall_seconds']:.2f}s", flush=True)
    failures = sum(item["returncode"] != 0 for item in executions)
    write_json(output / "execution.json", {"runs": executions, "status": "finished", "failed_commands": failures})
    if failures:
        raise RuntimeError(f"{failures} simulation commands failed; inspect execution.json and logs")


def simulate_recoverable(args):
    output = args.output.resolve()
    with exclusive_lock(output / ".recovery-job.lock"):
        state = read_json(output / "preflight.json")
        if state["status"] != "preflight_passed" or not state["plan"].get("completion_diagnostics"):
            raise ValueError("Recovery requires a successful preflight with completion diagnostics enabled")
        for item in state["runs"]:
            for key in ("dataset", "id"):
                name = item[key]
                if not isinstance(name, str) or not name or not all(
                    character.isalnum() or character in "_-" for character in name
                ):
                    raise ValueError(f"Recovery {key} must contain only letters, digits, underscores or hyphens")
        if args.jobs != state["jobs"]:
            raise ValueError("Worker count must match the preflight")
        current = check_package_and_baseline(args.baseline_dir)
        if current["package_manifest_sha256"] != state["provenance"]["package_manifest_sha256"] or current["source_sha256"] != state["provenance"]["source_sha256"]:
            raise ValueError("Package changed since preflight")
        environment = check_dependencies()
        if environment != state["environment"]:
            raise ValueError("Python, platform or installed dependencies changed since preflight")
        verify_models(state["models"])
        import prosimos.simulation_engine
        if prosimos.simulation_engine.run_simulation.__module__ != "prosimos.simulation_engine":
            raise RuntimeError("Prosimos simulation is replaced or guarded; disable the offline guard")
        replications = args.replications or state["plan"]["replications"]
        if replications < state["plan"]["replications"] or state["plan"]["simulation_seed"] + replications - 1 > 2**32 - 1:
            raise ValueError("Invalid replication count for this preflight and seed schedule")
        execution_path = output / "execution.json"
        previous = read_json(execution_path) if execution_path.exists() else None
        if previous is not None and not previous.get("individual_recovery"):
            raise ValueError("Existing legacy execution cannot be used for individual recovery")
        if previous is not None and replications < previous["replications"]:
            raise ValueError("Cannot reduce the requested replication count")
        if previous is None and any(Path(run["output"]).exists() for run in state["runs"]):
            raise FileExistsError("Existing simulation output cannot be adopted as recovery records")
        attempt = uuid.uuid4().hex
        attempt_dir = output / "recovery_attempts" / attempt
        attempt_dir.mkdir(parents=True)
        execution = {"individual_recovery": True, "replications": replications,
                     "attempt": attempt, "status": "in_progress", "runs": [],
                     "scheduled": len(state["runs"]) * state["plan"]["trajectories"] * points_per_trajectory(state["plan"]) * replications,
                     "reused": 0, "newly_executed": 0, "failed": 0,
                     "pending": len(state["runs"]) * state["plan"]["trajectories"] * points_per_trajectory(state["plan"]) * replications,
                     "invalidated": 0}

        def persist_execution():
            atomic_json(attempt_dir / "execution.json", execution)
            atomic_json(execution_path, execution)

        persist_execution()
        for item in state["runs"]:
            config_path = Path(item["config"])
            config = read_json(config_path)
            context = recovery_context(state, item, output)
            run_dir = attempt_dir / item["dataset"] / item["id"]
            run_dir.mkdir(parents=True)
            context["events_directory"] = str(run_dir / "events")
            config["replication_runs"] = replications
            config["recovery_context"] = context
            attempt_config = run_dir / "config.json"
            write_json(attempt_config, config)
            result_path = run_dir / "output"
            log = run_dir / "simulation.log"
            print(f"Recoverable execution {item['dataset']} {item['id']}", flush=True)
            outcome = run_command(attempt_config, result_path, args.jobs, log, False)
            event_dir = Path(context["events_directory"])
            events = [read_json(path) for path in event_dir.glob("*.json")] if event_dir.exists() else []
            if any(row.get("status") not in ("reused", "executed", "failed") for row in events):
                raise ValueError("Invalid recovery attempt event")
            counts = {"scheduled": len(events),
                      "reused": sum(row["status"] == "reused" for row in events),
                      "executed": sum(row["status"] == "executed" for row in events),
                      "failed": sum(row["status"] == "failed" for row in events),
                      "invalidated": sum(row.get("invalidated") is not None for row in events),
                      "invalidation_reasons": [row for row in events if row.get("invalidated") is not None]}
            execution["runs"].append({"dataset": item["dataset"], "id": item["id"], **outcome,
                                      "log": str(log), "output": str(result_path), "recovery": counts})
            execution["reused"] += counts["reused"]
            execution["newly_executed"] += counts["executed"]
            execution["failed"] += counts["failed"]
            execution["invalidated"] += counts["invalidated"]
            execution["pending"] = execution["scheduled"] - execution["reused"] - execution["newly_executed"] - execution["failed"]
            persist_execution()
            if outcome["returncode"] != 0:
                execution["status"] = "failed"
                persist_execution()
                raise RuntimeError(f"Execution failed; inspect {log}")
        if execution["pending"] or execution["failed"]:
            execution["status"] = "failed"
            persist_execution()
            raise RuntimeError("Some scheduled simulations did not complete successfully")
        execution["status"] = "finished"
        persist_execution()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("preflight", "simulate"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--baseline-dir", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--recovery", action="store_true", help="Enable individual simulation recovery")
    parser.add_argument("--replications", type=int, help="Extend recoverable execution to this replication count")
    args = parser.parse_args()
    if args.phase == "preflight":
        if args.plan is None or args.models is None:
            parser.error("--plan and --models are required for preflight")
        prepare(args)
    else:
        if args.replications is not None and (not args.recovery or args.replications < 1):
            parser.error("--replications requires --recovery and a positive value")
        if args.recovery:
            simulate_recoverable(args)
        else:
            simulate(args)


if __name__ == "__main__":
    main()
