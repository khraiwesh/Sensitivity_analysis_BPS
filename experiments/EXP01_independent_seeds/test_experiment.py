import tempfile
import unittest
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from SALib.sample.morris import sample

from experiment_common import GROUPS, compare_preflight, load_plan, validate_design
from validate_results import validate_recovery, validate_run
from split_jobs import create_jobs
from validate_jobs import validate_jobs
from run_experiment import simulate_recoverable


def completion_summary():
    return {"schema_version": 1, "requested_cases": 2, "generated_cases": 2,
            "cases_reaching_end": 2, "cases_not_reaching_end": 0,
            "kpi_case_counts": {metric: 2 for metric in ("cycle_time", "processing_time", "waiting_time")},
            "end_event_executions": {"end": 2}, "warnings": [], "loop_warnings": [],
            "execution_issues": [], "parallel_branch_completion_verified": False,
            "residual_tokens_available": False,
            "zero_kpis": {metric: {"total": 0, "reached_end": 0, "not_reached_end": 0,
                                    "not_represented": 0}
                          for metric in ("cycle_time", "processing_time", "waiting_time")}}


class ExperimentTests(unittest.TestCase):
    def test_pilot_and_full_workload(self):
        configs = Path(__file__).parent / "configs"
        pilot = load_plan(configs / "pilot.json")
        full = load_plan(configs / "full.template.json")
        self.assertEqual(len(pilot["datasets"]) * len(pilot["combinations"]) * pilot["trajectories"] * 7 * pilot["replications"], 112)
        self.assertEqual(len(full["datasets"]) * len(full["combinations"]) * full["trajectories"] * 7 * full["replications"], 15120)
        self.assertEqual([(r["morris_seed"], r["calendar_seed"]) for r in pilot["combinations"]],
                         [(100, 100), (200, 100), (100, 200), (200, 200)])
        for suffix, replications in (("k1", 1), ("k3", 3)):
            plan = load_plan(configs / f"full_three_datasets_{suffix}.template.json")
            self.assertEqual(len(plan["datasets"]) * len(plan["combinations"]), 27)
            self.assertEqual(plan["trajectories"] * 7 * 27 * plan["replications"],
                             7560 * replications)

    def test_rejects_invalid_morris_trajectory(self):
        groups = sorted(GROUPS)
        problem = {"num_vars": 6, "names": groups, "groups": groups, "bounds": [[0.05, 0.95]] * 6}
        matrix = sample(problem, N=2, num_levels=4, seed=100)
        design = {"problem": problem, "samples": matrix.tolist()}
        self.assertEqual(validate_design(design, 2, 4)["shape"], [14, 6])
        broken = matrix.copy()
        broken[1] = broken[0]
        with self.assertRaisesRegex(ValueError, "elementary step"):
            validate_design({"problem": problem, "samples": broken.tolist()}, 2, 4)

    def test_cross_seed_mapping_validation(self):
        left = {"dataset": "ACR", "morris_seed": 100, "calendar_seed": 100,
                "design": {"problem": {}, "samples": []},
                "mappings": {"arrival": {0.35: frozenset({1, 2})},
                             "resource": {0.35: {"r": frozenset({3, 4})}},
                             "quantity": {0.35: [1, 2]}}}
        right = {**left, "calendar_seed": 200,
                 "mappings": {"arrival": {0.35: frozenset({5, 6})},
                              "resource": {0.35: {"r": frozenset({7, 8})}},
                              "quantity": {0.35: [1, 2]}}}
        self.assertEqual(len(compare_preflight({"A": left, "C": right})), 1)
        right["mappings"]["resource"][0.35]["r"] = frozenset({7})
        with self.assertRaisesRegex(ValueError, "magnitude"):
            compare_preflight({"A": left, "C": right})

    def test_missing_results_are_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = {"trajectories": 2, "replications": 1, "resource_allocation_seed": 7,
                    "cases": 100, "simulation_seed": 100}
            run = {"dataset": "ACR", "id": "A", "morris_seed": 100, "calendar_seed": 100,
                   "output": str(root / "output"), "preflight": str(root / "preflight")}
            result = validate_run(run, plan, None)
            self.assertFalse(result["valid"])
            self.assertFalse(result["terminal_case_completion_verified"])
            self.assertEqual(result["successful"], 0)
            self.assertEqual(result["incomplete"], 14)

    def test_independent_jobs_detect_missing_and_duplicate(self):
        configs = Path(__file__).parent / "configs"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            jobs = root / "jobs"
            manifest = create_jobs(configs / "full_three_datasets_k1.template.json", jobs)
            self.assertEqual(manifest["job_count"], 27)
            self.assertEqual(len({entry["id"] for entry in manifest["jobs"]}), 27)
            results = root / "results"
            results.mkdir()
            with self.assertRaisesRegex(ValueError, "Missing or unexpected"):
                validate_jobs(jobs / "jobs.json", results)
            manifest["jobs"][1]["id"] = manifest["jobs"][0]["id"]
            from experiment_common import write_json
            write_json(jobs / "jobs.json", manifest)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                validate_jobs(jobs / "jobs.json", results)

    def test_independent_jobs_reject_changed_settings(self):
        configs = Path(__file__).parent / "configs"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            jobs = root / "jobs"
            manifest = create_jobs(configs / "full_three_datasets_k1.template.json", jobs)
            results = root / "results"
            results.mkdir()
            for entry in manifest["jobs"]:
                folder = results / entry["id"]
                folder.mkdir()
                (folder / "preflight.json").write_text("{}", encoding="utf-8")
            first = manifest["jobs"][0]
            plan = load_plan(jobs / first["plan"])
            plan["cases"] += 1
            from experiment_common import write_json
            state = {"runs": [{}], "plan": plan}
            write_json(results / first["id"] / "preflight.json", state)
            write_json(results / first["id"] / "consolidated_results.json", {"valid": True, "preflight": state})
            with patch("validate_jobs.check_package_and_baseline",
                       return_value={"package_manifest_sha256": "source"}):
                with self.assertRaisesRegex(ValueError, "settings differ"):
                    validate_jobs(jobs / "jobs.json", results)

    def test_independent_jobs_compare_fixed_morris_seed(self):
        from experiment_common import read_json, write_json
        configs = Path(__file__).parent / "configs"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan = read_json(configs / "full_three_datasets_k1.template.json")
            plan.update(datasets=["ACR"], morris_seeds=[100], calendar_seeds=[100, 200])
            write_json(root / "plan.json", plan)
            manifest = create_jobs(root / "plan.json", root / "jobs")
            expected = read_json(Path(__file__).parent / "model_fingerprints.json")["ACR"]
            model_path = root / "model.json"
            write_json(model_path, {})
            results = root / "results"
            for entry in manifest["jobs"]:
                folder = results / entry["id"]
                allocation = folder / "pre" / "allocation_seed_7"
                (allocation / "sensitivity_analysis_inputs").mkdir(parents=True)
                write_json(allocation / "sensitivity_analysis_inputs" / "sa_config.json",
                           {"problem": {}, "samples": []})
                item = {"dataset": "ACR", "id": "m100_c" + str(entry["calendar_seed"]), "morris_seed": 100,
                        "calendar_seed": entry["calendar_seed"], "preflight": str(folder / "pre")}
                state = {"runs": [item], "plan": load_plan(root / "jobs" / entry["plan"]),
                         "models": {"ACR": {"bpmn_sha256": expected["bpmn_sha256"],
                                            "json_sha256": expected["json_sha256"], "json": str(model_path)}},
                         "provenance": {"package_manifest_sha256": "source"},
                         "environment": {"python": "3.11", "installed": ["fixture"]}}
                write_json(folder / "preflight.json", state)
                write_json(folder / "consolidated_results.json", {"valid": True, "preflight": state})
                write_json(folder / "execution.json", {"status": "finished", "runs": [
                    {"dataset": "ACR", "id": item["id"]}]})
            mapping = {"arrival": {0.35: frozenset({1})},
                       "resource": {0.35: {"r": frozenset({2})}}, "quantity": {0.35: [1]}}
            with patch("validate_jobs.check_package_and_baseline", return_value={"package_manifest_sha256": "source"}), \
                 patch("validate_jobs.check_dependencies", return_value={"python": "3.11", "installed": ["fixture"]}), \
                 patch("validate_jobs.verify_models"), patch("validate_jobs.validate_design"), \
                 patch("validate_jobs.validate_run", return_value={"valid": True, "scheduled": 280, "successful": 280}), \
                 patch("validate_jobs.infer_calendar_resolution_minutes"), \
                 patch("validate_jobs.build_calendar_with_neighbors"), \
                 patch("validate_jobs.load_samples", return_value={}), \
                 patch("validate_jobs.level_mappings", return_value=mapping):
                result = validate_jobs(root / "jobs" / "jobs.json", results)
            self.assertTrue(result["comparisons"]["ACR"][0]["same_morris_design"])

    def test_recovery_validator_checks_records_against_outputs(self):
        from experiment_common import recovery_context, sha256, write_json
        from src.simulation_pipeline.simulation.recovery_records import execute_or_reuse, sample_identity
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pre = root / "pre" / "allocation_seed_7"
            samples_dir = pre / "samples"
            samples_dir.mkdir(parents=True)
            samples_path = samples_dir / "samples_morris_00000_00006.json"
            write_json(samples_path, {str(i): {"id": i} for i in range(7)})
            design = root / "design.json"
            write_json(design, {"samples": []})
            config = root / "config.json"
            write_json(config, {"expected_sampling_design_path": str(design)})
            state = {"plan": {"resource_allocation_seed": 7, "trajectories": 1,
                              "replications": 1, "simulation_seed": 100, "cases": 2},
                     "models": {"ACR": {"bpmn_sha256": "bpmn", "json_sha256": "model"}},
                     "provenance": {"source_sha256": {"fixture": "source"}},
                     "environment": {"installed": ["fixture"], "python": "3.11"}}
            item = {"dataset": "ACR", "id": "m100_c100", "morris_seed": 100,
                    "calendar_seed": 100, "preflight": str(root / "pre"),
                    "config": str(config), "config_sha256": sha256(config),
                    "expected_design_sha256": sha256(design),
                    "preflight_sha256": {"samples/" + samples_path.name: sha256(samples_path)}}
            context = recovery_context(state, item, root)
            run = root / "output" / "allocation_seed_7" / "simulation_results" / "sim_results_2_cases" / "run_1"
            run.mkdir(parents=True)
            rows, diagnostics = [], []
            for sample in range(7):
                metrics = [{"sample_id": sample, "metric": metric, "count": 2,
                            "min": 0.0, "max": 2.0, "avg": 1.0, "total": 2.0}
                           for metric in ("cycle_time", "processing_time", "waiting_time")]
                summary = completion_summary()
                result = {"sample_id": sample, "error": None, "process_rows": metrics,
                          "completion_summary": summary}
                identity = sample_identity(context, sample, context["samples"][str(sample)],
                                           1, 100, 2, "2023-01-01T00:00:00+02:00", True)
                path = Path(context["directory"]) / "replication_1" / f"sample_{sample}.json"
                execute_or_reuse(path, identity, lambda: result)
                rows.extend(metrics)
                diagnostics.append({"sample_id": sample, "replication": 1, "simulation_seed": 100, **summary})
            pd.DataFrame(rows).to_parquet(run / "process_chunk_00001.parquet", index=False)
            write_json(run / "completion_chunk_00001.json", diagnostics)
            outcome = {"output": str(root / "output")}
            validate_recovery(state, item, outcome, root, 1)
            rows[0]["avg"] = 9.0
            pd.DataFrame(rows).to_parquet(run / "process_chunk_00001.parquet", index=False)
            with self.assertRaises(AssertionError):
                validate_recovery(state, item, outcome, root, 1)

    def test_exp01_runner_recovers_and_extends_mocked_job(self):
        self._assert_runner_recovers_and_extends(True)

    def test_exp02_five_group_runner_recovers_and_extends_mocked_job(self):
        self._assert_runner_recovers_and_extends(False)

    def _assert_runner_recovers_and_extends(self, gateway):
        import prosimos.simulation_engine
        from experiment_common import read_json, sha256, write_json
        from src.simulation_pipeline.simulation import simulate_samples as simulation

        class FakeSimulator:
            name = "mock"

            def __init__(self):
                self.calls = []

            def simulate(self, **kwargs):
                data = json.loads(Path(kwargs["json_path"]).read_text(encoding="utf-8"))
                self.calls.append((data["id"], kwargs["seed"]))
                value = float(data["id"] + kwargs["seed"])
                rows = [{"metric": metric, "count": 2, "min": value, "max": value,
                         "avg": value, "total": value * 2}
                        for metric in ("cycle_time", "processing_time", "waiting_time")]
                return {"error": None, "process_rows": rows, "task_rows": [],
                        "resource_rows": [], "case_rows": [],
                        "completion_summary": completion_summary()}

        class Sequential:
            def __init__(self, **kwargs):
                pass

            def __call__(self, tasks):
                return [fn(*args, **kwargs) for fn, args, kwargs in tasks]

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pre = root / "pre" / "allocation_seed_7"
            samples = pre / "samples"
            samples.mkdir(parents=True)
            count = 7 if gateway else 6
            chunk = samples / f"samples_morris_00000_{count - 1:05d}.json"
            write_json(chunk, {str(i): {"id": i} for i in range(count)})
            bpmn = root / "model.bpmn"
            model = root / "model.json"
            bpmn.write_text("fixture-bpmn", encoding="utf-8")
            model.write_text("fixture-model", encoding="utf-8")
            design = root / "design.json"
            write_json(design, {"samples": []})
            config = root / "config.json"
            write_json(config, {"expected_sampling_design_path": str(design)})
            item = {"dataset": "ACR", "id": "m100_c100", "morris_seed": 100,
                    "calendar_seed": 100, "preflight": str(root / "pre"),
                    "output": str(root / "legacy-output"), "config": str(config),
                    "config_sha256": sha256(config), "expected_design_sha256": sha256(design),
                    "preflight_sha256": {"samples/" + chunk.name: sha256(chunk)}}
            provenance = {"package_manifest_sha256": "source", "source_sha256": {"file": "hash"}}
            environment = {"python": "3.11", "installed": ["fixture"]}
            plan = {"completion_diagnostics": True, "replications": 1, "simulation_seed": 100,
                    "resource_allocation_seed": 7, "trajectories": 1, "cases": 2}
            if not gateway:
                plan["parameter_groups"] = ["TRD", "AD", "RC", "AC", "RN"]
            state = {"status": "preflight_passed", "jobs": 1, "runs": [item], "plan": plan,
                     "provenance": provenance, "environment": environment,
                     "models": {"ACR": {"bpmn": str(bpmn), "json": str(model),
                                        "bpmn_sha256": sha256(bpmn), "json_sha256": sha256(model)}}}
            write_json(root / "preflight.json", state)
            simulator = FakeSimulator()

            def fake_command(config_file, output, jobs, log, generate_only):
                current = read_json(config_file)
                simulation.simulate_all_samples(
                    total_cases=2, bpmn_path=str(bpmn), start_iso="2023-01-01T00:00:00+02:00",
                    base_out_dir=output / "allocation_seed_7" / "simulation_results",
                    problem={"num_vars": 1, "names": ["x"]}, chunk_files=[chunk],
                    replication_runs=current["replication_runs"], simulator=simulator,
                    simulation_seed=100, completion_diagnostics=True,
                    recovery_context=current["recovery_context"])
                return {"returncode": 0, "wall_seconds": 1.0}

            def fake_engine():
                pass
            fake_engine.__module__ = "prosimos.simulation_engine"
            args = SimpleNamespace(output=root, jobs=1, baseline_dir=None, replications=None)
            with patch("run_experiment.check_package_and_baseline", return_value=provenance), \
                 patch("run_experiment.check_dependencies", return_value=environment), \
                 patch("run_experiment.verify_models"), patch("run_experiment.run_command", fake_command), \
                 patch.object(prosimos.simulation_engine, "run_simulation", fake_engine), \
                 patch.object(simulation, "Parallel", Sequential), \
                 patch.object(simulation, "delayed", lambda fn: lambda *a, **k: (fn, a, k)), \
                 patch.object(simulation, "joblib_tqdm", lambda **kwargs: nullcontext()):
                with patch("run_experiment.check_dependencies", return_value={"python": "other", "installed": []}):
                    with self.assertRaisesRegex(ValueError, "dependencies changed"):
                        simulate_recoverable(args)
                with patch("run_experiment.check_package_and_baseline",
                           return_value={"package_manifest_sha256": "changed", "source_sha256": {}}):
                    with self.assertRaisesRegex(ValueError, "Package changed"):
                        simulate_recoverable(args)
                self.assertEqual(simulator.calls, [])
                simulate_recoverable(args)
                initial = read_json(root / "execution.json")
                self.assertEqual((initial["scheduled"], initial["newly_executed"], initial["reused"]),
                                 (count, count, 0))
                args.replications = 3
                simulate_recoverable(args)
            final = read_json(root / "execution.json")
            self.assertEqual((final["scheduled"], final["newly_executed"], final["reused"], final["pending"]),
                             (3 * count, 2 * count, count, 0))
            self.assertEqual(len(simulator.calls), 3 * count)
            self.assertEqual(sum(seed == 100 for _, seed in simulator.calls), count)
            self.assertEqual(len(list((root / "recovery_attempts").glob("*/execution.json"))), 2)
            validate_recovery(state, item, final["runs"][0], root, 3)


if __name__ == "__main__":
    unittest.main()
