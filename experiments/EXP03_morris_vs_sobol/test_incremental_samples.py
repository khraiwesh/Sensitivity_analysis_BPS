import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import prepare_extension
import run_job
import test_recovery_exp03 as fixtures
from experiment_common import read_json, sha256
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis
from src.sensitivity_analysis.sobol_analysis import sobol_analysis
from src.sensitivity_analysis.morris_analysis import morris_analysis
from src.simulation_pipeline.simulation.recovery_records import digest
from run_configuration_g import run as run_backend


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.RecoveryWorkflowTests(methodName="runTest")
        self.fx.setUp()
        self.root = self.fx.root

    def job(self, groups, name, method, size):
        job, state, problem, matrix, samples = self.fx.fixture(groups, name, method, size)
        root = Path(job["output_dir"])
        (root / "expected_design.json").write_text(
            json.dumps({"problem": problem, "samples": matrix.tolist()}), encoding="utf-8"
        )
        directory = root / "preflight" / "allocation_seed_7" / "samples"
        directory.mkdir(parents=True)
        (directory / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
        allocation = directory.parent
        (allocation / "sensitivity_analysis_inputs").mkdir()
        for path in (allocation / "user_config.json", allocation / "configuration_g_diagnostics.json",
                     allocation / "sensitivity_analysis_inputs" / "sa_config.json"):
            path.write_text("{}", encoding="utf-8")
        return job, state, problem, matrix, samples

    def prepare(self, source, target):
        sj, ss, _, _, _ = source
        tj, ts, _, _, _ = target
        for name in ("source", "target"):
            path = self.root / f"{name}-manifest.json"
            job_path = self.root / f"{name}-job.json"
            if not path.exists():
                job_path.write_text("{}", encoding="utf-8")
                path.write_text(json.dumps({"jobs": [{"id": name, "path": job_path.name}]}), encoding="utf-8")
        def fake_load(path, job_id):
            return (sj, "job-hash", "manifest-hash") if job_id == "source" else (tj, "job-hash", "manifest-hash")
        def fake_verify(job, job_hash, manifest_hash):
            return ss if job["output_dir"] == sj["output_dir"] else ts
        with patch.object(prepare_extension, "load_job", side_effect=fake_load), \
             patch.object(prepare_extension, "verify_preflight", side_effect=fake_verify):
            return prepare_extension.prepare(self.root / "source-manifest.json", "source",
                                             self.root / "target-manifest.json", "target")

    def analyze(self, method, problem, matrix, frame, name):
        config = {"problem": problem, "is_sobol": method == "sobol", "is_groups": True,
                  "cases_list": [100], "expected_total_samples": len(matrix), "seed": 100}
        if method == "sobol":
            config["calc_second_order"] = False
            field = "sobol_results_first_and_total_order"
        else:
            config.update(samples=matrix.tolist(), num_levels=4, conf_level=0.95)
            field = "morris_results_first_order"
        out = {}
        for metric in fixtures.METRICS:
            with contextlib.redirect_stdout(io.StringIO()):
                result = run_sensitivity_analysis(metric, "avg", frame.assign(num_cases=100),
                                                  config, self.root / f"{name}-{metric}")
            out[metric] = result[field]
        return out

    def test_extensions_match_uninterrupted_both_methods_and_variants(self):
        for method, small, large in (("sobol", 4, 8), ("morris", 2, 4)):
            for groups in (6, 5):
                with self.subTest(method=method, groups=groups):
                    tag = f"{method}-{groups}"
                    source = self.job(groups, tag + "-source", method, small)
                    target = self.job(groups, tag + "-target", method, large)
                    sj, ss, sp, _, sdata = source
                    tj, ts, tp, tm, tdata = target
                    fake = fixtures.FakeSimulator()
                    self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
                    source_files = sorted((Path(sj["output_dir"]) / "recovery_records" / "replication_1").glob("sample_*.json"))
                    before = {path: sha256(path) for path in source_files}
                    report = self.prepare(source, target)
                    self.assertEqual(report["referenced_records"], len(sdata))
                    reference = read_json(Path(tj["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json")
                    self.assertEqual(reference["schema_version"], 2)
                    self.assertEqual(reference["payload"]["source_record_sha256"], before[source_files[0]])
                    self.assertEqual(before, {path: sha256(path) for path in source_files})
                    result = self.fx.run_attempt(tj, ts, tp, tdata, fake, 1)
                    self.assertEqual((result["reused"], result["newly_executed"]),
                                     (len(sdata), len(tdata) - len(sdata)))
                    self.assertEqual(len(fake.calls), len(tdata))
                    joint = self.job(groups, tag + "-joint", method, large)
                    jj, js, jp, _, jdata = joint
                    joint_result = self.fx.run_attempt(jj, js, jp, jdata, fixtures.FakeSimulator(), 1)
                    left = self.fx.frame(result, tag + "-average", method == "sobol")
                    right = self.fx.frame(joint_result, tag + "-joint-average", method == "sobol")
                    pd.testing.assert_frame_equal(left, right)
                    self.assertEqual(self.analyze(method, tp, tm, left, tag + "-a"),
                                     self.analyze(method, tp, tm, right, tag + "-b"))
                    self.assertEqual(before, {path: sha256(path) for path in source_files})

    def test_combined_extension_recovers_interrupted_new_sample(self):
        for groups in (6, 5):
            with self.subTest(groups=groups):
                source = self.job(groups, f"combined-{groups}-source", "sobol", 4)
                target = self.job(groups, f"combined-{groups}-target", "sobol", 8)
                sj, ss, sp, _, sdata = source
                tj, ts, tp, tm, tdata = target
                fake = fixtures.FakeSimulator()
                self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
                self.prepare(source, target)
                def interrupt(config_path, output, workers, log, generate_only):
                    context = read_json(config_path)["recovery_context"]
                    sample = len(sdata)
                    fixtures.simulation._recoverable_sample(
                        recovery_context=context, replication=1, sample_id=sample,
                        sample_data=tdata[str(sample)], bpmn_path=self.fx.model["bpmn"],
                        total_cases=100, start_iso=fixtures.START, simulator=fake,
                        simulation_seed=100, capture_completion_summary=True,
                    )
                    return {"returncode": 1, "wall_seconds": 0.1}
                with patch.object(run_job, "verify_preflight", return_value=ts), \
                     patch.object(run_job, "_assert_real_simulator"), \
                     patch.object(run_job, "run_command", side_effect=interrupt):
                    with self.assertRaisesRegex(RuntimeError, "incomplete"):
                        run_job.simulate_recoverable(tj, "job-hash", "manifest-hash", 1, 3)
                result = self.fx.run_attempt(tj, ts, tp, tdata, fake, 3)
                self.assertEqual((result["reused"], result["newly_executed"]),
                                 (len(sdata) + 1, len(tdata) * 3 - len(sdata) - 1))
                self.assertEqual(len(fake.calls), len(tdata) * 3)
                for sample in range(len(sdata)):
                    self.assertEqual(fake.calls.count((sample, 100)), 1)
                joint = self.job(groups, f"combined-{groups}-joint", "sobol", 8)
                jj, js, jp, _, jdata = joint
                joint_result = self.fx.run_attempt(jj, js, jp, jdata, fixtures.FakeSimulator(), 3)
                left = self.fx.frame(result, f"combined-{groups}-avg")
                right = self.fx.frame(joint_result, f"combined-{groups}-joint-avg")
                pd.testing.assert_frame_equal(left, right)
                self.assertEqual(self.analyze("sobol", tp, tm, left, f"combined-{groups}-a"),
                                 self.analyze("sobol", tp, tm, right, f"combined-{groups}-b"))

    def test_chained_extensions_preserve_provenance(self):
        source = self.job(5, "chain-source", "sobol", 4)
        middle = self.job(5, "chain-middle", "sobol", 8)
        final = self.job(5, "chain-final", "sobol", 16)
        sj, ss, sp, _, sdata = source
        mj, ms, mp, _, mdata = middle
        fj, fs, fp, _, fdata = final
        fake = fixtures.FakeSimulator()
        self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
        self.prepare(source, middle)
        self.fx.run_attempt(mj, ms, mp, mdata, fake, 1)
        self.prepare(middle, final)
        result = self.fx.run_attempt(fj, fs, fp, fdata, fake, 1)
        self.assertEqual((result["reused"], result["newly_executed"]), (len(mdata), len(fdata) - len(mdata)))
        self.assertEqual(len(fake.calls), len(fdata))
        for job in (mj, fj):
            record = read_json(Path(job["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json")
            self.assertEqual(record["status"], "referenced")

    def test_incompatible_inputs_and_corrupted_or_missing_records_rejected(self):
        source = self.job(5, "invalid-source", "sobol", 4)
        sj, ss, sp, _, sdata = source
        self.fx.run_attempt(sj, ss, sp, sdata, fixtures.FakeSimulator(), 1)
        cases = {
            "method": ("job", "method", "morris"),
            "groups": ("job", "parameter_groups", ["TRD"]),
            "model": ("job", "model", {"json_sha256": "changed"}),
            "simulation_seed": ("job", "simulation_seed", 101),
            "cases": ("job", "cases", 99),
            "calendar_seed": ("job", "calendar_seed", 101),
            "resource_seed": ("job", "resource_allocation_seed", 8),
            "transformations": ("job", "configuration_g", {"trd_f": 0.4}),
            "environment": ("state", "environment", {"python": "other"}),
            "provenance": ("state", "provenance", {"source": "other"}),
            "workers": ("state", "workers", 2),
        }
        for name, (place, key, value) in cases.items():
            with self.subTest(name=name):
                target = list(self.job(5, f"invalid-{name}", "sobol", 8))
                target[0 if place == "job" else 1][key] = value
                with self.assertRaises(ValueError):
                    self.prepare(source, target)
                self.assertFalse((Path(target[0]["output_dir"]) / "extension_ledger.json").exists())
        for name in ("prefix", "ordering", "configuration"):
            target = self.job(5, f"invalid-{name}", "sobol", 8)
            root = Path(target[0]["output_dir"])
            if name in ("prefix", "ordering"):
                path = root / "expected_design.json"
                design = read_json(path)
                if name == "prefix":
                    design["samples"][0][0] += 0.001
                else:
                    design["samples"][0], design["samples"][1] = design["samples"][1], design["samples"][0]
                path.write_text(json.dumps(design), encoding="utf-8")
            else:
                path = root / "preflight" / "allocation_seed_7" / "samples" / "samples.json"
                data = read_json(path)
                data["0"]["coordinates"][0] += 0.1
                path.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.prepare(source, target)
        corrupted = Path(sj["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json"
        raw = read_json(corrupted)
        changed_start = copy.deepcopy(raw)
        changed_start["payload"]["identity"]["starting_at"] = "different"
        changed_start["sha256"] = digest(changed_start["payload"])
        corrupted.write_text(json.dumps(changed_start), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "incompatible"):
            self.prepare(source, self.job(5, "invalid-start", "sobol", 8))
        corrupted.write_text(json.dumps(raw), encoding="utf-8")
        raw["payload"]["result"]["process_rows"][0]["avg"] += 1
        corrupted.write_text(json.dumps(raw), encoding="utf-8")
        target = self.job(5, "invalid-corrupt", "sobol", 8)
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.prepare(source, target)
        missing = self.job(5, "invalid-missing-source", "sobol", 4)
        (Path(missing[0]["output_dir"]) / "execution.json").write_text(
            json.dumps({"individual_recovery": True, "status": "finished", "replications": 1}), encoding="utf-8"
        )
        with self.assertRaises(FileNotFoundError):
            self.prepare(missing, self.job(5, "invalid-missing-target", "sobol", 8))

    def test_interrupted_preparation_can_resume_without_relabeling(self):
        source = self.job(5, "prepare-interrupted-source", "sobol", 4)
        target = self.job(5, "prepare-interrupted-target", "sobol", 8)
        sj, ss, sp, _, sdata = source
        tj, ts, tp, _, tdata = target
        fake = fixtures.FakeSimulator()
        self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
        original = prepare_extension.write_reference
        calls = []
        def interrupted(*args, **kwargs):
            if calls:
                raise RuntimeError("mock preparation interruption")
            calls.append(1)
            return original(*args, **kwargs)
        with patch.object(prepare_extension, "write_reference", side_effect=interrupted):
            with self.assertRaisesRegex(RuntimeError, "interruption"):
                self.prepare(source, target)
        with self.assertRaisesRegex(ValueError, "preparation is incomplete"):
            self.fx.run_attempt(tj, ts, tp, tdata, fake, 1)
        result = self.prepare(source, target)
        self.assertEqual(result["referenced_records"], len(sdata))
        execution = self.fx.run_attempt(tj, ts, tp, tdata, fake, 1)
        self.assertEqual((execution["reused"], execution["newly_executed"]),
                         (len(sdata), len(tdata) - len(sdata)))

    def test_changed_source_after_preparation_is_rejected_and_reported(self):
        source = self.job(5, "changed-source", "sobol", 4)
        target = self.job(5, "changed-target", "sobol", 8)
        sj, ss, sp, _, sdata = source
        tj, ts, tp, _, tdata = target
        fake = fixtures.FakeSimulator()
        self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
        self.prepare(source, target)
        path = Path(sj["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json"
        raw = read_json(path)
        raw["payload"]["result"]["process_rows"][0]["avg"] += 1
        path.write_text(json.dumps(raw), encoding="utf-8")
        changed_hash = sha256(path)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.fx.run_attempt(tj, ts, tp, tdata, fake, 1)
        self.assertEqual(len(fake.calls), len(sdata))
        self.assertEqual(sha256(path), changed_hash)

    def test_incomplete_design_cannot_be_analyzed(self):
        _, _, problem, matrix, _ = self.job(5, "incomplete-analysis", "sobol", 8)
        frame = pd.DataFrame({"sample_id": list(range(len(matrix) - 1)),
                              "num_cases": 100, "avg": list(range(len(matrix) - 1))})
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            sobol_analysis("avg", frame, problem, False, 100, [100], len(matrix))
        _, _, problem, matrix, _ = self.job(5, "incomplete-morris", "morris", 4)
        frame = pd.DataFrame({"sample_id": list(range(len(matrix) - 1)),
                              "num_cases": 100, "avg": list(range(len(matrix) - 1))})
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            morris_analysis("avg", frame, problem, matrix, 0.95, 4, 100, [100], len(matrix))

    def test_modified_extension_ledger_is_rejected_before_execution(self):
        source = self.job(5, "ledger-source", "sobol", 4)
        target = self.job(5, "ledger-target", "sobol", 8)
        sj, ss, sp, _, sdata = source
        tj, ts, tp, _, tdata = target
        fake = fixtures.FakeSimulator()
        self.fx.run_attempt(sj, ss, sp, sdata, fake, 1)
        self.prepare(source, target)
        ledger_path = Path(tj["output_dir"]) / "extension_ledger.json"
        ledger = read_json(ledger_path)
        ledger["source_samples"] -= 1
        ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ledger changed"):
            self.fx.run_attempt(tj, ts, tp, tdata, fake, 1)
        self.assertEqual(len(fake.calls), len(sdata))

    def test_projection_metadata_requires_prefix(self):
        problem = {"num_vars": 1, "names": ["x"], "groups": ["g"], "bounds": [[0.05, 0.95]],
                   "gateway_projection": {"source_sample_ids": [0, 2], "gateway_steps": [[0, 1]],
                                          "source_trajectory_size": 7}}
        source = {"problem": problem, "samples": [[0.1], [0.2]]}
        target = copy.deepcopy(source)
        target["problem"]["gateway_projection"]["source_sample_ids"].extend([3, 5])
        target["problem"]["gateway_projection"]["gateway_steps"].append([3, 4])
        target["samples"].extend([[0.3], [0.4]])
        prepare_extension._check_design_prefix(source, target)
        target["problem"]["gateway_projection"]["source_sample_ids"][0] = 9
        with self.assertRaisesRegex(ValueError, "projection"):
            prepare_extension._check_design_prefix(source, target)

    def test_real_preflights_and_mocked_complete_backend_extension(self):
        package = run_job.PACKAGE
        bpmn = package / "examples" / "minimal_process" / "minimal_process.bpmn"
        model = package / "examples" / "minimal_process" / "minimal_process.json"
        model_info = {"bpmn": str(bpmn), "json": str(model), "bpmn_sha256": sha256(bpmn),
                      "json_sha256": sha256(model)}
        config = read_json(package / "configs" / "quick_smoke.json")
        manifests = []
        job_id = "minimal_sobol_s100_without_gateway"
        for size in (4, 8):
            root = self.root / f"real-job-{size}"
            jobs = self.root / f"real-manifest-{size}"
            jobs.mkdir()
            job = {
                "schema_version": 1, "id": job_id, "dataset": "minimal", "method": "sobol",
                "variant": "without_gateway", "parameter_groups": ["TRD", "AD", "RC", "AC", "RN"],
                "sampling_seed": 100, "calendar_seed": 100, "resource_allocation_seed": 7,
                "simulation_seed": 100, "cases": 2, "replications": 1, "max_workers": 1,
                "completion_diagnostics": True, "kpis": list(fixtures.METRICS),
                "configuration_g": config["configuration_g"], "sample_size": size,
                "morris_levels": None, "gateway_reference_morris_delta": 0.6,
                "expected_configurations": size * 7, "expected_simulations": size * 7,
                "model": model_info, "output_dir": str(root),
            }
            job_path = jobs / "job.json"
            job_path.write_text(json.dumps(job), encoding="utf-8")
            manifest = jobs / "jobs.json"
            manifest.write_text(json.dumps({"schema_version": 1, "jobs": [
                {"id": job_id, "path": "job.json", "sha256": sha256(job_path)}
            ]}), encoding="utf-8")
            manifests.append(manifest)

        calls = []
        class FakeSimulator:
            name = "mock"
            def simulate(self, **kwargs):
                data = read_json(kwargs["json_path"])
                calls.append(kwargs["seed"])
                value = 1 + int(digest(data)[:8], 16) / 2**32 + kwargs["seed"] / 1000
                rows = [{"metric": metric, "count": 2, "min": value, "max": value,
                         "avg": value, "total": 2 * value} for metric in fixtures.METRICS]
                diag = fixtures.summary(0)
                diag.update(requested_cases=2, generated_cases=2, cases_reaching_end=2,
                            cases_not_reaching_end=0, kpi_case_counts={metric: 2 for metric in fixtures.METRICS},
                            end_event_executions={"end": 2},
                            zero_kpis={metric: {"total": 0, "reached_end": 0,
                                                "not_reached_end": 0, "not_represented": 0}
                                       for metric in fixtures.METRICS})
                return {"error": None, "process_rows": rows, "task_rows": [], "resource_rows": [],
                        "case_rows": [], "completion_summary": diag}

        actual_command = run_job.run_command
        def backend_command(path, output, workers, log, generate_only):
            if generate_only:
                return actual_command(path, output, workers, log, True)
            with contextlib.redirect_stdout(io.StringIO()):
                run_backend(path, output_dir=output, n_jobs=workers)
            return {"returncode": 0, "wall_seconds": 0.1}

        with patch.object(run_job, "check_package_and_baseline", return_value={"source": "fixture"}), \
             patch.object(run_job, "check_dependencies", return_value={"environment": "fixture"}), \
             patch.object(run_job, "_assert_real_simulator"), \
             patch.object(run_job, "run_command", side_effect=backend_command), \
             patch.object(fixtures.simulation, "ProsimosSimulator", return_value=FakeSimulator()), \
             patch.object(fixtures.simulation, "Parallel", fixtures.Sequential), \
             patch.object(fixtures.simulation, "delayed", lambda fn: lambda *a, **k: (fn, a, k)), \
             patch.object(fixtures.simulation, "joblib_tqdm", lambda **kwargs: contextlib.nullcontext()):
            source, sh, smh = run_job.load_job(manifests[0], job_id)
            target, th, tmh = run_job.load_job(manifests[1], job_id)
            run_job.preflight(source, sh, smh, 1)
            run_job.preflight(target, th, tmh, 1)
            initial = run_job.simulate_recoverable(source, sh, smh, 1, 1)
            prepared = prepare_extension.prepare(manifests[0], job_id, manifests[1], job_id)
            result = run_job.simulate_recoverable(target, th, tmh, 1, 1)
            joint_config = read_json(Path(target["output_dir"]) / "simulation_config.json")
            joint_path = self.root / "real-joint-config.json"
            joint_path.write_text(json.dumps(joint_config), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                run_backend(joint_path, output_dir=self.root / "real-joint-output", n_jobs=1)
        self.assertEqual((initial["newly_executed"], prepared["referenced_records"],
                          result["reused"], result["newly_executed"]), (28, 28, 28, 28))
        self.assertEqual(len(calls), 112)
        for metric in fixtures.METRICS:
            relative = Path("allocation_seed_7") / f"sensitivity_analysis_{metric}_avg" / "sobol_first_and_total_order.json"
            self.assertEqual(read_json(Path(result["output"]) / relative),
                             read_json(self.root / "real-joint-output" / relative))


if __name__ == "__main__":
    unittest.main()
