import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.sensitivity_analysis.sobol_analysis import sobol_analysis
from src.simulation_pipeline.configuration_g import (
    ConfigurationGMagnitudes,
    gateway_balance_parameter_rows,
    gateway_probabilities_from_ilr,
    helmert_ilr_basis,
)
from src.simulation_pipeline.run_simulation_pipeline import run_simulation_pipeline
from src.simulation_pipeline.sampling.morris_sampling import morris_sampling
from src.simulation_pipeline.sampling.sobol_sampling import sobol_sampling


GROUPS = [
    "Gateways",
    "Tasks and Resources Distributions",
    "Arrival Calendar",
    "Resource Calendars",
    "Arrival Distribution",
    "Resource Numbers",
]


def _scalar_group_parameters():
    return pd.DataFrame(
        [
            {"name": group, "type": f"type_{index}", "groups": group}
            for index, group in enumerate(GROUPS)
        ]
    )


def _analyze(problem, samples, response, *, second_order=False):
    results = pd.DataFrame(
        {
            "sample_id": np.arange(len(response)),
            "num_cases": 3000,
            "avg": response,
        }
    )
    return sobol_analysis(
        "avg",
        results,
        problem,
        second_order,
        100,
        [3000],
        len(samples),
    )


class ConfigurationGSobolTests(unittest.TestCase):
    def test_grouped_sobol_recovers_additive_analytic_indices(self):
        samples, problem, _ = sobol_sampling(
            _scalar_group_parameters(),
            n_samples=2048,
            calc_second_order=False,
            seed=100,
            is_groups=True,
        )
        coefficients = np.arange(1.0, 7.0)
        response = (samples - 0.5) @ coefficients

        first_total, second = _analyze(problem, samples, response)
        expected = coefficients**2 / np.sum(coefficients**2)
        observed = first_total.set_index("group").loc[GROUPS]

        self.assertIsNone(second)
        np.testing.assert_allclose(observed["S1"], expected, atol=0.025)
        np.testing.assert_allclose(observed["ST"], expected, atol=0.025)
        self.assertTrue(np.isfinite(observed[["S1_conf", "ST_conf"]]).all().all())

    def test_grouped_sobol_recovers_analytic_interaction_indices(self):
        samples, problem, _ = sobol_sampling(
            _scalar_group_parameters(),
            n_samples=4096,
            calc_second_order=True,
            seed=100,
            is_groups=True,
        )
        z = samples - 0.5
        variance_per_input = 0.9**2 / 12.0
        response = z[:, 0] + 2.0 * z[:, 1] + 3.0 * z[:, 0] * z[:, 1]
        total_variance = (
            5.0 * variance_per_input + 9.0 * variance_per_input**2
        )
        expected_first = np.array(
            [
                variance_per_input / total_variance,
                4.0 * variance_per_input / total_variance,
                0.0,
                0.0,
                0.0,
                0.0,
            ]
        )
        expected_total = expected_first.copy()
        interaction = 9.0 * variance_per_input**2 / total_variance
        expected_total[:2] += interaction

        first_total, second = _analyze(
            problem, samples, response, second_order=True
        )
        observed = first_total.set_index("group").loc[GROUPS]
        np.testing.assert_allclose(observed["S1"], expected_first, atol=0.025)
        np.testing.assert_allclose(observed["ST"], expected_total, atol=0.025)

        pair = second[
            (second["group_i"] == GROUPS[0])
            & (second["group_j"] == GROUPS[1])
        ]
        self.assertEqual(len(pair), 1)
        self.assertAlmostEqual(float(pair.iloc[0]["S2"]), interaction, delta=0.035)
        other_pairs = second.drop(index=pair.index)
        self.assertTrue((other_pairs["S2"].abs() < 0.035).all())

    def test_saltelli_exchanges_all_gateway_coordinates_as_one_group(self):
        parameters = pd.DataFrame(
            [
                {"name": f"gateway_{index}", "type": "gateway", "groups": "Gateways"}
                for index in range(3)
            ]
            + [
                {
                    "name": group,
                    "type": f"type_{index}",
                    "groups": group,
                }
                for index, group in enumerate(GROUPS[1:], start=1)
            ]
        )
        samples, problem, _ = sobol_sampling(
            parameters,
            n_samples=16,
            calc_second_order=False,
            seed=100,
            is_groups=True,
        )
        gateway_columns = np.flatnonzero(
            np.asarray(problem["groups"], dtype=object) == "Gateways"
        )
        self.assertEqual(samples.shape, (16 * (len(GROUPS) + 2), 8))

        rows_per_base = len(GROUPS) + 2
        for base_index in range(16):
            start = base_index * rows_per_base
            row_a = samples[start]
            row_b = samples[start + rows_per_base - 1]
            gateway_hybrid = samples[start + 1]
            np.testing.assert_array_equal(
                gateway_hybrid[gateway_columns], row_b[gateway_columns]
            )
            other_columns = np.setdiff1d(
                np.arange(samples.shape[1]), gateway_columns
            )
            np.testing.assert_array_equal(
                gateway_hybrid[other_columns], row_a[other_columns]
            )
            for group_index, group in enumerate(GROUPS[1:], start=1):
                group_columns = np.flatnonzero(
                    np.asarray(problem["groups"], dtype=object) == group
                )
                hybrid = samples[start + 1 + group_index]
                np.testing.assert_array_equal(
                    hybrid[group_columns], row_b[group_columns]
                )
                np.testing.assert_array_equal(
                    hybrid[np.setdiff1d(np.arange(samples.shape[1]), group_columns)],
                    row_a[np.setdiff1d(np.arange(samples.shape[1]), group_columns)],
                )

    def test_gateway_endpoint_displacement_matches_linear_ilr_calibration(self):
        gateways = pd.DataFrame(
            {
                "gateway_id": ["g1", "g1", "g1"],
                "value": [0.2, 0.3, 0.5],
            }
        )
        gateway_parameters = gateway_balance_parameter_rows(gateways)
        scalar_parameters = _scalar_group_parameters().iloc[1:].copy()
        parameters = pd.concat(
            [gateway_parameters, scalar_parameters], ignore_index=True
        )
        low = np.full((1, len(parameters)), 0.5)
        high = low.copy()
        gateway_columns = np.flatnonzero(
            parameters["type"].astype(str).eq("gateway").to_numpy()
        )
        low[:, gateway_columns] = 0.05
        high[:, gateway_columns] = 0.95
        kwargs = {
            "merged_parameters": parameters,
            "gateways": gateways,
            "aitchison_step": 0.23,
            "morris_delta": 0.6,
        }
        low_probabilities = gateway_probabilities_from_ilr(low, **kwargs)[0]
        high_probabilities = gateway_probabilities_from_ilr(high, **kwargs)[0]
        basis = helmert_ilr_basis(3)
        endpoint_distance = np.linalg.norm(
            basis.T @ np.log(high_probabilities)
            - basis.T @ np.log(low_probabilities)
        )

        self.assertAlmostEqual(endpoint_distance, 0.9 / 0.6 * 0.23, places=12)

    def test_gateway_structural_zero_is_preserved(self):
        gateways = pd.DataFrame(
            {
                "gateway_id": ["g1", "g1", "g1"],
                "value": [0.7, 0.3, 0.0],
            }
        )
        gateway_parameters = gateway_balance_parameter_rows(gateways)
        parameters = pd.concat(
            [gateway_parameters, _scalar_group_parameters().iloc[1:]],
            ignore_index=True,
        )
        samples = np.full((2, len(parameters)), 0.5)
        samples[0, 0] = 0.05
        samples[1, 0] = 0.95

        probabilities = gateway_probabilities_from_ilr(
            samples,
            parameters,
            gateways,
            aitchison_step=0.23,
            morris_delta=0.6,
        )

        np.testing.assert_array_equal(probabilities[:, 2], np.zeros(2))
        np.testing.assert_allclose(probabilities.sum(axis=1), 1.0, atol=1e-12)
        self.assertTrue(np.all(probabilities[:, :2] > 0.0))

    def test_configuration_g_sobol_requires_reference_morris_step(self):
        settings = ConfigurationGMagnitudes(
            trd_f=0.2,
            ad_f=0.2,
            rc_f=0.2,
            ac_f=0.2,
            gateway_aitchison_step=0.23,
        )
        with self.assertRaisesRegex(ValueError, "persisted reference Morris"):
            run_simulation_pipeline(
                bpmn_path="unused.bpmn",
                json_path="unused.json",
                is_sobol=True,
                is_groups=True,
                is_gateway=True,
                is_arrival_distribution=True,
                is_arrival_calendar=True,
                is_tasks_resources=True,
                is_resource_calendars=True,
                is_resource_numbers=True,
                n_samples=16,
                replication_runs=1,
                cases_list=[1],
                simulation_results_folder="unused-output",
                configuration_mode="G",
                configuration_g=settings,
                generate_only=True,
            )

    def test_legacy_sampling_wrappers_match_salib(self):
        from SALib.sample import morris as salib_morris
        from SALib.sample import sobol as salib_sobol

        parameters = pd.DataFrame(
            [
                {"name": "x", "type": "task_resource", "groups": "Tasks"},
                {"name": "y", "type": "resource_calendar", "groups": "Calendars"},
            ]
        )
        sobol_samples, sobol_problem, _ = sobol_sampling(
            parameters,
            n_samples=32,
            calc_second_order=False,
            seed=100,
            is_groups=True,
        )
        np.testing.assert_array_equal(
            sobol_samples,
            salib_sobol.sample(
                sobol_problem,
                N=32,
                calc_second_order=False,
                seed=100,
            ),
        )

        morris_samples, morris_problem, _ = morris_sampling(
            parameters,
            n_trajectories=8,
            num_levels=4,
            local_optimization=True,
            seed=100,
            is_groups=True,
        )
        np.testing.assert_array_equal(
            morris_samples,
            salib_morris.sample(
                morris_problem,
                N=8,
                num_levels=4,
                optimal_trajectories=None,
                local_optimization=True,
                seed=100,
            ),
        )


if __name__ == "__main__":
    unittest.main()
