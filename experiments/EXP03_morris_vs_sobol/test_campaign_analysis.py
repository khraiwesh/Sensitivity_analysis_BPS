import contextlib
import copy
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import campaign_analysis as campaign
import compare_jobs
import test_recovery_exp03 as recovery_tests


GROUPS = ["a", "b", "c", "d", "e"]


def observation(method="morris", size=2, seed=100, reps=1, scores=None):
    scores = dict(zip(GROUPS, scores or [9.0, 8.0, 7.0, 2.0, 1.0]))
    count = size * (6 if method == "morris" else 7)
    problem = {"num_vars": 5, "names": GROUPS, "groups": GROUPS, "bounds": [[0.05, 0.95]] * 5}
    design = {"problem": problem, "samples": [[i] * 5 for i in range(count)]}
    job = {"id": f"{method}-{size}-{seed}", "dataset": "ACR", "method": method,
           "output_dir": f"synthetic-{method}-{size}-{seed}",
           "variant": "without_gateway", "parameter_groups": ["TRD", "AD", "RC", "AC", "RN"],
           "sampling_seed": seed, "sample_size": size, "expected_configurations": count,
           "calendar_seed": 100, "resource_allocation_seed": 7, "simulation_seed": 100,
           "cases": 100, "replications": 1, "max_workers": 1, "completion_diagnostics": True,
           "kpis": list(compare_jobs.METRICS), "configuration_g": {"trd_f": 0.2},
           "model": {"bpmn_sha256": "a", "json_sha256": "b"},
           "morris_levels": 4 if method == "morris" else None,
           "gateway_reference_morris_delta": 0.6 if method == "sobol" else None}
    confidence = {group: 0.1 for group in GROUPS}
    if method == "morris":
        analysis = {"mu_star": scores, "mu_star_conf": confidence}
    else:
        analysis = {"S1": scores, "ST": scores, "S1_conf": confidence, "ST_conf": confidence,
                    "ST_minus_S1": {group: 0.0 if value is not None else None
                                    for group, value in scores.items()}}
    result = {"replications": reps, "provenance": {"package": "x"}, "environment": {"python": "x"},
              "design_sha256": f"{method}-{size}-{seed}", "configuration_hashes":
                  {str(i): f"configuration-{i}" for i in range(count)},
              "record_checksums": {f"{r}:{i}": f"record-{r}-{i}"
                                   for r in range(1, reps + 1) for i in range(count)},
              "analysis": {metric: copy.deepcopy(analysis) for metric in compare_jobs.METRICS},
              "diagnostics": {"runtime_seconds": float(count * reps)},
              "replication_runtime_seconds": [float(count)] * reps,
              "execution_counts": {}, "execution_wall_seconds": 1.0,
              "replication_kpi_variability": {}}
    return {"job": job, "design": design, "result": result}


def scope(sizes=None):
    return {"datasets": ["ACR"], "sampling_seeds": [100, 200, 300],
            "sample_sizes": sizes or {"morris": [2, 4, 8], "sobol": [2, 4]},
            "replications": [1, 3]}


def run_analysis(items, selected_scope=None):
    return campaign.analyze(items, selected_scope or scope(), 1e-9, 0.2,
                            {"morris": [2], "sobol": [2]})


