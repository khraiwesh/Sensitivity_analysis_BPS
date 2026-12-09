import json
from pathlib import Path
import tempfile
import unittest

from prepare_jobs import prepare_jobs
from validate_pairs import validate_pairs
from experiment_common import sha256


HERE = Path(__file__).resolve().parent


class Exp02Tests(unittest.TestCase):
    def test_workloads_and_independent_variant_plans(self):
        expected = {
            "pilot.json": (1, 26, 2600),
            "full_k1.json": (9, 4680, 14040000),
            "full_k3.json": (9, 14040, 42120000),
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, (pairs, simulations, cases) in expected.items():
                output = root / name
                report = prepare_jobs(HERE / "configs" / name, output)
                self.assertEqual((report["paired_job_count"], report["simulations"], report["requested_cases"]),
                                 (pairs, simulations, cases))
                for variant, has_gateway in (("with_gateway", True), ("without_gateway", False)):
                    manifest = json.loads((output / variant / "jobs.json").read_text())
                    self.assertEqual(manifest["job_count"], pairs)
                    plan = json.loads((output / variant / manifest["jobs"][0]["plan"]).read_text())
                    self.assertEqual("GW" in plan["parameter_groups"], has_gateway)

    def test_missing_and_changed_paired_manifests_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            jobs = root / "jobs"
            prepare_jobs(HERE / "configs" / "pilot.json", jobs)
            with self.assertRaises(FileNotFoundError):
                validate_pairs(jobs, root / "results")
            path = jobs / "without_gateway" / "jobs.json"
            manifest = json.loads(path.read_text())
            manifest["jobs"].append(manifest["jobs"][0])
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "manifest changed"):
                validate_pairs(jobs, root / "results")
            paired_path = jobs / "paired_jobs.json"
            paired = json.loads(paired_path.read_text())
            paired["variants"]["without_gateway"]["sha256"] = sha256(path)
            paired_path.write_text(json.dumps(paired), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate paired jobs"):
                validate_pairs(jobs, root / "results")


if __name__ == "__main__":
    unittest.main()
