"""Build completed synthetic EXP03-format jobs without invoking Prosimos."""

import contextlib
import json
import sys
from pathlib import Path
from unittest.mock import patch


def main():
    package, destination, method = map(Path, sys.argv[1:4])
    method = str(method)
    with_gateway = len(sys.argv) < 5 or sys.argv[4] == "with_gateway"
    sys.path.insert(0, str(package / "experiments" / "EXP03_morris_vs_sobol"))
    import run_job
    import test_recovery_exp03 as fixtures
    from experiment_common import check_dependencies, check_package_and_baseline, sha256
    from src.simulation_pipeline.simulation.recovery_records import (
        atomic_json, digest, sample_identity,
    )

    fixture = fixtures.RecoveryWorkflowTests()
    fixture.root = destination
    fixture.model = {}
    for kind in ("bpmn", "json"):
        path = destination / ("model." + kind)
        path.write_text('{"gateway_branching_probabilities":[]}', encoding="utf-8")
        fixture.model[kind] = str(path)
        fixture.model[kind + "_sha256"] = sha256(path)

    job, state, problem, matrix, samples = fixture.fixture(
        6 if with_gateway else 5, "run", method, size=2 if method == "morris" else 4
    )
    labels = [
        "Tasks and Resources Distributions", "Arrival Distribution",
        "Resource Calendars", "Arrival Calendar", "Resource Numbers", "Gateways",
    ]
    problem["groups"] = labels if with_gateway else labels[:-1]
    for sample in samples.values():
        sample["gateway_branching_probabilities"] = []
    job.update({
        "schema_version": 1, "id": f"fixture_{method}", "dataset": "BPIC_2012",
        "variant": "with_gateway" if with_gateway else "without_gateway",
        "kpis": list(fixtures.METRICS),
        "max_workers": 1, "completion_diagnostics": True, "cases": 3,
        "configuration_g": {
            "trd_f": 0.2, "ad_f": 0.2, "rc_f": 0.2, "ac_f": 0.2,
            "gateway_aitchison_step": 0.23, "resource_quantity_f": 0.2,
        },
    })
    root = Path(job["output_dir"])
    jobs = destination / "jobs"
    jobs.mkdir()
    job_path = jobs / "job.json"
    job_path.write_text(json.dumps(job), encoding="utf-8")
    job_hash = sha256(job_path)
    manifest_path = jobs / "jobs.json"
    manifest_path.write_text(json.dumps({
        "schema_version": 1,
        "jobs": [{"id": job["id"], "path": "job.json", "sha256": job_hash}],
    }), encoding="utf-8")
    manifest_hash = sha256(manifest_path)

    allocation = root / "preflight" / "allocation_seed_7"
    inputs = allocation / "sensitivity_analysis_inputs"
    inputs.mkdir(parents=True)
    (allocation / "samples").mkdir()
    (allocation / "samples" / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
    design = {"problem": problem, "samples": matrix.tolist()}
    sa = {
        **design, "expected_total_samples": len(samples), "is_sobol": method == "sobol",
        "is_groups": True, "simulation_seed": 100, "seed": 100, "cases_list": [3],
        "calc_second_order": False, "num_levels": 4, "conf_level": 0.95,
    }
    (inputs / "sa_config.json").write_text(json.dumps(sa), encoding="utf-8")
    if method == "sobol":
        (inputs / "sampling_design.json").write_text(json.dumps(design), encoding="utf-8")
    (allocation / "configuration_g_diagnostics.json").write_text("{}", encoding="utf-8")
    user = {
        "is_sobol": method == "sobol", "is_groups": True, "is_gateway": with_gateway,
        "seed": 100, "calendar_seed": 100, "effective_calendar_seed": 100,
        "simulation_seed": 100, "cases_list": [3], "replication_runs": 1,
        "completion_diagnostics": True, "configuration_mode": "G",
        "is_arrival_distribution": True, "is_arrival_calendar": True,
        "is_tasks_resources": True, "is_resource_calendars": True,
        "is_resource_numbers": True, "num_levels": 4, "generate_only": True,
        "n_jobs": 1, "n_samples": job["sample_size"] if method == "sobol" else None,
        "n_trajectories": job["sample_size"] if method == "morris" else None,
        "configuration_g": {**job["configuration_g"], "resource_allocation_seed": 7},
    }
    if method == "sobol":
        user["gateway_reference_morris_delta"] = 0.6
    (allocation / "user_config.json").write_text(json.dumps(user), encoding="utf-8")
    (root / "expected_design.json").write_text(json.dumps(design), encoding="utf-8")
    (root / "simulation_config.json").write_text("{}", encoding="utf-8")
    state.update({
        "schema_version": 1, "status": "preflight_passed", "job": job,
        "job_sha256": job_hash, "manifest_sha256": manifest_hash,
        "workers": 1, "provenance": check_package_and_baseline(),
        "environment": check_dependencies(),
        "artifacts": run_job._artifacts(allocation),
        "simulation_config_sha256": sha256(root / "simulation_config.json"),
        "expected_design_sha256": sha256(root / "expected_design.json"),
        "configuration_hashes": {key: digest(value) for key, value in samples.items()},
    })
    (root / "preflight.json").write_text(json.dumps(state), encoding="utf-8")

    def fake_command(config_path, output, workers, log, generate_only):
        config = json.loads(config_path.read_text(encoding="utf-8"))
        context = config["recovery_context"]
        allocation = output / "allocation_seed_7"
        sample_dir = allocation / "samples"
        sample_dir.mkdir(parents=True)
        (sample_dir / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
        completion = []
        for sample_id, sample in enumerate(samples.values()):
            summary = {
                "schema_version": 1, "requested_cases": 3, "generated_cases": 3,
                "cases_reaching_end": 3, "cases_not_reaching_end": 0,
                "kpi_case_counts": {metric: 3 for metric in fixtures.METRICS},
                "end_event_executions": {"end": 3}, "warnings": [],
                "loop_warnings": [], "execution_issues": [],
                "parallel_branch_completion_verified": False, "residual_tokens_available": False,
                "zero_kpis": {
                    metric: {"total": 0, "reached_end": 0, "not_reached_end": 0, "not_represented": 0}
                    for metric in fixtures.METRICS
                },
            }
            x = sample["coordinates"]
            values = [10 + x[0] + x[1] ** 2 + x[2] * x[3],
                      5 + x[1] + x[2] ** 2,
                      2 + x[3] + x[4] ** 2 + (x[5] if with_gateway else 0)]
            rows = [
                {"sample_id": sample_id, "metric": metric, "count": 3,
                 "min": value, "max": value, "avg": value, "total": 3 * value}
                for metric, value in zip(fixtures.METRICS, values)
            ]
            identity = sample_identity(context, sample_id, digest(sample), 1, 100, 3, fixtures.START, True)
            payload = {
                "identity": identity, "runtime_seconds": 0.1,
                "result": {"sample_id": sample_id, "error": None, "process_rows": rows,
                           "completion_summary": summary},
            }
            record = Path(context["directory"]) / "replication_1" / f"sample_{sample_id}.json"
            atomic_json(record, {"schema_version": 1, "status": "completed",
                                 "payload": payload, "sha256": digest(payload)})
            atomic_json(Path(context["events_directory"]) / f"r1_s{sample_id}.json",
                        {"sample_id": sample_id, "replication": 1, "status": "executed", "invalidated": None})
            completion.append({**summary, "sample_id": sample_id, "replication": 1, "simulation_seed": 100})
        run = allocation / "simulation_results" / "sim_results_3_cases" / "run_1"
        atomic_json(run / "completion_chunk_00001.json", completion)
        return {"returncode": 0, "wall_seconds": 0.1}

    with patch.object(run_job, "verify_preflight", return_value=state), \
         patch.object(run_job, "_assert_real_simulator"), \
         patch.object(run_job, "run_command", side_effect=fake_command):
        run_job.simulate_recoverable(job, job_hash, manifest_hash, 1)
    print(json.dumps({"manifest": str(manifest_path), "job_id": job["id"], "model": fixture.model}))


if __name__ == "__main__":
    main()