class CampaignMetricsTests(unittest.TestCase):
    def test_planned_scope_excludes_but_still_supports_callcenter(self):
        item = observation()
        item["job"]["dataset"] = "CallCenter"
        selected = scope()
        selected["datasets"] = list(campaign.PLANNED_DATASETS)
        with self.assertRaisesRegex(ValueError, "outside the declared campaign scope"):
            run_analysis([item], selected)
        selected["datasets"] = ["CallCenter"]
        report = run_analysis([item], selected)
        self.assertEqual(report["jobs"][0]["key"][0], "CallCenter")

    def test_top_three_stable_but_full_ranking_unstable(self):
        result = campaign.compare_index(dict(zip(GROUPS, [9, 8, 7, 2, 1])),
                                        dict(zip(GROUPS, [9, 8, 7, 1, 2])), 1e-9)
        ranking = result["ranking"]["comparison"]
        self.assertTrue(ranking["top_k"]["3"]["agreement"])
        self.assertFalse(ranking["full_ranking_agreement"])
        self.assertEqual(set(result["practical_tiers"]), {"0.01", "0.05", "0.1", "0.2"})

    def test_near_zero_negative_ties_and_undefined(self):
        left = dict(zip(GROUPS, [1.0, 1.0, 1e-12, 0.0, -0.5]))
        right = dict(zip(GROUPS, [1.0, 1.0, 1.0, 0.2, -0.25]))
        result = campaign.compare_index(left, right, 1e-9)
        self.assertEqual(result["ranking"]["comparison"]["top_k"]["1"]["left"], ["a", "b"])
        self.assertIsNone(result["index_changes"]["c"]["relative_change"])
        self.assertEqual(result["index_changes"]["c"]["relative_status"], "near_zero_baseline")
        self.assertEqual(result["index_changes"]["e"]["relative_change"], 0.5)
        right["a"] = None
        undefined = campaign.compare_index(left, right, 1e-9)
        self.assertIsNone(undefined["ranking"]["comparison"])
        self.assertIsNone(undefined["practical_tiers"]["0.1"]["agreement"])

    def test_seed_variability_missing_and_incompatible_settings(self):
        first = observation(seed=100)
        second = observation(seed=200, scores=[9, 7, 8, 2, 1])
        report = run_analysis([first, second])
        self.assertEqual(len(report["comparisons"]["seed"]), 1)
        self.assertEqual(report["between_seed_index_variability"][0]["groups"]["b"]["range"], 1)
        self.assertIn(["ACR", "morris", "without_gateway", 300, 2, 1], report["missing_combinations"])
        third = observation(seed=300, scores=[9, 6, 8, 2, 1])
        self.assertEqual(len(run_analysis([first, second, third])["comparisons"]["seed"]), 3)
        second["job"]["calendar_seed"] = 200
        with self.assertRaisesRegex(ValueError, "Incompatible fixed"):
            run_analysis([first, second])
        second["job"]["calendar_seed"] = 100
        second["result"]["environment"] = {"python": "different"}
        with self.assertRaisesRegex(ValueError, "environment"):
            run_analysis([first, second])

    def test_gateway_variants_remain_separate(self):
        five, six = observation(), observation()
        six["job"]["variant"] = "with_gateway"
        six["job"]["parameter_groups"].append("GW")
        six["job"]["expected_configurations"] = 14
        six["design"]["problem"]["num_vars"] = 6
        for field in ("names", "groups"):
            six["design"]["problem"][field].append("Gateways")
        six["design"]["problem"]["bounds"].append([0.05, 0.95])
        six["design"]["samples"] = [[i] * 6 for i in range(14)]
        six["result"]["configuration_hashes"] = {str(i): f"configuration-{i}" for i in range(14)}
        six["result"]["record_checksums"] = {f"1:{i}": f"record-1-{i}" for i in range(14)}
        for metric in compare_jobs.METRICS:
            six["result"]["analysis"][metric]["mu_star"]["Gateways"] = 3.0
            six["result"]["analysis"][metric]["mu_star_conf"]["Gateways"] = 0.1
        report = run_analysis([five, six])
        self.assertEqual(len(report["jobs"]), 2)
        self.assertFalse(any(report["comparisons"].values()))

    def test_nested_sizes_and_magnitude_drift_are_distinct(self):
        items = [observation(size=size, scores=[9 * scale, 8 * scale, 7 * scale, 2 * scale, scale])
                 for size, scale in ((2, 1), (4, 2), (8, 3))]
        report = campaign.analyze(items, scope(), 1e-9, 0.2,
                                  {"morris": [2], "sobol": [2]}, [0.1, 1.0])
        comparisons = report["comparisons"]["size"]
        self.assertEqual(len(comparisons), 2)
        first = comparisons[0]["metrics"]["cycle_time"]["mu_star"]
        self.assertTrue(first["ranking"]["comparison"]["full_ranking_agreement"])
        self.assertEqual(first["index_changes"]["a"]["relative_change"], 1.0)
        self.assertTrue(report["successive_size_indicators"][0]["top_k_agreement_across_comparisons"]["3"])
        self.assertFalse(report["successive_size_indicators"][0]
                         ["relative_index_changes_within_supplied_limits"]["0.1"])
        self.assertTrue(report["successive_size_indicators"][0]
                        ["relative_index_changes_within_supplied_limits"]["1.0"])
        self.assertIn("not independent", comparisons[0]["design_relationship"])
        items[1]["design"]["samples"][0][0] = 999
        with self.assertRaisesRegex(ValueError, "prefix"):
            run_analysis(items)

    def test_missing_size_and_replication_extension(self):
        first, last = observation(size=2), observation(size=8)
        k3 = observation(size=2, reps=3)
        report = run_analysis([first, last, k3])
        self.assertIn(["ACR", "morris", "without_gateway", 100, 4, 1], report["missing_combinations"])
        self.assertEqual(len(report["comparisons"]["size"]), 1)
        self.assertEqual(report["comparisons"]["size"][0]["missing_candidate_sizes_between"], [4])
        self.assertTrue(report["successive_size_indicators"][0]["candidate_sequence_has_gaps"])
        self.assertIsNone(report["successive_size_indicators"][0]["top_k_agreement_across_comparisons"]["3"])
        self.assertEqual(report["comparisons"]["replication"][0]["design_relationship"],
                         "identical K1 record files reused")
        k3["result"]["configuration_hashes"]["0"] = "different"
        with self.assertRaisesRegex(ValueError, "identical design"):
            run_analysis([first, k3])

    def test_cross_method_budget_and_distinct_estimands(self):
        report = run_analysis([observation(), observation(method="sobol", size=2,
                                                          scores=[9, 8, 7, 2, -1])])
        pair = report["comparisons"]["method"][0]
        self.assertTrue(pair["within_configured_budget_gap"])
        self.assertTrue(pair["explicit_candidate_level_pair"])
        self.assertIn("distinct estimands", pair["note"])
        self.assertIn("secondary_mu_star_vs_S1", pair["metrics"]["cycle_time"])


