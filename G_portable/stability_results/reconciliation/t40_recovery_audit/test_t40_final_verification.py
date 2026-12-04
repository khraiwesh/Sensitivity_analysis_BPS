import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA
from t40_occurrences import occurrence_reference, remap_process_frame
from verify_t40_recovery import verified_frame

HERE = Path(__file__).parent


class FinalVerificationTests(unittest.TestCase):
    def test_existing_cache_pairs_and_aggregate_validation(self):
        plan = campaign.read(ORIGINAL / "plan.json")
        self.assertEqual(recovery._file_sha256(ORIGINAL / "plan.json"), EXPECTED_PLAN_SHA)
        representatives = campaign.read(HERE / "test_t40_occurrences_result.json")["checks"]
        rows = [r for r in representatives if r["design"] == "T20"
                or (r["design"] == "T40" and r["dataset"] == "BPIC_2012")]
        self.assertEqual(len(rows), 8)
        for case in rows:
            dataset = case["dataset"]
            if case["design"] == "T20":
                source_path = Path(plan["source_t20_plans"][dataset]["plan_path"])
                data = campaign.read(source_path)["datasets"][dataset]
                cache_root = source_path.parent / dataset / "cache"
            else:
                data = plan["datasets"][dataset]
                cache_root = ORIGINAL / dataset / "cache"
            digest, item, _ = occurrence_reference(data, case["allocation"], case["sample_id"])
            path = cache_root / recovery._pair_key(digest, 100)
            frame, manifest_sha = verified_frame(path, data, digest, item, 100)
            remapped = remap_process_frame(frame, item["sample_id"], case["sample_id"])
            recovery._validate_process_frame(remapped, {case["sample_id"]})
            self.assertEqual(manifest_sha, recovery._file_sha256(path / "manifest.json"))
            self.assertTrue((remapped["count"].astype(int) == 3000).all())

    def test_rejects_mismatched_process_aggregate(self):
        metric = recovery.PROCESS_METRICS[0]
        cases = pd.DataFrame({f"{name}_s": [1.0, 2.0] for name in recovery.PROCESS_METRICS})
        process = pd.DataFrame([
            {"sample_id": 8, "metric": name, "avg": 1.5, "total": 3.0,
             "min": 1.0, "max": 2.0, "count": 2}
            for name in recovery.PROCESS_METRICS
        ])
        process.loc[process["metric"] == metric, "avg"] = 2.5
        data = {"bpmn_sha256": "bpmn"}
        item = {"sample_id": 8}
        with patch("verify_t40_recovery.range_recovery._verified_existing"), \
                patch("verify_t40_recovery.pd.read_parquet", side_effect=[cases, process]):
            with self.assertRaisesRegex(RuntimeError, "cycle_time/avg differs"):
                verified_frame(Path("unused"), data, "digest", item, 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
