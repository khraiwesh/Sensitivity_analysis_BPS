import json
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA
from t40_occurrences import (
    load_verified_configuration, occurrence_reference, remap_process_frame,
)

RESULT = Path(__file__).with_name("test_t40_occurrences_result.json")


class OccurrenceTests(unittest.TestCase):
    def test_remaps_occurrence_without_changing_cached_source(self):
        source = pd.DataFrame({"sample_id": [3, 3], "metric": ["a", "b"], "avg": [1., 2.]})
        actual = remap_process_frame(source, source_sample=3, occurrence_sample=154)
        self.assertEqual(source["sample_id"].tolist(), [3, 3])
        self.assertEqual(actual["sample_id"].tolist(), [154, 154])
        self.assertEqual(actual["avg"].tolist(), [1., 2.])
        with self.assertRaises(RuntimeError):
            remap_process_frame(source, source_sample=4, occurrence_sample=154)

    def test_resolves_prefix_reuse_and_rejects_missing_digest(self):
        item = {"sample_id": 3, "chunk": "old.json", "ordered_sha256": "ordered"}
        data = {"profiles": {"7": {"occurrences": {"154": "hash"}}},
                "unique": {}, "prefix_reused": {"hash": item}}
        self.assertEqual(occurrence_reference(data, 7, 154), ("hash", item, "prefix_reused"))
        data["prefix_reused"] = {}
        with self.assertRaises(RuntimeError):
            occurrence_reference(data, 7, 154)

    def test_original_representative_references(self):
        path = ORIGINAL / "plan.json"
        self.assertEqual(recovery._file_sha256(path), EXPECTED_PLAN_SHA)
        plan = campaign.read(path)
        results = []
        for dataset, extension in plan["datasets"].items():
            ref = plan["source_t20_plans"][dataset]
            source_path = Path(ref["plan_path"])
            self.assertEqual(recovery._file_sha256(source_path), ref["plan_sha256"])
            source = campaign.read(source_path)
            for label, data, files, sample_ids in (
                ("T20", source["datasets"][dataset], source["files"], range(140)),
                ("T40", extension, plan["files"], range(140, 280)),
            ):
                representatives = {}
                for allocation, profile in data["profiles"].items():
                    for sid in sample_ids:
                        digest, item, _ = occurrence_reference(data, allocation, sid)
                        direct = Path(item["chunk"]).parent.parent == Path(profile["folder"])
                        kind = "direct" if direct else "deduplicated"
                        representatives.setdefault(kind, (allocation, sid, digest))
                        if len(representatives) == 2:
                            break
                    if len(representatives) == 2:
                        break
                self.assertEqual(set(representatives), {"direct", "deduplicated"})
                for kind, (allocation, sid, expected_digest) in representatives.items():
                    digest, item, source_kind, _ = load_verified_configuration(
                        data, files, allocation, sid
                    )
                    self.assertEqual(digest, expected_digest)
                    results.append({
                        "dataset": dataset, "design": label, "kind": kind,
                        "allocation": int(allocation), "sample_id": sid,
                        "source_sample_id": item["sample_id"],
                        "configuration_sha256": digest, "ordered_sha256": item["ordered_sha256"],
                        "source_kind": source_kind,
                    })
        recovery._atomic_json(RESULT, {"status": "passed", "checks": results})


if __name__ == "__main__":
    unittest.main(verbosity=2)
