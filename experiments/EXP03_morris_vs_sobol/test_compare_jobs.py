import contextlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import compare_jobs
import test_recovery_exp03 as recovery_tests


class CompareJobsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = recovery_tests.RecoveryWorkflowTests()
        self.fixture.setUp()
        self.loaded = {}
        self.states = {}
        for method in ("morris", "sobol"):
            for variant, groups in (("with", 6), ("without", 5)):
                key = f"{method}_{variant}"
                job, state, problem, matrix, samples = self.fixture.fixture(groups, key, method)
                if variant == "with":
                    problem["groups"][-1] = "Gateways"
                    state["expected_design_sha256"] = compare_jobs.digest(
                        {"problem": problem, "samples": matrix.tolist()}
                    )
                job.update(id=key, variant=variant + "_gateway", kpis=list(compare_jobs.METRICS),
                           max_workers=1, completion_diagnostics=True)
                fake = recovery_tests.FakeSimulator()
                with contextlib.redirect_stdout(io.StringIO()):
                    execution = self.fixture.run_attempt(job, state, problem, samples, fake, 1)
                self.assertEqual(execution["status"], "finished")
                preflight = Path(job["output_dir"]) / "preflight" / "allocation_seed_7"
                inputs = preflight / "sensitivity_analysis_inputs"
                inputs.mkdir(parents=True)
                sa = {
                    "problem": problem, "is_sobol": method == "sobol", "is_groups": True,
                    "cases_list": [100], "seed": 100, "expected_total_samples": len(samples),
                    "calc_second_order": False, "samples": matrix.tolist(), "conf_level": 0.95,
                    "num_levels": 4,
                }
                (inputs / "sa_config.json").write_text(json.dumps(sa), encoding="utf-8")
                self.loaded[key] = (job, "job-hash", "manifest-hash")
                self.states[key] = state

    def run_compare(self, filename="comparison.json"):
        with patch.object(compare_jobs, "load_job", side_effect=lambda manifest, key: self.loaded[key]), \
             patch.object(compare_jobs, "verify_preflight", side_effect=lambda job, *_: self.states[job["id"]]), \
             patch.object(compare_jobs, "validate_pair", return_value={"matched": True}), \
             contextlib.redirect_stdout(io.StringIO()):
            return compare_jobs.compare(self.fixture.root / "manifest.json", {key: key for key in self.loaded},
                                        self.fixture.root / filename)

    def test_reconstructs_both_indices_for_all_metrics_and_variants(self):
        report = self.run_compare()
        self.assertEqual(set(report["comparisons"]), set(compare_jobs.METRICS))
        for metric in compare_jobs.METRICS:
            for variant in ("with_gateway", "without_gateway"):
                self.assertEqual(set(report["comparisons"][metric][variant]), {"S1", "ST"})
                self.assertIsNotNone(report["comparisons"][metric][variant]["S1"]["comparison"])
            self.assertEqual(set(report["gateway_inclusion_comparisons"][metric]),
                             {"morris_mu_star", "sobol_S1", "sobol_ST"})
        for key, result in report["jobs"].items():
            count = self.loaded[key][0]["expected_configurations"]
            self.assertEqual(result["diagnostics"]["generated_cases"], 100 * count)
            self.assertEqual(result["diagnostics"]["cases_not_reaching_end"], 20 * count)
            self.assertEqual(result["diagnostics"]["warning_count"], count)
            self.assertEqual(result["diagnostics"]["execution_issue_count"], count)
            self.assertEqual(len(result["record_checksums"]), count)
            self.assertEqual(result["execution_counts"]["scheduled"], count)
            self.assertEqual(result["execution_counts"]["newly_executed"], count)
        for key in ("morris_with", "sobol_without"):
            job = self.loaded[key][0]
            execution = compare_jobs.read_json(Path(job["output_dir"]) / "execution.json")
            frame = self.fixture.frame(execution, f"independent-{key}", job["method"] == "sobol")
            frame["num_cases"] = job["cases"]
            sa = compare_jobs.read_json(Path(job["output_dir"]) / "preflight" / "allocation_seed_7"
                                       / "sensitivity_analysis_inputs" / "sa_config.json")
            for metric in compare_jobs.METRICS:
                with contextlib.redirect_stdout(io.StringIO()):
                    baseline = recovery_tests.run_sensitivity_analysis(
                        metric, "avg", frame, sa, self.fixture.root / f"analysis-{key}-{metric}"
                    )
                field = "morris_results_first_order" if job["method"] == "morris" else "sobol_results_first_and_total_order"
                for row in baseline[field]:
                    group = row["name"] if job["method"] == "morris" else row["group"]
                    indices = (("mu_star", "mu_star_conf") if job["method"] == "morris"
                               else ("S1", "S1_conf", "ST", "ST_conf"))
                    for index in indices:
                        self.assertEqual(report["jobs"][key]["analysis"][metric][index][group], row[index])
                    if job["method"] == "sobol":
                        self.assertEqual(
                            report["jobs"][key]["analysis"][metric]["ST_minus_S1"][group],
                            row["ST"] - row["S1"],
                        )
        saved = json.loads((self.fixture.root / "comparison.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, report)
        with self.assertRaisesRegex(ValueError, "fresh output"):
            self.run_compare()

    def test_rejects_shared_settings_and_corrupted_record(self):
        self.loaded["sobol_with"][0]["calendar_seed"] = 101
        with self.assertRaisesRegex(ValueError, "shared settings"):
            self.run_compare()
        self.loaded["sobol_with"][0]["calendar_seed"] = 100
        record = Path(self.loaded["sobol_with"][0]["output_dir"]) / "recovery_records" / "replication_1" / "sample_0.json"
        data = json.loads(record.read_text(encoding="utf-8"))
        data["payload"]["runtime_seconds"] += 1
        record.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.run_compare()
        self.assertFalse((self.fixture.root / "comparison.json").exists())

    def test_undefined_and_negative_scores_are_preserved(self):
        scores = compare_jobs._scores(pd.DataFrame([
            {"group": "a", "S1": -0.25}, {"group": "b", "S1": float("nan")},
        ]), "S1", {"a", "b"})
        self.assertEqual(scores, {"a": -0.25, "b": None})
        self.assertEqual(compare_jobs._sobol_gap(scores, {"a": -0.5, "b": 0.1}),
                         {"a": -0.25, "b": None})
        with self.assertRaisesRegex(ValueError, "groups differ"):
            compare_jobs._sobol_gap(scores, {"a": 0.1})
        with self.assertRaisesRegex(ValueError, "groups"):
            compare_jobs._scores(pd.DataFrame([{"group": "a", "S1": 1.0}]), "S1", {"a", "b"})

    def test_incompatible_environment_and_incomplete_design_are_rejected(self):
        self.states["sobol_without"]["environment"] = {"python": "different"}
        with self.assertRaisesRegex(ValueError, "incompatible"):
            self.run_compare()
        self.states["sobol_without"]["environment"] = {"python": "fixture"}
        job = self.loaded["morris_with"][0]
        job["expected_configurations"] += 1
        with self.assertRaises((ValueError, RuntimeError)):
            self.run_compare()


if __name__ == "__main__":
    unittest.main()
