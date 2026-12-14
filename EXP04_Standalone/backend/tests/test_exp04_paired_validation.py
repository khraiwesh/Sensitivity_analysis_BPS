import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch


PACKAGE_ROOT = Path(__file__).resolve().parents[2]
EXP03_LOCK_FIXTURE = (
    PACKAGE_ROOT / "backend/tests/fixtures/exp03_requirements-lock_9ec6516.txt"
)
sys.path.insert(0, str(PACKAGE_ROOT / "scripts"))
import exp04_paired_validation as paired


class PairedValidationPreparationTests(unittest.TestCase):
    def setUp(self):
        cwd = Path.cwd().resolve()
        base = (
            PACKAGE_ROOT.parent
            if cwd == PACKAGE_ROOT or PACKAGE_ROOT in cwd.parents
            else cwd
        )
        self.output = base / "_exp04_paired_validation_test_output"
        if self.output.exists():
            raise AssertionError(f"Refusing to overwrite test output: {self.output}")

    def tearDown(self):
        if self.output.exists():
            shutil.rmtree(self.output)

    def test_deterministic_configs_and_shared_byte_inputs(self):
        manifest = paired.prepare_configurations(
            PACKAGE_ROOT,
            self.output,
            dataset="ACR",
            cases=3,
            simulation_seed=100,
            sampling_seed=100,
            calendar_seed=100,
        )
        self.assertFalse(manifest["simulations_executed"])
        self.assertEqual(manifest["dataset_count"], 1)
        self.assertEqual(manifest["configuration_names"], [
            "baseline", "TRD", "AD", "RC", "AC", "GW", "RN"
        ])
        self.assertEqual(manifest["pair_count"], 7)
        self.assertEqual(manifest["expected_simulation_invocations"], 14)
        self.assertEqual(manifest["requested_case_executions"], 42)

        model_hashes = {case["model_sha256"] for case in manifest["cases"]}
        self.assertEqual(model_hashes, {manifest["model_bpmn_sha256"]})
        baseline = next(case for case in manifest["cases"] if case["case_name"] == "baseline")
        self.assertEqual(
            hashlib.sha256(Path(baseline["configuration_path"]).read_bytes()).hexdigest(),
            manifest["source_configuration_sha256"],
        )
        self.assertTrue(manifest["multi_positive_gateway_id"])
        gateway_case = next(case for case in manifest["cases"] if case["case_name"] == "GW")
        gateway_config = json.loads(Path(gateway_case["configuration_path"]).read_text(encoding="utf-8"))
        baseline_config = json.loads(Path(baseline["configuration_path"]).read_text(encoding="utf-8"))
        self.assertEqual(
            paired._positive_multi_branch_gateway(gateway_config, baseline_config),
            manifest["multi_positive_gateway_id"],
        )
        for case in manifest["cases"]:
            self.assertEqual(
                hashlib.sha256(Path(case["configuration_path"]).read_bytes()).hexdigest(),
                case["configuration_sha256"],
            )
            self.assertEqual(
                hashlib.sha256(Path(case["model_path"]).read_bytes()).hexdigest(),
                case["model_sha256"],
            )
        self._run_standalone_worker_preflight(baseline, manifest)
        self._exercise_sample_wrappers_without_simulation(baseline, manifest)

    def _exercise_sample_wrappers_without_simulation(self, case, manifest):
        from src.simulation_pipeline.simulation.prosimos_simulator import (
            ProsimosSimulator, _write_diagnostics,
        )

        fake = {
            "process_rows": [], "task_rows": [], "resource_rows": [],
            "case_rows": [], "error": None, "completion_summary": {},
        }
        def fake_simulate(*args, **kwargs):
            directory = Path(kwargs["diagnostics_dir"])
            rows = [{
                "case_id": index, "cycle_time_s": 10.0,
                "processing_time_s": 4.0, "waiting_time_s": 6.0,
            } for index in range(manifest["requested_cases"])]
            summary = {"files": _write_diagnostics(directory, rows, [])}
            summary_path = directory / "diagnostics_summary.json"
            summary_path.write_text(json.dumps(summary), encoding="utf-8")
            return {
                **fake,
                "diagnostic_manifest": {
                    "summary": summary,
                    "summary_sha256": paired.sha256_file(summary_path),
                },
            }

        for side in ("exp03", "exp04"):
            result_path = self.output / f"mocked_{side}.json"
            args = [
                "--backend-root", str(PACKAGE_ROOT / "backend"),
                "--adapter", side, "--execute-approved",
                "--model", case["model_path"],
                "--configuration", case["configuration_path"],
                "--cases", str(manifest["requested_cases"]),
                "--seed", str(manifest["simulation_seed"]),
                "--start", manifest["start"],
                "--expected-model-sha256", case["model_sha256"],
                "--expected-configuration-sha256", case["configuration_sha256"],
                "--result", str(result_path),
            ]
            with patch.dict(os.environ, {"EXP04_PAIRED_EXECUTION_APPROVAL": "test"}), \
                 patch.object(paired, "EXP03_ADAPTER_SHA256", paired.EXP04_ADAPTER_SHA256), \
                 patch.object(ProsimosSimulator, "simulate", side_effect=fake_simulate) as simulate:
                self.assertEqual(paired._worker_main(args), 0)
                self.assertEqual(simulate.call_count, 1)
            result = json.loads(result_path.read_text(encoding="utf-8"))
            self.assertEqual(len(result["simulation_configuration_sha256"]), 64)
            self.assertEqual(len(result["result"]["diagnostic_case_rows"]), 3)

    def _run_standalone_worker_preflight(self, case, manifest):
        result_path = self.output / "isolated_preflight.json"
        script = PACKAGE_ROOT / "scripts/exp04_paired_validation.py"
        command = [
            sys.executable,
            str(script),
            "__worker",
            "--backend-root",
            str(PACKAGE_ROOT / "backend"),
            "--adapter",
            "exp04",
            "--preflight",
            "--model",
            case["model_path"],
            "--configuration",
            case["configuration_path"],
            "--cases",
            str(manifest["requested_cases"]),
            "--seed",
            str(manifest["simulation_seed"]),
            "--start",
            manifest["start"],
            "--expected-model-sha256",
            case["model_sha256"],
            "--expected-configuration-sha256",
            case["configuration_sha256"],
            "--result",
            str(result_path),
        ]
        completed = subprocess.run(
            command,
            cwd=str(Path.cwd()),
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        preflight = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertTrue(preflight["preflight_only"])
        self.assertFalse(preflight["simulation_executed"])
        self.assertEqual(preflight["adapter_sha256"], paired.EXP04_ADAPTER_SHA256)

    def test_same_process_results_compare_common_metrics_without_overclaiming(self):
        source = {
            "process_rows": [
                {"metric": "cycle_time", "avg": 10.0},
                {"metric": "processing_time", "avg": 4.0},
                {"metric": "waiting_time", "avg": 6.0},
            ],
            "case_rows": [
                {"case_id": 1, "started_at": "t0", "completed_at": "t1", "cycle_time_s": 10.0}
            ],
            "diagnostic_case_rows": [{
                "case_id": 1, "cycle_time_s": 10.0,
                "processing_time_s": 4.0, "waiting_time_s": 6.0,
            }],
            "completion_summary": {
                "requested_cases": 1, "generated_cases": 1,
                "cases_reaching_end": 1, "cases_not_reaching_end": 0,
                "kpi_case_counts": {
                    "cycle_time": 1, "processing_time": 1, "waiting_time": 1,
                },
                "warnings": [],
            },
            "error": None,
        }
        target = json.loads(json.dumps(source))
        target["completion_summary"]["parallel_join_diagnostics"] = {
            "status": "verified",
            "checked_cases": 1,
            "residual_tokens_checked": False,
        }
        comparison = paired.compare_adapter_results(source, target, requested_cases=1)
        self.assertEqual(comparison["process_kpis"]["ACT"]["match"], True)
        self.assertEqual(comparison["process_kpis"]["APT"]["match"], True)
        self.assertEqual(comparison["process_kpis"]["AWT"]["match"], True)
        self.assertTrue(comparison["accepted"])
        self.assertTrue(comparison["acceptance_criteria"]["per_case_ACT_APT_AWT_available_and_match"])
        self.assertFalse(comparison["case_rows"]["residual_tokens_available"])
        self.assertIsNone(comparison["completion_summaries"]["parallel_join_diagnostics_EXP03"])
        target["completion_summary"]["parallel_join_diagnostics"]["status"] = "unsupported"
        rejected = paired.compare_adapter_results(source, target, requested_cases=1)
        self.assertFalse(
            rejected["acceptance_criteria"]["EXP04_parallel_join_diagnostic_acceptable"]
        )
        target["completion_summary"]["parallel_join_diagnostics"]["status"] = "verified"
        target["completion_summary"]["cases_not_reaching_end"] = 1
        self.assertFalse(paired.compare_adapter_results(
            source, target, requested_cases=1
        )["accepted"])
        target["completion_summary"]["cases_not_reaching_end"] = 0
        target["case_rows"][0]["cycle_time_s"] = None
        self.assertFalse(paired.compare_adapter_results(
            source, target, requested_cases=1
        )["accepted"])
        target["case_rows"][0]["cycle_time_s"] = 10.0
        target["completion_summary"]["warnings"] = ["different warning"]
        self.assertFalse(paired.compare_adapter_results(
            source, target, requested_cases=1
        )["acceptance_criteria"]["warnings_match"])
        target["completion_summary"]["warnings"] = []
        target["diagnostic_case_rows"][0]["processing_time_s"] = 5.0
        self.assertFalse(paired.compare_adapter_results(
            source, target, requested_cases=1
        )["acceptance_criteria"]["per_case_ACT_APT_AWT_available_and_match"])

    def test_published_dependency_lock_differences_are_explicit(self):
        # The standalone package must not depend on the original repository
        # layout. Use the bundled byte copy of the published EXP03 lock
        # (commit 9ec6516); verify_dependency_locks checks its SHA-256.
        exp03_root = self.output / "exp03_lock_fixture"
        (exp03_root / "backend").mkdir(parents=True)
        shutil.copyfile(
            EXP03_LOCK_FIXTURE, exp03_root / "backend/requirements-lock.txt"
        )
        policy = paired.verify_dependency_locks(exp03_root, PACKAGE_ROOT)
        self.assertEqual(
            set(policy["differences"]),
            {"docutils", "idna", "lazy-object-proxy", "sqlalchemy"},
        )

    def test_live_runs_require_two_explicit_approval_flags_before_work(self):
        with self.assertRaises(PermissionError):
            paired.run_paired_validation(
                PACKAGE_ROOT,
                PACKAGE_ROOT,
                self.output / "prepared",
                self.output / "results",
            )

    def test_live_runs_refuse_an_inherited_no_simulation_guard(self):
        with patch.dict("os.environ", {"SIMULATION_GUARD_MARKER": "guard-on"}):
            with self.assertRaises(PermissionError):
                paired.run_paired_validation(
                    PACKAGE_ROOT,
                    PACKAGE_ROOT,
                    self.output / "prepared",
                    self.output / "results",
                    allow_simulation=True,
                    approval_reference="test-only",
                    accept_known_lock_difference=True,
                )
        self.assertFalse((self.output / "results").exists())

    def test_outputs_inside_package_are_rejected(self):
        with self.assertRaises(ValueError):
            paired.require_external_output(PACKAGE_ROOT / "outputs", PACKAGE_ROOT)


if __name__ == "__main__":
    unittest.main()