class MockedRecoveryCampaignTests(unittest.TestCase):
    def test_same_job_k1_k3_reconstructs_verified_replications(self):
        fixture = recovery_tests.RecoveryWorkflowTests()
        fixture.setUp()
        job, state, problem, matrix, samples = fixture.fixture(5, "campaign", "sobol")
        job.update(id="campaign", dataset="ACR", variant="without_gateway",
                   kpis=list(compare_jobs.METRICS), max_workers=1, completion_diagnostics=True)
        simulator = recovery_tests.FakeSimulator()
        with contextlib.redirect_stdout(io.StringIO()):
            execution = fixture.run_attempt(job, state, problem, samples, simulator, 3)
        self.assertEqual(execution["status"], "finished")
        self.assertEqual(len(simulator.calls), len(samples) * 3)
        root = Path(job["output_dir"])
        (root / "expected_design.json").write_text(json.dumps({"problem": problem, "samples": matrix.tolist()}),
                                                    encoding="utf-8")
        inputs = root / "preflight" / "allocation_seed_7" / "sensitivity_analysis_inputs"
        inputs.mkdir(parents=True)
        (inputs / "sa_config.json").write_text(json.dumps({
            "problem": problem, "is_sobol": True, "is_groups": True, "cases_list": [100],
            "seed": 100, "expected_total_samples": len(samples), "calc_second_order": False,
            "samples": matrix.tolist(), "conf_level": 0.95, "num_levels": 4,
        }), encoding="utf-8")
        config = {"jobs": [{"manifest": "manifest.json", "job_id": "campaign", "replications": reps}
                           for reps in (1, 3)],
                  "scope": {"datasets": ["ACR"], "sampling_seeds": [100],
                            "sample_sizes": {"morris": [2], "sobol": [4]}, "replications": [1, 3]},
                  "near_zero": 1e-9, "method_budget_relative_gap": 0.2,
                  "candidate_levels": {"morris": [], "sobol": []}}
        source = fixture.root / "campaign-input.json"
        source.write_text(json.dumps(config), encoding="utf-8")
        with patch.object(campaign, "load_job", return_value=(job, "job-hash", "manifest-hash")), \
             patch.object(compare_jobs, "verify_preflight", return_value=state), \
             contextlib.redirect_stdout(io.StringIO()):
            report = campaign.run(source, fixture.root / "campaign-output.json")
        pair = report["comparisons"]["replication"][0]
        self.assertEqual(pair["design_relationship"], "identical K1 record files reused")
        self.assertEqual(pair["nominal_gross_simulation_difference"], len(samples) * 2)
        self.assertEqual(pair["additional_record_runtime_seconds_when_reuse_verified"],
                         sum(pair["right_cost"]["replication_runtime_seconds"][1:]))
        views = {item["key"][-1]: item["result"] for item in report["jobs"]}
        self.assertIsNone(views[1]["replication_kpi_variability"]["cycle_time"]["per_sample_standard_deviation"])
        self.assertEqual(len(views[3]["replication_kpi_variability"]["cycle_time"]
                             ["per_sample_standard_deviation"]), len(samples))
        self.assertEqual(len(simulator.calls), len(samples) * 3)


if __name__ == "__main__":
    unittest.main()
