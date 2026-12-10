import copy
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import campaign_analysis
import compare_jobs
import consolidate_campaign as consolidate
from test_campaign_analysis import observation, scope
import test_recovery_exp03 as recovery_tests


def item(method="morris", variant="without_gateway", reps=1, seed=100, scores=None, size=2):
    value = observation(method=method, size=size, reps=reps, seed=seed, scores=scores)
    job, result = value["job"], value["result"]
    job["id"] = f"{method}-{variant}-{seed}-{size}"
    job["variant"] = variant
    result.update(job_id=job["id"], job_sha256="job-" + job["id"], manifest_sha256="manifest",
                  execution_sha256="execution-" + job["id"], preflight_sha256="preflight",
                  configurations=job["expected_configurations"],
                  provenance={"package_manifest_sha256": "current", "source_sha256": {}},
                  environment={"python": "same"},
                  diagnostics={"runtime_seconds": float(job["expected_configurations"] * reps)},
                  execution_counts={"scheduled": 36, "newly_executed": 24, "reused": 12,
                                    "invalidated": 1, "failed": 0})
    if variant == "with_gateway":
        job["parameter_groups"].append("GW")
        for metric in consolidate.METRICS:
            for name, mapping in result["analysis"][metric].items():
                mapping["Gateways"] = 0.1 if "conf" in name else 3.0
    return value


def make_report(items):
    return campaign_analysis.analyze(items, scope(), 1e-9, 0.2, {"morris": [2], "sobol": [2]})


