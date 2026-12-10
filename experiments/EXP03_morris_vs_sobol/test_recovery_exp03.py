import contextlib
import io
import json
import math
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from SALib.analyze import sobol as sobol_analyze
from SALib.sample import sobol as sobol_sample
from SALib.sample.morris import sample as morris_sample

import run_job
from experiment_common import read_json, sha256
from src.sensitivity_analysis.sobol_analysis import sobol_analysis
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis
from src.simulation_pipeline.simulation import simulate_samples as simulation
from src.simulation_pipeline.simulation.recovery_records import digest, exclusive_lock, read_record
from run_configuration_g import run as run_backend

METRICS = ("cycle_time", "processing_time", "waiting_time")
START = "2023-01-01T00:00:00+02:00"


def summary(sample):
    return {
        "schema_version": 1, "requested_cases": 100, "generated_cases": 100,
        "cases_reaching_end": 80, "cases_not_reaching_end": 20,
        "kpi_case_counts": {metric: 100 for metric in METRICS},
        "end_event_executions": {"end": 80}, "warnings": [f"warning-{sample}"],
        "loop_warnings": ["loop"], "execution_issues": ["issue"],
        "parallel_branch_completion_verified": False, "residual_tokens_available": False,
        "zero_kpis": {metric: {"total": 3, "reached_end": 2, "not_reached_end": 1,
                               "not_represented": 0} for metric in METRICS},
    }


class Sequential:
    def __init__(self, **kwargs):
        pass

    def __call__(self, tasks):
        return [fn(*args, **kwargs) for fn, args, kwargs in tasks]


class FakeSimulator:
    name = "mock"

    def __init__(self):
        self.calls = []

    def simulate(self, **kwargs):
        data = read_json(kwargs["json_path"])
        sample, seed = data["id"], kwargs["seed"]
        self.calls.append((sample, seed))
        x = data["coordinates"]
        values = (
            20 + 4 * x[0] + 2 * x[1] ** 2 + 3 * x[0] * x[2] + seed / 1000,
            10 + math.sin(17 * x[0] + 3 * x[1]) + x[2] + seed / 1000,
            5 + math.cos(11 * x[1]) + x[0] * x[2] + seed / 1000,
        )
        rows = [{"metric": metric, "count": 100, "min": value, "max": value,
                 "avg": value, "total": 100 * value} for metric, value in zip(METRICS, values)]
        return {"error": None, "process_rows": rows, "task_rows": [], "resource_rows": [],
                "case_rows": [], "completion_summary": summary(sample)}


class RecoveryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="exp03_recovery_test_"))
        self.model = {}
        for kind in ("bpmn", "json"):
            path = self.root / ("model." + kind)
            path.write_text("synthetic model", encoding="utf-8")
            self.model[kind] = str(path)
            self.model[kind + "_sha256"] = sha256(path)

    def fixture(self, groups, name, method="sobol", size=None):
        problem = {"num_vars": groups, "names": [f"x{i}" for i in range(groups)],
                   "groups": [f"g{i}" for i in range(groups)], "bounds": [[0.05, 0.95]] * groups}
        if size is None:
            size = 2 if method == "morris" else 4
        if method == "morris":
            matrix = morris_sample(problem, size, num_levels=4, seed=100)
        else:
            matrix = sobol_sample.sample(problem, size, calc_second_order=False, seed=100)
        samples = {str(i): {"id": i, "coordinates": row.tolist()} for i, row in enumerate(matrix)}
        root = self.root / name
        root.mkdir()
        (root / "preflight.json").write_text("{}", encoding="utf-8")
        (root / "simulation_config.json").write_text("{}", encoding="utf-8")
        job = {"output_dir": str(root), "dataset": "synthetic", "method": method,
               "parameter_groups": ["TRD", "AD", "RC", "AC", "RN"] + (["GW"] if groups == 6 else []),
               "sample_size": size, "sampling_seed": 100, "calendar_seed": 100,
               "resource_allocation_seed": 7, "simulation_seed": 100, "model": self.model,
               "configuration_g": {"trd_f": 0.2},
               "gateway_reference_morris_delta": 0.6 if method == "sobol" else None,
               "morris_levels": 4 if method == "morris" else None, "replications": 1, "cases": 100,
               "expected_configurations": len(samples)}
        state = {"workers": 1, "configuration_hashes": {key: digest(value) for key, value in samples.items()},
                 "expected_design_sha256": digest({"problem": problem, "samples": matrix.tolist()}),
                 "artifacts": {"preflight": "fingerprint"}, "provenance": {"source": "fingerprint"},
                 "environment": {"python": "fixture"}}
        return job, state, problem, matrix, samples

    def command(self, job, problem, samples, simulator, interrupt=False):
        def fake(config_path, output, workers, log, generate_only):
            self.assertFalse(generate_only)
            config = read_json(config_path)
            context = config["recovery_context"]
            common = dict(bpmn_path=self.model["bpmn"], total_cases=100, start_iso=START,
                          simulator=simulator, simulation_seed=100, capture_completion_summary=True)
            if interrupt:
                simulation._recoverable_sample(recovery_context=context, replication=1,
                                               sample_id=0, sample_data=samples["0"], **common)
                return {"returncode": 1, "wall_seconds": 0.1}
            allocation = output / "allocation_seed_7"
            sample_dir = allocation / "samples"
            sample_dir.mkdir(parents=True)
            chunk = sample_dir / f"samples_sobol_00000_{len(samples)-1:05d}.json"
            chunk.write_text(json.dumps(samples), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                simulation.simulate_all_samples(
                    total_cases=100, bpmn_path=self.model["bpmn"], start_iso=START,
                    problem=problem, chunk_files=[chunk], replication_runs=config["replication_runs"],
                    simulator=simulator, simulation_seed=100, completion_diagnostics=True,
                    recovery_context=context, n_jobs=1, disk_format="parquet",
                    base_out_dir=allocation / "simulation_results",
                )
            return {"returncode": 0, "wall_seconds": 0.1}
        return fake

    def run_attempt(self, job, state, problem, samples, simulator, replications, interrupt=False):
        with patch.object(run_job, "verify_preflight", return_value=state), \
             patch.object(run_job, "_assert_real_simulator"), \
             patch.object(run_job, "run_command",
                          side_effect=self.command(job, problem, samples, simulator, interrupt)), \
             patch.object(simulation, "Parallel", Sequential), \
             patch.object(simulation, "delayed", lambda fn: lambda *a, **k: (fn, a, k)), \
             patch.object(simulation, "joblib_tqdm", lambda **kwargs: contextlib.nullcontext()):
            return run_job.simulate_recoverable(job, "job-hash", "manifest-hash", 1, replications)

    def frame(self, execution, name, is_sobol=True):
        allocation = Path(execution["output"]) / "allocation_seed_7"
        target = self.root / name
        with contextlib.redirect_stdout(io.StringIO()):
            simulation.merge_parquet_chunks(is_sobol, [100], allocation / "simulation_results", target)
        return pd.read_parquet(target / "run_avg_100_cases" / "process_kpis_100_cases.parquet")

    def test_sobol_interruption_k1_k3_and_analysis(self):
        negative = False
        for groups in (6, 5):
            with self.subTest(groups=groups):
                job, state, problem, matrix, samples = self.fixture(groups, f"incremental-{groups}")
                fake = FakeSimulator()
                with self.assertRaisesRegex(RuntimeError, "incomplete"):
                    self.run_attempt(job, state, problem, samples, fake, 1, interrupt=True)
                self.assertEqual(len(fake.calls), 1)
                first = self.run_attempt(job, state, problem, samples, fake, 1)
                count = len(samples)
                self.assertEqual((first["reused"], first["newly_executed"]), (1, count - 1))
                extended = self.run_attempt(job, state, problem, samples, fake, 3)
                self.assertEqual((extended["reused"], extended["newly_executed"]), (count, count * 2))
                with self.assertRaisesRegex(ValueError, "reduce"):
                    self.run_attempt(job, state, problem, samples, fake, 1)
                with exclusive_lock(Path(job["output_dir"]) / ".recovery-job.lock"):
                    with self.assertRaisesRegex(RuntimeError, "lock is held"):
                        self.run_attempt(job, state, problem, samples, fake, 3)
                self.assertEqual(len(fake.calls), count * 3)
                self.assertEqual({seed: sum(call[1] == seed for call in fake.calls)
                                  for seed in (100, 101, 102)}, {100: count, 101: count, 102: count})
                record_path = Path(job["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json"
                raw = read_json(record_path)
                payload = read_record(record_path, raw["payload"]["identity"])
                self.assertGreaterEqual(payload["runtime_seconds"], 0)
                self.assertEqual(payload["result"]["completion_summary"], summary(0))

                joint_job, joint_state, _, _, _ = self.fixture(groups, f"joint-{groups}")
                joint_fake = FakeSimulator()
                joint = self.run_attempt(joint_job, joint_state, problem, samples, joint_fake, 3)
                self.assertEqual((joint["reused"], joint["newly_executed"]), (0, count * 3))
                left, right = self.frame(extended, f"average-incremental-{groups}"), self.frame(joint, f"average-joint-{groups}")
                pd.testing.assert_frame_equal(left, right)
                for metric in METRICS:
                    metric_rows = left[left["metric"] == metric].copy()
                    metric_rows["num_cases"] = 100
                    y = metric_rows.sort_values("sample_id")["avg"].to_numpy()
                    self.assertEqual(len(y), count)
                    x = matrix
                    expected = {
                        "cycle_time": 20 + 4 * x[:, 0] + 2 * x[:, 1] ** 2 + 3 * x[:, 0] * x[:, 2] + 0.101,
                        "processing_time": 10 + np.sin(17 * x[:, 0] + 3 * x[:, 1]) + x[:, 2] + 0.101,
                        "waiting_time": 5 + np.cos(11 * x[:, 1]) + x[:, 0] * x[:, 2] + 0.101,
                    }
                    np.testing.assert_allclose(y, expected[metric], rtol=0, atol=1e-12)
                    result, _ = sobol_analysis("avg", metric_rows.sample(frac=1, random_state=8),
                                               problem, False, 100, [100], count)
                    direct = sobol_analyze.analyze(problem, y, calc_second_order=False, seed=100)
                    result = result.set_index("group")
                    for index, group in enumerate(problem["groups"]):
                        self.assertEqual(result.loc[group, "S1"], direct["S1"][index])
                        self.assertEqual(result.loc[group, "ST"], direct["ST"][index])
                    negative = negative or bool((result["S1"] < 0).any())
                    sa = {"problem": problem, "is_sobol": True, "is_groups": True,
                          "cases_list": [100], "calc_second_order": False,
                          "expected_total_samples": count, "seed": 100}
                    with contextlib.redirect_stdout(io.StringIO()):
                        a = run_sensitivity_analysis(metric, "avg", left.assign(num_cases=100),
                                                     sa, self.root / f"a-{groups}-{metric}")
                        b = run_sensitivity_analysis(metric, "avg", right.assign(num_cases=100),
                                                     sa, self.root / f"b-{groups}-{metric}")
                    self.assertEqual(a["sobol_results_first_and_total_order"],
                                     b["sobol_results_first_and_total_order"])
        self.assertTrue(negative, "The fixture must exercise negative finite-sample indices.")

    def test_separation_and_corrupt_record_rejection(self):
        job, state, problem, _, samples = self.fixture(6, "identity")
        fake = FakeSimulator()
        self.run_attempt(job, state, problem, samples, fake, 1)
        path = Path(job["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json"
        record = read_json(path)
        identity = record["payload"]["identity"]
        changes = {
            "dataset": "other", "method": "morris", "parameter_groups": ["TRD"],
            "sample_size": 8, "sampling_seed": 200, "calendar_seed": 200,
            "resource_allocation_seed": 8, "simulation_base_seed": 101,
            "models": {"json_sha256": "different"}, "configuration_g": {"trd_f": 0.4},
            "design_sha256": "different", "provenance": {"source": "different"},
            "environment": {"python": "different"}, "sample_id": 1,
            "replication": 2, "simulation_seed": 101, "requested_cases": 99,
            "configuration_sha256": "different",
        }
        for key, changed in changes.items():
            with self.subTest(key=key):
                incompatible = {**identity, key: changed}
                with self.assertRaisesRegex(ValueError, "incompatible"):
                    read_record(path, incompatible)
        record["payload"]["identity"]["method"] = "morris"
        record["sha256"] = digest(record["payload"])
        path.write_text(json.dumps(record), encoding="utf-8")
        recovered = self.run_attempt(job, state, problem, samples, fake, 1)
        self.assertEqual((recovered["reused"], recovered["newly_executed"], recovered["invalidated"]),
                         (len(samples) - 1, 1, 1))
        self.assertIn("incompatible", recovered["invalidation_reasons"][0]["invalidated"])
        record = read_json(path)
        record["payload"]["result"]["process_rows"][0]["avg"] += 1
        path.write_text(json.dumps(record), encoding="utf-8")
        recovered = self.run_attempt(job, state, problem, samples, fake, 1)
        self.assertEqual((recovered["reused"], recovered["newly_executed"], recovered["invalidated"]),
                         (len(samples) - 1, 1, 1))
        self.assertIn("integrity", recovered["invalidation_reasons"][0]["invalidated"])
        self.assertEqual(len(list((path.parent / "invalid").glob("*.reason.json"))), 2)

    def test_constant_sobol_outputs_are_undefined_not_zero(self):
        job, _, problem, _, samples = self.fixture(5, "constant")
        rows = pd.DataFrame([{"sample_id": i, "num_cases": 100, "metric": metric,
                              "min": 1.0, "max": 1.0, "avg": 1.0, "total": 100.0}
                             for i in range(len(samples)) for metric in METRICS])
        config = {"problem": problem, "is_sobol": True, "is_groups": True, "cases_list": [100],
                  "calc_second_order": False, "expected_total_samples": len(samples), "seed": 100}
        with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            for metric in METRICS:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = run_sensitivity_analysis(metric, "avg", rows, config,
                                                      self.root / f"constant-{metric}")
                self.assertTrue(all(item["S1"] is None and item["ST"] is None
                                    for item in result["sobol_results_first_and_total_order"]))

    def test_morris_and_sobol_variants_have_distinct_identities(self):
        contexts = []
        for method in ("morris", "sobol"):
            for groups in (5, 6):
                job, state, _, _, _ = self.fixture(groups, f"{method}-{groups}", method)
                contexts.append(run_job.recovery_context(job, state, "job-hash", "manifest-hash", "events")["identity"])
        self.assertEqual(len({digest(context) for context in contexts}), 4)

    def test_morris_both_variants_incremental_replications(self):
        for groups in (6, 5):
            with self.subTest(groups=groups):
                job, state, problem, matrix, samples = self.fixture(groups, f"morris-incremental-{groups}", "morris")
                fake = FakeSimulator()
                first = self.run_attempt(job, state, problem, samples, fake, 1)
                self.assertEqual((first["reused"], first["newly_executed"]), (0, len(samples)))
                extended = self.run_attempt(job, state, problem, samples, fake, 3)
                self.assertEqual((extended["reused"], extended["newly_executed"]),
                                 (len(samples), 2 * len(samples)))
                joint_job, joint_state, _, _, _ = self.fixture(groups, f"morris-joint-{groups}", "morris")
                joint = self.run_attempt(joint_job, joint_state, problem, samples, FakeSimulator(), 3)
                left = self.frame(extended, f"morris-average-a-{groups}", False)
                right = self.frame(joint, f"morris-average-b-{groups}", False)
                pd.testing.assert_frame_equal(left, right)
                config = {"problem": problem, "is_sobol": False, "is_groups": True,
                          "cases_list": [100], "expected_total_samples": len(samples),
                          "samples": matrix.tolist(), "num_levels": 4, "seed": 100, "conf_level": 0.95}
                for metric in METRICS:
                    with contextlib.redirect_stdout(io.StringIO()):
                        a = run_sensitivity_analysis(metric, "avg", left.assign(num_cases=100),
                                                     config, self.root / f"morris-a-{groups}-{metric}")
                        b = run_sensitivity_analysis(metric, "avg", right.assign(num_cases=100),
                                                     config, self.root / f"morris-b-{groups}-{metric}")
                    self.assertEqual(a["morris_results_first_order"], b["morris_results_first_order"])

    def test_nonfinite_kpi_cannot_be_recorded(self):
        job, state, problem, _, samples = self.fixture(5, "invalid-kpi")
        fake = FakeSimulator()
        original = fake.simulate
        def invalid(**kwargs):
            result = original(**kwargs)
            result["process_rows"][0]["avg"] = float("nan")
            return result
        fake.simulate = invalid
        with self.assertRaisesRegex(ValueError, "Invalid cycle_time avg"):
            self.run_attempt(job, state, problem, samples, fake, 1)
        self.assertFalse((Path(job["output_dir"]) / "recovery_records" /
                          "replication_1" / "sample_0.json").exists())

    def test_sobol_complete_mocked_backend_pipeline(self):
        package = run_job.PACKAGE
        bpmn = package / "examples" / "minimal_process" / "minimal_process.bpmn"
        model = package / "examples" / "minimal_process" / "minimal_process.json"
        models = {"bpmn": str(bpmn), "json": str(model), "bpmn_sha256": sha256(bpmn),
                  "json_sha256": sha256(model)}
        config = read_json(package / "configs" / "quick_smoke.json")
        calls = []

        class FakePipelineSimulator:
            name = "mock"

            def simulate(self, **kwargs):
                data = read_json(kwargs["json_path"])
                calls.append(kwargs["seed"])
                value = 1.0 + int(digest(data)[:8], 16) / 2**32 + kwargs["seed"] / 1000
                rows = [{"metric": metric, "count": 2, "min": value, "max": value,
                         "avg": value, "total": 2 * value} for metric in METRICS]
                diag = summary(0)
                diag.update(requested_cases=2, generated_cases=2, cases_reaching_end=2,
                            cases_not_reaching_end=0, kpi_case_counts={metric: 2 for metric in METRICS},
                            end_event_executions={"end": 2},
                            zero_kpis={metric: {"total": 0, "reached_end": 0,
                                                "not_reached_end": 0, "not_represented": 0}
                                       for metric in METRICS})
                return {"error": None, "process_rows": rows, "task_rows": [], "resource_rows": [],
                        "case_rows": [], "completion_summary": diag}

        for groups in (6, 5):
            with self.subTest(groups=groups):
                root = self.root / f"pipeline-{groups}"
                root.mkdir()
                selected = ["TRD", "AD", "RC", "AC", "RN"] + (["GW"] if groups == 6 else [])
                config.pop("expected_sampling_design_path", None)
                config.update(bpmn_path=str(bpmn), json_path=str(model), method="sobol",
                              parameter_groups=selected, n_samples=4, calc_second_order=False,
                              gateway_reference_morris_delta=0.6, calendar_seed=100,
                              cases_list=[2], completion_diagnostics=True)
                config_path = root / "input.json"
                config_path.write_text(json.dumps(config), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    run_backend(config_path, generate_only=True, output_dir=root / "pre", n_jobs=1)
                allocation = root / "pre" / "allocation_seed_7"
                design = read_json(allocation / "sensitivity_analysis_inputs" / "sampling_design.json")
                design_path = root / "design.json"
                design_path.write_text(json.dumps(design), encoding="utf-8")
                samples = run_job.load_samples(allocation)
                config["expected_sampling_design_path"] = str(design_path)
                job = {"output_dir": str(root), "dataset": "minimal_process", "method": "sobol",
                       "parameter_groups": selected, "sample_size": 4, "sampling_seed": 100,
                       "calendar_seed": 100, "resource_allocation_seed": 7, "simulation_seed": 100,
                       "model": models, "configuration_g": config["configuration_g"],
                       "gateway_reference_morris_delta": 0.6, "morris_levels": None,
                       "replications": 1, "cases": 2, "expected_configurations": len(samples)}
                state = {"workers": 1, "configuration_hashes": {key: digest(value) for key, value in samples.items()},
                         "expected_design_sha256": sha256(design_path), "artifacts": {"pre": "fixture"},
                         "provenance": {"source": "fixture"}, "environment": {"python": "fixture"}}
                (root / "preflight.json").write_text("{}", encoding="utf-8")
                (root / "simulation_config.json").write_text(json.dumps(config), encoding="utf-8")

                def backend_command(path, output, workers, log, generate_only):
                    self.assertFalse(generate_only)
                    with contextlib.redirect_stdout(io.StringIO()):
                        run_backend(path, output_dir=output, n_jobs=workers)
                    return {"returncode": 0, "wall_seconds": 0.1}

                with patch.object(run_job, "verify_preflight", return_value=state), \
                     patch.object(run_job, "_assert_real_simulator"), \
                     patch.object(run_job, "run_command", side_effect=backend_command), \
                     patch.object(simulation, "ProsimosSimulator", return_value=FakePipelineSimulator()), \
                     patch.object(simulation, "Parallel", Sequential), \
                     patch.object(simulation, "delayed", lambda fn: lambda *a, **k: (fn, a, k)), \
                     patch.object(simulation, "joblib_tqdm", lambda **kwargs: contextlib.nullcontext()):
                    initial = run_job.simulate_recoverable(job, "j", "m", 1, 1)
                    extension = run_job.simulate_recoverable(job, "j", "m", 1, 3)
                    joint_root = self.root / f"pipeline-joint-{groups}"
                    joint_root.mkdir()
                    (joint_root / "preflight.json").write_text("{}", encoding="utf-8")
                    (joint_root / "simulation_config.json").write_text(json.dumps(config), encoding="utf-8")
                    joint = run_job.simulate_recoverable({**job, "output_dir": str(joint_root)}, "j", "m", 1, 3)
                count = len(samples)
                self.assertEqual((initial["newly_executed"], extension["reused"], extension["newly_executed"],
                                  joint["newly_executed"]), (count, count, 2 * count, 3 * count))
                for metric in METRICS:
                    rel = Path("allocation_seed_7") / f"sensitivity_analysis_{metric}_avg" / "sobol_first_and_total_order.json"
                    self.assertEqual(read_json(Path(extension["output"]) / rel), read_json(Path(joint["output"]) / rel))
                rel = Path("allocation_seed_7") / "sensitivity_analysis_inputs" / "run_avg_2_cases" / "process_kpis_2_cases.parquet"
                pd.testing.assert_frame_equal(pd.read_parquet(Path(extension["output"]) / rel),
                                              pd.read_parquet(Path(joint["output"]) / rel))


if __name__ == "__main__":
    unittest.main()
