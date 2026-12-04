import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from SALib.sample import morris as morris_sample

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.sensitivity_analysis.morris_analysis import morris_analysis
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis


class GroupedMorrisStatisticsTests(unittest.TestCase):
    def test_direction_aware_effects_match_salib_for_scalar_groups(self):
        groups = [
            "Gateways",
            "Gateways",
            "Gateways",
            "Tasks and Resources Distributions",
            "Arrival Calendar",
            "Resource Calendars",
            "Arrival Distribution",
            "Resource Numbers",
        ]
        problem = {
            "num_vars": len(groups),
            "names": [f"x{index}" for index in range(len(groups))],
            "bounds": [[0.05, 0.95]] * len(groups),
            "groups": groups,
        }
        samples = morris_sample.sample(problem, N=20, num_levels=4, seed=100)
        coefficients = np.array([0.8, -0.5, 1.2, 1.0, -2.0, 0.4, 1.5, -1.3])
        outputs = samples @ coefficients
        process_kpis = pd.DataFrame(
            {
                "num_cases": 3000,
                "sample_id": np.arange(len(outputs)),
                "avg": outputs,
            }
        )

        result = morris_analysis(
            stat_type="avg",
            df_output_metric=process_kpis,
            problem=problem,
            samples=samples,
            conf_level=0.95,
            num_levels=4,
            seed=100,
            cases_list=[3000],
            expected_total_samples=len(outputs),
        )

        self.assertEqual(set(result["name"]), set(groups))
        self.assertFalse(any(column.startswith("group_ee_") for column in result.columns))
        gateway = result.loc[result["name"] == "Gateways"].iloc[0]
        self.assertTrue(np.isnan(gateway["mu"]))
        self.assertTrue(np.isnan(gateway["sigma"]))
        self.assertTrue(np.isfinite(gateway["mu_star"]))

        trajectory_size = len(set(groups)) + 1
        input_trajectories = samples.reshape(20, trajectory_size, len(groups))
        output_trajectories = outputs.reshape(20, trajectory_size)
        delta = 4 / (2 * (4 - 1))
        effects_by_group = {group: [] for group in set(groups)}
        directions = set()
        for inputs, values in zip(input_trajectories, output_trajectories):
            for step in range(trajectory_size - 1):
                changed_columns = np.flatnonzero(
                    np.abs(inputs[step + 1] - inputs[step]) > 1e-12
                )
                changed_groups = {groups[index] for index in changed_columns}
                self.assertEqual(len(changed_groups), 1)
                group = changed_groups.pop()
                output_change = values[step + 1] - values[step]
                if len(changed_columns) == 1:
                    input_change = (
                        inputs[step + 1, changed_columns[0]]
                        - inputs[step, changed_columns[0]]
                    )
                    directions.add(int(np.sign(input_change)))
                    effects_by_group[group].append(
                        output_change / (np.sign(input_change) * delta)
                    )
                else:
                    effects_by_group[group].append(abs(output_change) / delta)

        self.assertEqual(directions, {-1, 1})
        for row in result.itertuples(index=False):
            effects = np.asarray(effects_by_group[row.name], dtype=float)
            self.assertAlmostEqual(row.mu_star, float(np.mean(np.abs(effects))))
            if row.name == "Gateways":
                continue
            self.assertAlmostEqual(row.mu, float(np.mean(effects)))
            self.assertAlmostEqual(row.sigma, float(np.std(effects, ddof=1)))

    def test_saved_morris_results_explain_sigma_without_trajectory_order_metric(self):
        groups = ["Gateways", "Gateways", "TRD", "AD", "RC", "AC", "RN"]
        problem = {
            "num_vars": len(groups),
            "names": [f"x{index}" for index in range(len(groups))],
            "bounds": [[0.05, 0.95]] * len(groups),
            "groups": groups,
        }
        samples = morris_sample.sample(problem, N=20, num_levels=4, seed=100)
        outputs = samples @ np.arange(1, len(groups) + 1, dtype=float)
        process_kpis = pd.DataFrame(
            {
                "num_cases": 3000,
                "sample_id": np.arange(len(outputs)),
                "metric": "cycle_time",
                "min": outputs,
                "max": outputs,
                "avg": outputs,
                "total": outputs,
            }
        )
        sa_config = {
            "problem": problem,
            "is_sobol": False,
            "is_groups": True,
            "cases_list": [3000],
            "samples": samples.tolist(),
            "conf_level": 0.95,
            "num_levels": 4,
            "seed": 100,
            "expected_total_samples": len(outputs),
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_folder = Path(temp_dir) / "morris_results"
            summary = run_sensitivity_analysis(
                kpi="cycle_time",
                stat_type="avg",
                process_kpis=process_kpis,
                sa_config=sa_config,
                output_folder=output_folder,
            )
            saved_user_config = json.loads(
                (output_folder / "user_config.json").read_text(encoding="utf-8")
            )

        self.assertIn("morris_statistic_notes", summary)
        self.assertIn("morris_statistic_notes", saved_user_config)
        self.assertNotIn("group_ee_sigma", str(saved_user_config))
        self.assertIn("N/A", saved_user_config["morris_statistic_notes"]["multi_variable_groups"])


if __name__ == "__main__":
    unittest.main()
