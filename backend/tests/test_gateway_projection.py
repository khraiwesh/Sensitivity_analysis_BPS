import unittest
import json
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
from SALib.sample.morris import sample

from src.sensitivity_analysis.morris_analysis import _grouped_elementary_effect_statistics
from src.simulation_pipeline.sampling.gateway_projection import project_without_gateway
from src.simulation_pipeline.sampling.run_sampling import run_sampling
from src.simulation_pipeline.simulation.recovery_records import digest, read_record


class GatewayProjectionTests(unittest.TestCase):
    def setUp(self):
        self.problem = {
            "num_vars": 7,
            "names": ["gw1", "gw2", "trd", "ac", "rc", "ad", "rn"],
            "bounds": [[0.05, 0.95]] * 7,
            "groups": ["Gateways", "Gateways", "TRD", "AC", "RC", "AD", "RN"],
        }
        self.source = sample(self.problem, N=4, num_levels=4, seed=100)

    def test_projection_preserves_every_shared_step_and_mapping(self):
        problem, projected, retained = project_without_gateway(self.problem, self.source, 4)
        self.assertEqual(projected.shape, (24, 5))
        np.testing.assert_array_equal(projected, self.source[retained, 2:])
        self.assertEqual(problem["gateway_projection"]["source_sample_ids"], retained)
        self.assertEqual(len(problem["gateway_projection"]["gateway_steps"]), 4)
        weights = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        effects = _grouped_elementary_effect_statistics(problem, projected, projected @ weights, 4)
        for group, weight in zip(problem["groups"], weights):
            self.assertAlmostEqual(effects[group]["mu_star"], 0.9 * weight)

    def test_rejects_bad_grid_and_invalid_trajectory(self):
        bad = self.source.copy()
        bad[0, 2] = 0.2
        with self.assertRaisesRegex(ValueError, "grid"):
            project_without_gateway(self.problem, bad, 4)
        bad = self.source.copy()
        bad[1] = bad[0]
        with self.assertRaisesRegex(ValueError, "elementary step"):
            project_without_gateway(self.problem, bad, 4)

    def test_sampling_matches_shared_coordinates_and_expansion(self):
        gateways = pd.DataFrame(
            [("g1", "g", "p1", 0.6), ("g2", "g", "p2", 0.4)],
            columns=["name", "gateway_id", "path_id", "value"],
        ).assign(type="gateway", vis_name="Gateway")
        tables = {"gateways": gateways}
        for key, name, kind in [
            ("tasks_resources", "tr", "task_resource"),
            ("arrival_calendar", "ac", "arrival_calendar"),
            ("resource_calendars", "rc", "resource_calendar"),
            ("arrival_distribution", "ad", "arrival_dist"),
            ("resource_numbers", "rn", "resource_number"),
        ]:
            tables[key] = pd.DataFrame([(name, name, kind)], columns=["name", "vis_name", "type"])
        kwargs = dict(
            is_sobol=False, is_groups=True, is_arrival_distribution=True,
            is_arrival_calendar=True, is_tasks_resources=True, is_resource_calendars=True,
            is_resource_numbers=True, n_trajectories=2, num_levels=4, seed=100,
            configuration_mode="G",
            configuration_g={"trd_f": 0.2, "ad_f": 0.2, "rc_f": 0.2, "ac_f": 0.2,
                             "gateway_aitchison_step": 0.23, "resource_quantity_f": 0.2,
                             "resource_allocation_seed": 7},
        )
        full_parameters, full_problem, full, full_expanded = run_sampling(tables, is_gateway=True, **kwargs)
        shared_parameters, shared_problem, shared, expanded = run_sampling(tables, is_gateway=False, **kwargs)
        retained = shared_problem["gateway_projection"]["source_sample_ids"]
        expected_problem, expected, _ = project_without_gateway(full_problem, full, 4)
        self.assertEqual(shared_problem, expected_problem)
        np.testing.assert_array_equal(shared, expected)
        shared_columns = full_parameters["type"].ne("gateway").to_numpy()
        np.testing.assert_array_equal(expanded, full_expanded[retained][:, shared_columns])
        self.assertNotIn("gateway", set(shared_parameters["type"]))

    def test_gateway_selection_prevents_incompatible_record_reuse(self):
        payload = {
            "identity": {"plan": {"parameter_groups": ["TRD", "AD", "RC", "AC", "RN", "GW"]}},
            "runtime_seconds": 1.0,
            "result": {},
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "record.json"
            path.write_text(json.dumps({"schema_version": 1, "status": "completed",
                                        "payload": payload, "sha256": digest(payload)}))
            expected = {"plan": {"parameter_groups": ["TRD", "AD", "RC", "AC", "RN"]}}
            with self.assertRaisesRegex(ValueError, "inputs are incompatible"):
                read_record(path, expected)


if __name__ == "__main__":
    unittest.main()