class ConsolidatedTests(unittest.TestCase):
    def test_incompatible_campaign_is_reported_and_fails(self):
        root = Path(tempfile.mkdtemp(prefix="exp03_incompatible_"))
        source = root / "input.json"
        source.write_text(json.dumps({"jobs": [{"manifest": "jobs.json", "job_id": "j",
                                               "replications": 1}]}), encoding="utf-8")
        job = item()["job"]
        job["output_dir"] = str(root / "job-output")
        with patch.object(consolidate, "load_job", return_value=(job, "job", "manifest")), \
             patch.object(campaign_analysis, "run", side_effect=ValueError("incompatible settings")):
            with self.assertRaisesRegex(ValueError, "incompatible settings"):
                consolidate.run(source, root / "report")
        report = json.loads((root / "report" / "tables.json").read_text(encoding="utf-8"))
        self.assertEqual(report["tables"]["missing_incompatible"][0]["status"], "campaign_validation_failed")

    def test_end_to_end_with_mocked_completed_recovery_job(self):
        fixture = recovery_tests.RecoveryWorkflowTests()
        fixture.setUp()
        job, state, problem, matrix, samples = fixture.fixture(5, "reporting", "sobol")
        job.update(id="reporting", dataset="ACR", variant="without_gateway",
                   kpis=list(compare_jobs.METRICS), max_workers=1, completion_diagnostics=True)
        fake = recovery_tests.FakeSimulator()
        with contextlib.redirect_stdout(io.StringIO()):
            execution = fixture.run_attempt(job, state, problem, samples, fake, 3)
        self.assertEqual(execution["status"], "finished")
        root = Path(job["output_dir"])
        (root / "expected_design.json").write_text(json.dumps({"problem": problem, "samples": matrix.tolist()}),
                                                    encoding="utf-8")
        (root / "preflight.json").write_text(json.dumps(state), encoding="utf-8")
        inputs = root / "preflight" / "allocation_seed_7" / "sensitivity_analysis_inputs"
        inputs.mkdir(parents=True)
        (inputs / "sa_config.json").write_text(json.dumps({
            "problem": problem, "is_sobol": True, "is_groups": True, "cases_list": [100],
            "seed": 100, "expected_total_samples": len(samples), "calc_second_order": False,
            "samples": matrix.tolist(), "conf_level": 0.95, "num_levels": 4,
        }), encoding="utf-8")
        config = {"jobs": [{"manifest": "manifest.json", "job_id": "reporting", "replications": r}
                           for r in (1, 3)],
                  "scope": {"datasets": ["ACR"], "sampling_seeds": [100],
                            "sample_sizes": {"morris": [2], "sobol": [4]}, "replications": [1, 3]},
                  "near_zero": 1e-9, "method_budget_relative_gap": 0.2,
                  "candidate_levels": {"morris": [], "sobol": []}}
        source = fixture.root / "report-input.json"
        source.write_text(json.dumps(config), encoding="utf-8")
        loaded = (job, "job-hash", "manifest-hash")
        with patch.object(consolidate, "load_job", return_value=loaded), \
             patch.object(campaign_analysis, "load_job", return_value=loaded), \
             patch.object(compare_jobs, "verify_preflight", return_value=state), \
             contextlib.redirect_stdout(io.StringIO()):
            tables = consolidate.run(source, fixture.root / "report")
        self.assertEqual(len(tables["computational_cost"]), 2)
        self.assertIsNone(tables["computational_cost"][1]["latest_attempt_new_simulations"])
        self.assertTrue((fixture.root / "report" / "tables.json").is_file())
        self.assertEqual(len(fake.calls), len(samples) * 3)

    def test_tables_keep_ties_negative_undefined_and_missing(self):
        a = item(method="sobol", scores=[1, 1, 0.5, 0.0, -0.5])
        b = item(method="sobol", seed=200, scores=[1, 1, 0.5, None, -0.5])
        report = make_report([a, b])
        sources = {tuple(job["key"]): {"manifest": Path("campaign.json")} for job in report["jobs"]}
        tables = consolidate.build_tables(report, sources)
        scores = [row for row in tables["scores"] if row["metric"] == "cycle_time" and row["index"] == "S1"]
        self.assertTrue(any(row["score"] == -0.5 for row in scores))
        self.assertTrue(any(row["score"] is None and row["status"] == "undefined" for row in scores))
        top = next(row for row in tables["top_k"] if row["sampling_seed"] == 100
                   and row["metric"] == "cycle_time" and row["index"] == "S1" and row["k"] == 1)
        self.assertEqual(top["members"], ["a", "b"])
        self.assertTrue(any(row["sampling_seed"] == 300 for row in tables["missing_incompatible"]))
        self.assertTrue(any(row["undefined_groups"] for row in tables["seed_stability"]))
        self.assertEqual({row["relative_gap_threshold"] for row in tables["practical_tiers"]},
                         {0.01, 0.05, 0.1, 0.2})

    def test_cost_views_not_counted_twice_and_csv_json_agree(self):
        a, b = item(reps=1), item(reps=3)
        report = make_report([a, b])
        sources = {tuple(job["key"]): {"manifest": Path("campaign.json")} for job in report["jobs"]}
        tables = consolidate.build_tables(report, sources)
        costs = tables["computational_cost"]
        self.assertEqual(costs[0]["latest_attempt_new_simulations"], 24)
        self.assertIsNone(costs[1]["latest_attempt_new_simulations"])
        self.assertEqual(costs[1]["accounting_status"], "execution already reported")
        self.assertEqual(costs[0]["latest_attempt_invalidated"], 1)
        self.assertIsNone(costs[0]["repeated_simulations"])
        output = Path(tempfile.mkdtemp(prefix="exp03_tables_"))
        consolidate.write_outputs(output, tables)
        saved = json.loads((output / "tables.json").read_text(encoding="utf-8"))["tables"]
        self.assertEqual(saved, tables)
        for name, rows in tables.items():
            with (output / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
                csv_rows = [{key: json.loads(value) for key, value in row.items()}
                            for row in csv.DictReader(stream)]
            self.assertEqual(len(csv_rows), len(rows))
            for source, decoded in zip(rows, csv_rows):
                self.assertEqual(decoded, {key: source.get(key) for key in decoded})

    def test_gateway_pair_requires_verified_matching_preflight(self):
        a, b = item(variant="with_gateway"), item()
        report = make_report([a, b])
        sources = {tuple(job["key"]): {"manifest": Path("same.json")} for job in report["jobs"]}
        with patch.object(consolidate, "validate_pair", return_value={"gateway_baseline_exact": True}):
            tables = consolidate.build_tables(report, sources)
        self.assertEqual(len(tables["gateway_agreement"]), 3)
        self.assertTrue(any(row["variant"] == "with_gateway" and row["k"] == 6
                            and len(row["members"]) == 6 for row in tables["top_k"]))
        sources[tuple(report["jobs"][0]["key"])]["manifest"] = Path("different.json")
        tables = consolidate.build_tables(report, sources)
        self.assertFalse(tables["gateway_agreement"])
        self.assertTrue(any(row["status"] == "unverified_gateway_pair"
                            for row in tables["missing_incompatible"]))

    def test_historical_preserves_provenance_and_rejects_mismatched_sobol(self):
        items = [item(method="sobol", variant=variant) for variant in ("with_gateway", "without_gateway")]
        report = make_report(items)
        sources = {tuple(job["key"]): {"manifest": Path("same.json")} for job in report["jobs"]}
        historical = {"dataset": "BPIC_2012",
                      "historical_verification": {"historical_evidence_sha256": "evidence",
                                                   "historical_pair": {"matched_samples": 12}},
                      "jobs": {}}
        for variant, count in (("with", 14), ("without", 12)):
            current = next(x for x in items if x["job"]["variant"] == variant + "_gateway")
            current["job"]["dataset"] = "BPIC_2012"
            old = copy.deepcopy(item(variant=variant + "_gateway")["result"])
            old.update(origin="historical EXP02; not imported", sample_size=2, configurations=count,
                       replications=1, provenance={"package_manifest_sha256": consolidate.HISTORICAL_PACKAGE_SHA,
                                                   "source_sha256": {}},
                       model={"bpmn_sha256": "a", "json_sha256": "b"},
                       record_runtime_seconds={"0": 1.0}, diagnostics={})
            historical["jobs"]["morris_" + variant] = old
            historical["jobs"]["sobol_" + variant] = copy.deepcopy(current["result"])
        selected_scope = scope()
        selected_scope["datasets"] = ["BPIC_2012"]
        report = campaign_analysis.analyze(items, selected_scope, 1e-9, 0.2,
                                           {"morris": [2], "sobol": [2]})
        sources = {tuple(entry["key"]): {"manifest": Path("same.json")} for entry in report["jobs"]}
        output = Path(tempfile.mkdtemp(prefix="exp03_historical_table_")) / "historical.json"
        output.write_text(json.dumps(historical), encoding="utf-8")
        def loaded(_, name):
            return next((x["job"], "hash", "hash") for x in items if x["job"]["id"] == name)
        with patch.object(consolidate, "load_job", side_effect=loaded), \
             patch.object(consolidate, "audit_sources", return_value={}), \
             patch.object(consolidate, "validate_pair", return_value={}):
            tables = consolidate.build_tables(report, sources, output)
            rows = [row for row in tables["scores"] if row["origin"].startswith("historical")]
            self.assertTrue(rows)
            self.assertTrue(all(row["package_manifest_sha256"] == consolidate.HISTORICAL_PACKAGE_SHA for row in rows))
            historical["jobs"]["sobol_with"]["execution_sha256"] = "different"
            output.write_text(json.dumps(historical), encoding="utf-8")
            rejected = consolidate.build_tables(report, sources, output)
            self.assertFalse(any(row["origin"].startswith("historical") for row in rejected["scores"]))
            self.assertTrue(any(row["status"] == "incompatible_historical_comparison"
                                and "not identical" in row["reason"]
                                for row in rejected["missing_incompatible"]))


if __name__ == "__main__":
    unittest.main()
