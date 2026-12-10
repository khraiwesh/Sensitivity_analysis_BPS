import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_jobs
import run_job
from experiment_common import read_json, sha256


class JobTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="exp03_job_test_"))
        self.plan = read_json(Path(__file__).parent / "pilot_sobol.json")
        self.plan.update(methods=["morris", "sobol"], morris_trajectories=2, morris_levels=4)
        self.plan_path = self.root / "plan.json"
        self.registry = self.root / "models.json"
        self.model = {}
        for kind in ("bpmn", "json"):
            path = self.root / ("model." + kind)
            path.write_text("model", encoding="utf-8")
            self.model[kind] = str(path)
            self.model[kind + "_sha256"] = sha256(path)
        self.model["identifier"] = "mock"
        self.registry.write_text(json.dumps({"BPIC_2012": {
            "bpmn": self.model["bpmn"], "json": self.model["json"]
        }}), encoding="utf-8")
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")

    def prepare(self, name="jobs", output="output"):
        with patch.object(prepare_jobs, "load_models", return_value={"BPIC_2012": self.model}):
            return prepare_jobs.prepare(self.plan_path, self.registry, self.root / name, self.root / output)

    def test_four_jobs_counts_and_deterministic_manifests(self):
        first = self.prepare("one")
        second = self.prepare("two")
        self.assertEqual(first, second)
        self.assertEqual(len(first["jobs"]), 4)
        self.assertEqual((self.root / "one" / "jobs.json").read_bytes(),
                         (self.root / "two" / "jobs.json").read_bytes())
        counts = {}
        for entry in first["jobs"]:
            job, _, _ = run_job.load_job(self.root / "one" / "jobs.json", entry["id"])
            counts[(job["method"], job["variant"])] = job["expected_simulations"]
            self.assertEqual(job["parameter_groups"][:5], prepare_jobs.SHARED)
            self.assertEqual(job["calendar_seed"], 100)
            self.assertEqual(job["resource_allocation_seed"], 7)
            self.assertEqual(job["simulation_seed"], 100)
        self.assertEqual(counts, {("morris", "with_gateway"): 14, ("morris", "without_gateway"): 12,
                                  ("sobol", "with_gateway"): 32, ("sobol", "without_gateway"): 28})

    def test_four_dataset_full_templates_generate_all_variants(self):
        registry = {name: {"bpmn": self.model["bpmn"], "json": self.model["json"]}
                    for name in ("ACR", "BPIC_2012", "BPIC_2017", "Sepsis")}
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        for replications, expected in ((1, 12000), (3, 36000)):
            plan_path = Path(__file__).parent / f"full_four_datasets_k{replications}.template.json"
            self.assertEqual(
                set(read_json(plan_path)["datasets"]),
                {"ACR", "BPIC_2012", "BPIC_2017", "Sepsis"},
            )
            with self.subTest(replications=replications), \
                 patch.object(prepare_jobs, "load_models", return_value={key: self.model for key in registry}):
                jobs = self.root / f"four-jobs-{replications}"
                manifest = prepare_jobs.prepare(plan_path, self.registry, jobs, self.root / f"four-output-{replications}")
                rows = [read_json(jobs / item["path"]) for item in manifest["jobs"]]
                self.assertEqual(len(rows), 48)
                self.assertEqual({row["dataset"] for row in rows}, set(registry))
                self.assertEqual(sum(row["expected_simulations"] for row in rows), expected)
                self.assertEqual({(row["method"], row["variant"]) for row in rows},
                                 {("morris", "with_gateway"), ("morris", "without_gateway"),
                                  ("sobol", "with_gateway"), ("sobol", "without_gateway")})

    def test_invalid_plans(self):
        cases = [
            {"sobol_n": 3}, {"morris_levels": 6}, {"replications": 0},
            {"max_workers": 0}, {"completion_diagnostics": False}, {"calendar_seed": -1},
            {"methods": ["other"]}, {"datasets": ["../invalid"]},
            {"configuration_g": {**self.plan["configuration_g"], "trd_f": True}},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                plan = copy.deepcopy(self.plan)
                plan.update(changes)
                with self.assertRaises(ValueError):
                    prepare_jobs.validate_plan(plan)

    def test_output_isolation_and_manifest_integrity(self):
        with self.assertRaises(ValueError):
            prepare_jobs.prepare(self.plan_path, self.registry, self.root / "jobs", self.root / "jobs" / "out")
        manifest = self.prepare()
        entry = manifest["jobs"][0]
        path = self.root / "jobs" / entry["path"]
        path.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            run_job.load_job(self.root / "jobs" / "jobs.json", entry["id"])

    def test_model_changes_rejected(self):
        job = {"dataset": "BPIC_2012", "model": self.model}
        run_job._verify_model(job)
        Path(self.model["bpmn"]).write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            run_job._verify_model(job)

    def test_sobol_hybrid_corruption_rejected(self):
        problem = {"num_vars": 2, "names": ["a", "b"], "groups": ["A", "B"],
                   "bounds": [[0.05, 0.95], [0.05, 0.95]]}
        matrix = [[0.1, 0.2], [0.3, 0.2], [0.1, 0.4], [0.3, 0.4]]
        run_job._validate_sobol(problem, matrix, 4, {"A", "B"})
        matrix[1][1] = 0.5
        with self.assertRaisesRegex(ValueError, "hybrid"):
            run_job._validate_sobol(problem, matrix, 4, {"A", "B"})

    def test_mocked_preflight_and_artifact_rejection(self):
        manifest = self.prepare()
        entry = manifest["jobs"][0]
        job, jhash, mhash = run_job.load_job(self.root / "jobs" / "jobs.json", entry["id"])
        design, samples = {"problem": {}, "samples": []}, {"0": {"x": 1}}

        def fake_command(config, output, workers, log, generate_only):
            self.assertTrue(generate_only)
            allocation = output / "allocation_seed_7"
            (allocation / "samples").mkdir(parents=True)
            (allocation / "sensitivity_analysis_inputs").mkdir()
            for path in (allocation / "samples" / "samples.json",
                         allocation / "sensitivity_analysis_inputs" / "sa_config.json",
                         allocation / "configuration_g_diagnostics.json", allocation / "user_config.json"):
                path.write_text("{}", encoding="utf-8")
            return {"returncode": 0, "wall_seconds": 0.1}

        with patch.object(run_job, "check_package_and_baseline", return_value={"package": "x"}), \
             patch.object(run_job, "check_dependencies", return_value={"python": "x"}), \
             patch.object(run_job, "run_command", side_effect=fake_command), \
             patch.object(run_job, "validate_preflight", return_value=(design, samples)):
            with self.assertRaisesRegex(ValueError, "Workers"):
                run_job.preflight(job, jhash, mhash, 3)
            state = run_job.preflight(job, jhash, mhash, 2)
            self.assertEqual(state["status"], "preflight_passed")
            run_job.verify_preflight(job, jhash, mhash)
            (Path(job["output_dir"]) / "expected_design.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "artifacts changed"):
                run_job.verify_preflight(job, jhash, mhash)

    def test_no_simulation_guard_blocks_execution(self):
        import prosimos.simulation_engine
        if prosimos.simulation_engine.run_simulation.__module__ == "prosimos.simulation_engine":
            self.skipTest("Run this test with the no-simulation guard.")
        with patch.object(run_job, "verify_preflight", return_value={"workers": 2}):
            with self.assertRaisesRegex(RuntimeError, "guard"):
                run_job.simulate({"output_dir": str(self.root)}, "job", "manifest", 2)

    def test_completion_requires_each_sample_and_seed(self):
        job = {"cases": 100, "replications": 2, "expected_configurations": 2, "simulation_seed": 100}
        base = self.root / "simulation_results" / "sim_results_100_cases"
        for replication in (1, 2):
            folder = base / f"run_{replication}"
            folder.mkdir(parents=True)
            records = [{"sample_id": sample, "replication": replication,
                        "simulation_seed": 99 + replication, "requested_cases": 100}
                       for sample in (0, 1)]
            (folder / "completion_chunk_00001.json").write_text(json.dumps(records), encoding="utf-8")
        run_job.validate_completion(job, self.root)
        bad = base / "run_2" / "completion_chunk_00001.json"
        records[1]["simulation_seed"] = 100
        bad.write_text(json.dumps(records), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "identity"):
            run_job.validate_completion(job, self.root)

    def test_simulation_orchestration_with_mocked_subprocess(self):
        job = {"output_dir": str(self.root), "resource_allocation_seed": 7,
               "cases": 100, "replications": 1, "expected_configurations": 1,
               "simulation_seed": 100}
        config = {"setting": 3}
        state = {"workers": 2, "configuration_hashes": {"0": run_job.digest(config)}}

        def fake_engine(*args, **kwargs):
            raise AssertionError("The simulation engine must never be called by this test.")

        fake_engine.__module__ = "prosimos.simulation_engine"

        def fake_command(config_path, output, workers, log, generate_only):
            self.assertFalse(generate_only)
            allocation = output / "allocation_seed_7"
            samples = allocation / "samples"
            samples.mkdir(parents=True)
            (samples / "samples.json").write_text(json.dumps({"0": config}), encoding="utf-8")
            run = allocation / "simulation_results" / "sim_results_100_cases" / "run_1"
            run.mkdir(parents=True)
            (run / "completion_chunk_00001.json").write_text(json.dumps([
                {"sample_id": 0, "replication": 1, "simulation_seed": 100, "requested_cases": 100}
            ]), encoding="utf-8")
            return {"returncode": 0, "wall_seconds": 0.1}

        with patch.object(run_job, "verify_preflight", return_value=state), \
             patch.object(run_job, "_verify_model"), \
             patch.object(run_job, "run_command", side_effect=fake_command), \
             patch("prosimos.simulation_engine.run_simulation", fake_engine):
            result = run_job.simulate(job, "job", "manifest", 2)
        self.assertEqual(result["returncode"], 0)
        self.assertEqual(read_json(self.root / "execution.json")["status"], "finished")


if __name__ == "__main__":
    unittest.main()
