import json
import hashlib
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from SALib.sample.morris import sample as morris_sample
from SALib.analyze.morris import analyze as morris_analyze

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.simulation_pipeline.simulation import simulate_samples as simulation
from src.simulation_pipeline.simulation.recovery_records import digest, execute_or_reuse, exclusive_lock, read_record
from src.sensitivity_analysis.morris_analysis import _grouped_elementary_effect_statistics
from run_configuration_g import run


def completion_summary(reached=2):
    return {"schema_version": 1, "requested_cases": 2, "generated_cases": 2,
            "cases_reaching_end": reached, "cases_not_reaching_end": 2 - reached,
            "kpi_case_counts": {metric: 2 for metric in ("cycle_time", "processing_time", "waiting_time")},
            "end_event_executions": {"end": reached}, "warnings": [], "loop_warnings": [],
            "execution_issues": [], "parallel_branch_completion_verified": False,
            "residual_tokens_available": False,
            "zero_kpis": {metric: {"total": 0, "reached_end": 0, "not_reached_end": 0,
                                    "not_represented": 0}
                          for metric in ("cycle_time", "processing_time", "waiting_time")}}


class RecoveryRecordTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "record.json"
        self.identity = {"sample_id": 1, "requested_cases": 2, "completion_diagnostics": True,
                         "configuration": "config-hash", "source": "source-hash",
                         "dependencies": ["fixture"], "replication": 1, "simulation_seed": 100}
        self.calls = 0

    def run_sample(self):
        self.calls += 1
        rows = [{"sample_id": 1, "metric": metric, "count": 2, "min": 0.0, "max": 2.0,
                 "avg": 1.0, "total": 2.0}
                for metric in ("cycle_time", "processing_time", "waiting_time")]
        return {"sample_id": 1, "error": None, "process_rows": rows,
                "completion_summary": completion_summary(1)}

    def test_completed_record_survives_interruption_and_reuses(self):
        result, status, invalid = execute_or_reuse(self.path, self.identity, self.run_sample)
        self.assertEqual((status, invalid), ("executed", None))
        recovered, status, invalid = execute_or_reuse(self.path, self.identity, self.run_sample)
        self.assertEqual((status, invalid), ("reused", None))
        self.assertEqual(recovered, result)
        self.assertEqual(self.calls, 1)

    def test_partial_corrupt_and_incompatible_records_are_preserved_and_replaced(self):
        for change in ("partial", "corrupt", "configuration", "source", "dependencies"):
            with self.subTest(change=change):
                execute_or_reuse(self.path, self.identity, self.run_sample)
                identity = dict(self.identity)
                if change == "partial":
                    self.path.write_text('{"payload":', encoding="utf-8")
                elif change == "corrupt":
                    record = json.loads(self.path.read_text(encoding="utf-8"))
                    record["payload"]["result"]["process_rows"][0]["avg"] = 99
                    self.path.write_text(json.dumps(record), encoding="utf-8")
                else:
                    identity[change] = "different"
                _, status, invalid = execute_or_reuse(self.path, identity, self.run_sample)
                self.assertEqual(status, "executed")
                self.assertIsNotNone(invalid)
                read_record(self.path, identity)
            self.path.unlink()
        self.assertEqual(len(list((self.path.parent / "invalid").glob("*.reason.json"))), 5)

    def test_incomplete_kpis_never_produce_a_completed_record(self):
        def incomplete():
            result = self.run_sample()
            result["process_rows"][0]["count"] = 1
            return result
        with self.assertRaisesRegex(ValueError, "case count"):
            execute_or_reuse(self.path, self.identity, incomplete)
        self.assertFalse(self.path.exists())

    def test_failed_simulation_is_not_reused(self):
        result, status, _ = execute_or_reuse(
            self.path, self.identity, lambda: {"sample_id": 1, "error": "mock failure"})
        self.assertEqual(status, "failed")
        self.assertEqual(result["error"], "mock failure")
        self.assertFalse(self.path.exists())
        _, status, _ = execute_or_reuse(self.path, self.identity, self.run_sample)
        self.assertEqual(status, "executed")

    def test_incomplete_diagnostics_never_produce_a_record(self):
        def incomplete():
            result = self.run_sample()
            del result["completion_summary"]["zero_kpis"]
            return result
        with self.assertRaisesRegex(ValueError, "zero-count diagnostics"):
            execute_or_reuse(self.path, self.identity, incomplete)
        self.assertFalse(self.path.exists())

    def test_inconsistent_end_event_counts_are_rejected(self):
        def inconsistent():
            result = self.run_sample()
            result["completion_summary"]["end_event_executions"] = {"end": 0}
            return result
        with self.assertRaisesRegex(ValueError, "End-event executions"):
            execute_or_reuse(self.path, self.identity, inconsistent)
        self.assertFalse(self.path.exists())

    def test_changed_generated_configuration_is_rejected_before_execution(self):
        context = {"directory": str(self.path.parent), "identity": {},
                   "samples": {"1": digest({"value": 1})}}
        with self.assertRaisesRegex(ValueError, "differs from preflight"):
            simulation._recoverable_sample(
                recovery_context=context, replication=1, sample_id=1,
                sample_data={"value": 2})

    def test_sample_lock_refuses_concurrent_use(self):
        with exclusive_lock(self.path.with_suffix(".lock")):
            with self.assertRaisesRegex(RuntimeError, "lock is held"):
                execute_or_reuse(self.path, self.identity, self.run_sample)
        self.assertEqual(self.calls, 0)

    def test_model_change_during_execution_cannot_create_record(self):
        root = Path(self.directory.name)
        bpmn, model = root / "model.bpmn", root / "model.json"
        bpmn.write_text("before", encoding="utf-8")
        model.write_text("model", encoding="utf-8")
        models = {"bpmn": str(bpmn), "json": str(model),
                  "bpmn_sha256": hashlib.sha256(bpmn.read_bytes()).hexdigest(),
                  "json_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}
        context = {"directory": str(root / "records"), "identity": {"models": models},
                   "samples": {"1": digest({})}}

        def changed(**kwargs):
            bpmn.write_text("after", encoding="utf-8")
            return self.run_sample()

        with patch.object(simulation, "simulate_sample", changed), \
             self.assertRaisesRegex(ValueError, "model changed"):
            simulation._recoverable_sample(
                recovery_context=context, replication=1, sample_id=1, sample_data={},
                bpmn_path=str(bpmn), total_cases=2, start_iso="start",
                simulation_seed=100, capture_completion_summary=True)
        self.assertFalse((root / "records" / "replication_1" / "sample_1.json").exists())

    def test_two_workers_persist_and_reuse_separate_records(self):
        summary = completion_summary()

        class FakeSimulator:
            name = "mock"

            def simulate(self, **kwargs):
                sample_id = json.loads(Path(kwargs["json_path"]).read_text(encoding="utf-8"))["id"]
                rows = [{"metric": metric, "count": 2, "min": 0.0, "max": 2.0,
                         "avg": 1.0, "total": 2.0}
                        for metric in ("cycle_time", "processing_time", "waiting_time")]
                return {"sample_id": sample_id, "error": None, "process_rows": rows,
                        "task_rows": [], "resource_rows": [], "case_rows": [],
                        "completion_summary": {**summary, "warnings": [f"sample-{sample_id}"]}}

        root = Path(self.directory.name)
        bpmn, model, chunk = root / "model.bpmn", root / "model.json", root / "samples.json"
        bpmn.write_text("bpmn", encoding="utf-8")
        model.write_text("model", encoding="utf-8")
        samples = {str(i): {"id": i} for i in range(2)}
        chunk.write_text(json.dumps(samples), encoding="utf-8")
        models = {"bpmn": str(bpmn), "json": str(model),
                  "bpmn_sha256": hashlib.sha256(bpmn.read_bytes()).hexdigest(),
                  "json_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}
        context = {"directory": str(root / "records"), "identity": {"models": models},
                   "samples": {key: digest(value) for key, value in samples.items()}}
        common = dict(total_cases=2, bpmn_path=str(bpmn), start_iso="start",
                      problem={"num_vars": 1, "names": ["x"]}, chunk_files=[chunk],
                      replication_runs=1, simulator=FakeSimulator(), simulation_seed=100,
                      completion_diagnostics=True, recovery_context=context, n_jobs=2)
        simulation.simulate_all_samples(**common, base_out_dir=root / "initial")
        simulation.simulate_all_samples(**common, base_out_dir=root / "recovered")
        summary_path = root / "recovered" / "sim_results_2_cases" / "recovery_summary.json"
        self.assertEqual(json.loads(summary_path.read_text(encoding="utf-8"))["reused"], 2)
        diagnostics_path = root / "recovered" / "sim_results_2_cases" / "run_1" / "completion_chunk_00001.json"
        diagnostics = json.loads(diagnostics_path.read_text(encoding="utf-8"))
        self.assertEqual([row["warnings"] for row in diagnostics], [["sample-0"], ["sample-1"]])

    def test_interruption_and_incremental_replications_match_joint_analysis(self):
        class FakeSimulator:
            name = "mock"

            def __init__(self):
                self.calls = []

            def simulate(self, **kwargs):
                item = json.loads(Path(kwargs["json_path"]).read_text(encoding="utf-8"))
                self.calls.append((item["id"], kwargs["seed"]))
                value = float(kwargs["seed"] + item["id"] ** 2)
                rows = [{"metric": metric, "count": 2, "min": value, "max": value,
                         "avg": value, "total": 2 * value}
                        for metric in ("cycle_time", "processing_time", "waiting_time")]
                return {"error": None, "process_rows": rows, "task_rows": [],
                        "resource_rows": [], "case_rows": [],
                        "completion_summary": completion_summary()}

        class Sequential:
            def __init__(self, **kwargs):
                pass

            def __call__(self, tasks):
                return [fn(*args, **kwargs) for fn, args, kwargs in tasks]

        root = Path(self.directory.name)
        samples = {str(i): {"id": i} for i in range(14)}
        chunk = root / "samples.json"
        chunk.write_text(json.dumps(samples), encoding="utf-8")
        bpmn = root / "model.bpmn"
        model = root / "model.json"
        bpmn.write_text("fixture-bpmn", encoding="utf-8")
        model.write_text("fixture-model", encoding="utf-8")
        problem = {"num_vars": 6, "names": [f"x{i}" for i in range(6)],
                   "groups": [f"g{i}" for i in range(6)], "bounds": [[0.05, 0.95]] * 6}
        matrix = morris_sample(problem, N=2, num_levels=4, seed=100)
        models = {"bpmn": str(bpmn), "json": str(model),
                  "bpmn_sha256": hashlib.sha256(bpmn.read_bytes()).hexdigest(),
                  "json_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}
        context = {"directory": str(root / "records"), "identity": {"source": "fixture", "models": models},
                   "samples": {key: digest(value) for key, value in samples.items()}}
        simulator = FakeSimulator()
        common = dict(total_cases=2, bpmn_path=str(bpmn), start_iso="2023-01-01",
                      problem=problem, chunk_files=[chunk], disk_format="parquet",
                      simulator=simulator, simulation_seed=100, completion_diagnostics=True)
        with patch.object(simulation, "Parallel", Sequential), \
             patch.object(simulation, "delayed", lambda fn: lambda *a, **k: (fn, a, k)), \
             patch.object(simulation, "joblib_tqdm", lambda **kwargs: nullcontext()):
            simulation._recoverable_sample(
                recovery_context=context, replication=1, sample_id=0, sample_data=samples["0"],
                bpmn_path=str(bpmn), total_cases=2, start_iso="2023-01-01",
                simulator=simulator, simulation_seed=100, capture_completion_summary=True)
            simulation.simulate_all_samples(**common, base_out_dir=root / "initial",
                                            replication_runs=1, recovery_context=context)
            self.assertEqual(len(simulator.calls), 14)
            simulation.simulate_all_samples(**common, base_out_dir=root / "incremental",
                                            replication_runs=3, recovery_context=context)
            self.assertEqual(len(simulator.calls), 42)
            incremental_calls = list(simulator.calls)
            simulator.calls.clear()
            simulation.simulate_all_samples(**common, base_out_dir=root / "joint",
                                            replication_runs=3, recovery_context={
                                                **context, "directory": str(root / "joint-records")})
            self.assertEqual(len(simulator.calls), 42)
        self.assertEqual(incremental_calls.count((0, 100)), 1)
        for folder in ("incremental", "joint"):
            simulation.merge_parquet_chunks(False, [2], root / folder, root / (folder + "-analysis"))
        left = pd.read_parquet(root / "incremental-analysis" / "run_avg_2_cases" / "process_kpis_2_cases.parquet")
        right = pd.read_parquet(root / "joint-analysis" / "run_avg_2_cases" / "process_kpis_2_cases.parquet")
        pd.testing.assert_frame_equal(left, right)
        values = left.loc[left["metric"] == "cycle_time"].sort_values("sample_id")["avg"].to_numpy()
        joint_values = right.loc[right["metric"] == "cycle_time"].sort_values("sample_id")["avg"].to_numpy()
        a = _grouped_elementary_effect_statistics(problem, matrix, values, 4)
        b = _grouped_elementary_effect_statistics(problem, matrix, joint_values, 4)
        for group in a:
            np.testing.assert_allclose([a[group]["mu"], a[group]["mu_star"], a[group]["sigma"]],
                                       [b[group]["mu"], b[group]["mu_star"], b[group]["sigma"]])
        a = morris_analyze(problem, matrix, values, num_levels=4, seed=100)
        b = morris_analyze(problem, matrix, joint_values, num_levels=4, seed=100)
        self.assertEqual(a["names"], b["names"])
        for field in ("mu", "mu_star", "mu_star_conf", "sigma"):
            np.testing.assert_allclose(a[field], b[field], rtol=0, atol=0)

    def test_complete_mocked_pipeline_incremental_matches_joint(self):
        package = Path(__file__).resolve().parents[2]
        root = Path(self.directory.name)
        config = json.loads((package / "configs" / "quick_smoke.json").read_text(encoding="utf-8"))
        bpmn = package / "examples" / "minimal_process" / "minimal_process.bpmn"
        model = package / "examples" / "minimal_process" / "minimal_process.json"
        config.update(bpmn_path=str(bpmn), json_path=str(model), cases_list=[2],
                      completion_diagnostics=True, output_dir=str(root / "preflight"))
        config_path = root / "input.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        run(config_path, generate_only=True, n_jobs=1)
        pre = root / "preflight" / "allocation_seed_7"
        design = json.loads((pre / "sensitivity_analysis_inputs" / "sa_config.json").read_text())
        design_path = root / "design.json"
        design_path.write_text(json.dumps({"problem": design["problem"], "samples": design["samples"]}),
                               encoding="utf-8")
        samples = {}
        for path in (pre / "samples").glob("*.json"):
            samples.update(json.loads(path.read_text(encoding="utf-8")))
        context = {"directory": str(root / "records"),
                   "identity": {"models": {"bpmn": str(bpmn), "json": str(model),
                                           "bpmn_sha256": hashlib.sha256(bpmn.read_bytes()).hexdigest(),
                                           "json_sha256": hashlib.sha256(model.read_bytes()).hexdigest()}},
                   "samples": {key: digest(value) for key, value in samples.items()}}
        calls = []

        class FakeSimulator:
            name = "mock"

            def simulate(self, **kwargs):
                data = json.loads(Path(kwargs["json_path"]).read_text(encoding="utf-8"))
                value = float(int(digest(data)[:5], 16) + kwargs["seed"])
                calls.append(kwargs["seed"])
                rows = [{"metric": metric, "count": 2, "min": value, "max": value,
                         "avg": value, "total": 2 * value}
                        for metric in ("cycle_time", "processing_time", "waiting_time")]
                return {"error": None, "process_rows": rows, "task_rows": [],
                        "resource_rows": [], "case_rows": [], "completion_summary": completion_summary()}

        config.update(expected_sampling_design_path=str(design_path), recovery_context=context)
        with patch.object(simulation, "ProsimosSimulator", return_value=FakeSimulator()):
            for name, replications in (("initial", 1), ("incremental", 3), ("joint", 3)):
                config["replication_runs"] = replications
                if name == "joint":
                    config["recovery_context"] = {**context, "directory": str(root / "joint-records")}
                config_path.write_text(json.dumps(config), encoding="utf-8")
                run(config_path, output_dir=root / name, n_jobs=1)
        self.assertEqual(len(calls), 84)
        self.assertEqual(calls.count(100), 28)
        for metric in ("cycle_time", "processing_time", "waiting_time"):
            relative = Path("allocation_seed_7") / f"sensitivity_analysis_{metric}_avg" / "morris_first_order.json"
            self.assertEqual(json.loads((root / "incremental" / relative).read_text()),
                             json.loads((root / "joint" / relative).read_text()))
        relative = Path("allocation_seed_7") / "sensitivity_analysis_inputs" / "run_avg_2_cases" / "process_kpis_2_cases.parquet"
        pd.testing.assert_frame_equal(pd.read_parquet(root / "incremental" / relative),
                                      pd.read_parquet(root / "joint" / relative))


if __name__ == "__main__":
    unittest.main()
