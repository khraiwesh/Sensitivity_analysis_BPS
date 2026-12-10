import sys
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np
from SALib.analyze import sobol as analyze
from SALib.sample import sobol as sample

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] /
                       "experiments" / "EXP03_morris_vs_sobol"))
from src.simulation_pipeline.sampling.sobol_gateway_projection import (
    project_sobol_without_gateway,
)
import validate_matched_design


def problem():
    groups = ["Gateways", "Gateways", "shared0", "shared0",
              "shared1", "shared2", "shared3", "shared4"]
    return {"num_vars": len(groups), "names": [f"x{i}" for i in range(len(groups))],
            "bounds": [[0.05, 0.95]] * len(groups), "groups": groups}


class ProjectedSobolTests(unittest.TestCase):
    def test_projection_preserves_saltelli_blocks_and_rejects_bad_hybrid(self):
        source = problem()
        matrix = sample.sample(source, 16, calc_second_order=False, seed=100)
        projected, rows, ids = project_sobol_without_gateway(source, matrix)
        self.assertEqual(rows.shape, (16 * 7, 6))
        np.testing.assert_array_equal(rows, matrix[np.ix_(ids, range(2, 8))])
        self.assertEqual(projected["groups"],
                         ["shared0", "shared0", "shared1", "shared2", "shared3", "shared4"])
        bad = matrix.copy()
        bad[1, 2] += 0.001
        with self.assertRaisesRegex(ValueError, "hybrid"):
            project_sobol_without_gateway(source, bad)
        with self.assertRaisesRegex(ValueError, "first/total"):
            project_sobol_without_gateway(source, matrix, calc_second_order=True)

    def test_additive_interaction_and_irrelevant_group_against_independent_design(self):
        source = problem()
        matrix = sample.sample(source, 4096, calc_second_order=False, seed=100)
        projected, rows, _ = project_sobol_without_gateway(source, matrix)
        independent = sample.sample(projected, 4096, calc_second_order=False, seed=200)

        def response(x):
            z = x - 0.5
            return z[:, 0] + z[:, 1] + 2 * z[:, 2] + 3 * z[:, 3] * z[:, 4]

        v = 0.9**2 / 12
        total = 6 * v + 9 * v**2
        expected_first = np.array([2 * v, 4 * v, 0, 0, 0]) / total
        expected_total = np.array([2 * v, 4 * v, 9 * v**2, 9 * v**2, 0]) / total
        estimates = []
        for design in (rows, independent):
            result = analyze.analyze(projected, response(design),
                                     calc_second_order=False, seed=100)
            np.testing.assert_allclose(result["S1"], expected_first, atol=0.025)
            np.testing.assert_allclose(result["ST"], expected_total, atol=0.025)
            estimates.append(result)
        for key in ("S1", "ST"):
            uncertainty = np.sqrt(estimates[0][key + "_conf"]**2 +
                                  estimates[1][key + "_conf"]**2)
            self.assertTrue(np.all(np.abs(estimates[0][key] - estimates[1][key])
                                   <= 2 * uncertainty + 0.005))

    def test_constant_response_has_undefined_indices(self):
        source = problem()
        matrix = sample.sample(source, 16, calc_second_order=False, seed=100)
        projected, rows, _ = project_sobol_without_gateway(source, matrix)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            result = analyze.analyze(projected, np.ones(len(rows)), calc_second_order=False)
        self.assertTrue(np.isnan(result["S1"]).all())
        self.assertTrue(np.isnan(result["ST"]).all())

    def test_matched_validator_rejects_changed_gateway_and_shared_config(self):
        source = problem()
        matrix = sample.sample(source, 4, calc_second_order=False, seed=100)
        projected, rows, ids = project_sobol_without_gateway(source, matrix)
        design_a = {"problem": source, "samples": matrix.tolist()}
        design_b = {"problem": projected, "samples": rows.tolist()}
        baseline = [{"gateway_id": "g", "probabilities": [0.2, 0.8]}]
        configs_a = {
            str(i): {"gateway_branching_probabilities": [], "shared": row[2:].tolist()}
            for i, row in enumerate(matrix)
        }
        configs_b = {
            str(i): {"gateway_branching_probabilities": baseline, "shared": row.tolist()}
            for i, row in enumerate(rows)
        }

        def fake_read(path):
            if Path(path).name == "baseline.json":
                return {"gateway_branching_probabilities": baseline}
            return design_a if Path(path).parents[1].name == "a" else design_b

        def fake_configs(root):
            return configs_a if root.name == "a" else configs_b

        with patch.object(validate_matched_design, "read", side_effect=fake_read), \
             patch.object(validate_matched_design, "configurations", side_effect=fake_configs):
            result = validate_matched_design.validate("a", "b", "baseline.json")
            self.assertEqual(result["matched_shared_configurations"], len(ids))
            configs_b["0"]["gateway_branching_probabilities"] = []
            with self.assertRaisesRegex(ValueError, "Gateway baseline"):
                validate_matched_design.validate("a", "b", "baseline.json")
            configs_b["0"]["gateway_branching_probabilities"] = baseline
            configs_b["0"]["shared"] = []
            with self.assertRaisesRegex(ValueError, "Shared configuration"):
                validate_matched_design.validate("a", "b", "baseline.json")


if __name__ == "__main__":
    unittest.main()
