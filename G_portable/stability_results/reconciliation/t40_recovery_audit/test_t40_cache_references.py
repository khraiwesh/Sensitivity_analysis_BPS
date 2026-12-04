import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA
from t40_occurrences import occurrence_reference, remap_process_frame

HERE = Path(__file__).parent
RESULT = HERE / "test_t40_cache_references_result.json"


class CacheReferenceTests(unittest.TestCase):
    def test_existing_cached_pairs_use_source_identity(self):
        plan = campaign.read(ORIGINAL / "plan.json")
        self.assertEqual(recovery._file_sha256(ORIGINAL / "plan.json"), EXPECTED_PLAN_SHA)
        representatives = campaign.read(HERE / "test_t40_occurrences_result.json")["checks"]
        rows = [r for r in representatives if r["design"] == "T20"
                or (r["design"] == "T40" and r["dataset"] == "BPIC_2012")]
        self.assertEqual(len(rows), 8)
        results = []
        for case in rows:
            dataset = case["dataset"]
            if case["design"] == "T20":
                source_path = Path(plan["source_t20_plans"][dataset]["plan_path"])
                source = campaign.read(source_path)
                data = source["datasets"][dataset]
                cache_root = source_path.parent / dataset / "cache"
            else:
                data = plan["datasets"][dataset]
                cache_root = ORIGINAL / dataset / "cache"
            digest, item, _ = occurrence_reference(data, case["allocation"], case["sample_id"])
            expected = recovery._pair_input(
                sample_id=item["sample_id"], configuration_sha256=digest, seed=100,
                bpmn_sha256=data["bpmn_sha256"],
            )
            path = cache_root / recovery._pair_key(digest, 100)
            range_recovery._verified_existing(path, expected)
            frame = pd.read_parquet(path / "process.parquet")
            remapped = remap_process_frame(frame, item["sample_id"], case["sample_id"])
            self.assertEqual(set(remapped["sample_id"]), {case["sample_id"]})
            self.assertEqual(set(remapped["metric"]), set(recovery.PROCESS_METRICS))
            self.assertTrue((remapped["count"].astype(int) == 3000).all())
            results.append({
                "dataset": dataset, "design": case["design"], "kind": case["kind"],
                "allocation": case["allocation"], "occurrence_sample_id": case["sample_id"],
                "source_sample_id": item["sample_id"], "configuration_sha256": digest,
                "simulation_seed": 100, "case_count": 3000,
            })
        recovery._atomic_json(RESULT, {"status": "passed", "checks": results})


if __name__ == "__main__":
    unittest.main(verbosity=2)
