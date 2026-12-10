import contextlib
import copy
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import compare_jobs
import historical_exp02
import validate_results


@unittest.skipUnless(os.environ.get("EXP03_HISTORICAL_TEST_MANIFEST"),
                     "Set EXP03_HISTORICAL_TEST_MANIFEST to run the historical pilot integration tests")
class HistoricalPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = Path(os.environ["EXP03_HISTORICAL_TEST_MANIFEST"])
        cls.historical = Path(os.environ["EXP03_HISTORICAL_TEST_ROOT"])
        cls.evidence = Path(os.environ["EXP03_HISTORICAL_TEST_EVIDENCE"])
        cls.original_package = Path(os.environ["EXP03_HISTORICAL_TEST_PACKAGE"])
        cls.output = Path(tempfile.mkdtemp(prefix="exp03_historical_adapter_"))
        cls.ids = {f"{method}_{variant}": f"BPIC_2012_{method}_s100_{variant}_gateway"
                   for method in ("morris", "sobol") for variant in ("with", "without")}
        cls.loaded = {key: compare_jobs.load_job(cls.manifest, value) for key, value in cls.ids.items()}
        cls.current = {key: compare_jobs.read_json(Path(value[0]["output_dir"]) / "preflight.json")
                       for key, value in cls.loaded.items()}
        cls.old_state = compare_jobs.read_json(
            cls.historical / "results" / "with_gateway" / "BPIC_2012_m100_c100" / "preflight.json"
        )

    def historical_inputs(self, with_job=None):
        current = {"with_gateway": self.loaded["morris_with"],
                   "without_gateway": self.loaded["morris_without"]}
        if with_job is not None:
            current["with_gateway"] = (with_job, *current["with_gateway"][1:])
        return (self.historical / "jobs", self.historical / "results", self.evidence,
                self.original_package, current, compare_jobs.analyze_records)

    def fake_sobol(self, job, job_hash, manifest_hash):
        root = Path(job["output_dir"])
        design = compare_jobs.read_json(root / "expected_design.json")
        sa = compare_jobs.read_json(root / "preflight" / "allocation_seed_7" /
                                    "sensitivity_analysis_inputs" / "sa_config.json")
        rows = []
        for sample, coordinates in enumerate(design["samples"]):
            value = sum((index + 1) * x * x for index, x in enumerate(coordinates))
            for index, metric in enumerate(compare_jobs.METRICS):
                result = value * (index + 1) + sample / 1000
                rows.append({"sample_id": sample, "metric": metric, "avg": result,
                             "min": result, "max": result, "total": result * 100, "count": 100})
        state = self.current[job["method"] + ("_with" if job["variant"] == "with_gateway" else "_without")]
        return {"job_id": job["id"], "replications": 1, "provenance": state["provenance"],
                "environment": state["environment"], "analysis": compare_jobs.analyze_records(
                    rows, sa, "sobol", 100), "mocked": True}

    def test_actual_records_with_mocked_sobol_and_unchanged_history(self):
        def inventory():
            return {str(p.relative_to(self.historical)): compare_jobs.sha256(p)
                    for p in self.historical.rglob("*") if p.is_file()}
        before = inventory()
        with patch.object(compare_jobs, "_reconstruct", side_effect=self.fake_sobol), \
             contextlib.redirect_stdout(io.StringIO()):
            report = compare_jobs.compare_historical(
                self.manifest, self.ids, self.output / "comparison.json", self.historical / "jobs",
                self.historical / "results", self.evidence, self.original_package)
        self.assertEqual(inventory(), before)
        for variant, count in (("with", 14), ("without", 12)):
            result = report["jobs"]["morris_" + variant]
            old_root = self.historical / "results" / (variant + "_gateway") / "BPIC_2012_m100_c100"
            execution = compare_jobs.read_json(old_root / "execution.json")
            original = compare_jobs.read_json(
                old_root / ("consolidated_results_" + execution["attempt"] + ".json")
            )["runs"][0]
            self.assertEqual(len(result["record_checksums"]), count)
            self.assertEqual(len(result["record_runtime_seconds"]), count)
            self.assertEqual(len(result["diagnostics"]), count)
            for sample in range(count):
                record = compare_jobs.read_json(old_root / "recovery_records" / "BPIC_2012" /
                                                "m100_c100" / "replication_1" / f"sample_{sample}.json")
                self.assertEqual(result["record_runtime_seconds"][str(sample)],
                                 record["payload"]["runtime_seconds"])
                self.assertEqual(result["diagnostics"][str(sample)],
                                 record["payload"]["result"]["completion_summary"])
            for metric in compare_jobs.METRICS:
                raw = sorted((row for row in original["raw_kpis"] if row["metric"] == metric),
                             key=lambda row: row["sample_id"])
                self.assertEqual(result["ordered_kpis"][metric], [row["avg"] for row in raw])
                self.assertIn("mu_star_conf", result["analysis"][metric])
                for row in original["morris"][metric]:
                    for field in ("mu_star", "mu_star_conf"):
                        self.assertAlmostEqual(result["analysis"][metric][field][row["name"]],
                                               row[field], places=7)
                self.assertIn("ST", report["comparisons"][metric][variant + "_gateway"])
        self.assertTrue(report["jobs"]["sobol_with"]["mocked"])

    def test_changed_model_and_seed_rejected(self):
        for field in ("model", "sampling_seed"):
            job = copy.deepcopy(self.loaded["morris_with"][0])
            if field == "model":
                job["model"]["json_sha256"] = "wrong"
            else:
                job[field] += 1
            with self.subTest(field=field), \
                 patch.object(historical_exp02, "verify_preflight", return_value=self.current["morris_with"]), \
                 self.assertRaisesRegex(ValueError, "fingerprint|settings"):
                historical_exp02.read_historical(*self.historical_inputs(job))

    def test_changed_configuration_rejected(self):
        original = historical_exp02.load_samples
        def changed(path):
            samples = original(path)
            if str(path).startswith(str(self.historical)):
                samples["0"]["unexpected_test_change"] = True
            return samples
        with patch.object(historical_exp02, "verify_preflight", return_value=self.current["morris_with"]), \
             patch.object(historical_exp02, "load_samples", side_effect=changed), \
             self.assertRaisesRegex(ValueError, "configurations differ"):
            historical_exp02.read_historical(*self.historical_inputs())

    def test_corrupted_and_missing_records_rejected(self):
        source = (self.historical / "results" / "with_gateway" / "BPIC_2012_m100_c100" /
                  "recovery_records" / "BPIC_2012" / "m100_c100" / "replication_1" / "sample_0.json")
        corrupted = self.output / "corrupted-record.json"
        record = compare_jobs.read_json(source)
        record["payload"]["runtime_seconds"] += 1
        corrupted.write_text(__import__("json").dumps(record), encoding="utf-8")
        original = validate_results.read_record
        for replacement, exception, message in (
                (corrupted, ValueError, "integrity"),
                (self.output / "missing-record.json", FileNotFoundError, "missing-record")):
            def redirected(path, identity):
                return original(replacement if Path(path) == source else path, identity)
            with self.subTest(replacement=replacement.name), \
                 patch.object(historical_exp02, "verify_preflight", return_value=self.current["morris_with"]), \
                 patch.object(validate_results, "read_record", side_effect=redirected) as reader, \
                 self.assertRaisesRegex(exception, message):
                historical_exp02.read_historical(*self.historical_inputs())
            self.assertGreater(reader.call_count, 0)

    def test_kpi_and_simulator_source_changes_rejected(self):
        for path in ("backend/src/sensitivity_analysis/load_process_kpis.py",
                     "backend/src/simulation_pipeline/simulation/prosimos_simulator.py"):
            current = copy.deepcopy(self.current["morris_with"]["provenance"])
            current["source_sha256"][path] = "changed"
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Unaudited"):
                historical_exp02.audit_sources(self.old_state["provenance"], current)


if __name__ == "__main__":
    unittest.main()
