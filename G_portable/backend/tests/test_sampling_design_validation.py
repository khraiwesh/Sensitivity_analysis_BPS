import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.simulation_pipeline.sampling.design_validation import (
    assert_sampling_design_matches,
)


class SamplingDesignValidationTests(unittest.TestCase):
    def setUp(self):
        self.problem = {
            "num_vars": 2,
            "names": ["x", "y"],
            "bounds": [[0.05, 0.95], [0.05, 0.95]],
            "groups": ["A", "B"],
        }
        self.samples = np.array([[0.05, 0.65], [0.65, 0.65], [0.65, 0.05]])
        self.temp_dir = tempfile.TemporaryDirectory()
        self.design_path = Path(self.temp_dir.name) / "sa_config.json"
        self.design_path.write_text(
            json.dumps(
                {"problem": self.problem, "samples": self.samples.tolist()}
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_accepts_exact_persisted_problem_and_matrix(self):
        assert_sampling_design_matches(
            self.problem, self.samples.copy(), self.design_path
        )

    def test_rejects_problem_mismatch(self):
        problem = dict(self.problem, num_vars=3)
        with self.assertRaisesRegex(RuntimeError, "problem definition"):
            assert_sampling_design_matches(problem, self.samples, self.design_path)

    def test_rejects_matrix_mismatch(self):
        samples = self.samples.copy()
        samples[0, 0] += 1e-15
        with self.assertRaisesRegex(RuntimeError, "sample matrix"):
            assert_sampling_design_matches(self.problem, samples, self.design_path)


if __name__ == "__main__":
    unittest.main()
