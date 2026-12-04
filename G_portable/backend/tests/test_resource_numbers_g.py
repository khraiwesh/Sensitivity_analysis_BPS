import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
from src.simulation_pipeline.convert_samples.convert_resource_numbers_g import (
    convert_resource_numbers_g,
    resource_quantity_diagnostics,
)
from src.simulation_pipeline.extract_parameters.extract_resource_numbers import (
    extract_resource_numbers,
)


def _resource_table(amounts):
    return pd.DataFrame(
        [
            {
                "name": f"rn_{index}",
                "resource_id": f"r{index}",
                "baseline_amount": amount,
            }
            for index, amount in enumerate(amounts, start=1)
        ]
    )


def _merged_resource_parameters(resource_table):
    return pd.DataFrame(
        {
            "name": resource_table["name"].tolist(),
            "type": ["resource_number"] * len(resource_table),
            "groups": ["Resource Numbers"] * len(resource_table),
        }
    )


def _resource_calendar_tables(resource_table, hours):
    base_calendar = pd.DataFrame(
        [
            {
                "slot_id": slot_id,
                "beginTime": "00:00:00",
                "endTime": "01:00:00",
            }
            for slot_id in range(1, max(hours) + 1)
        ]
    )
    calendar_rows = []
    converted_rows = []
    for row, duration in zip(resource_table.itertuples(index=False), hours):
        name = f"cal_{row.resource_id}"
        slots = list(range(1, duration + 1))
        calendar_rows.append(
            {
                "name": name,
                "resource_id": row.resource_id,
                "working_hours": duration,
                "slots": slots,
            }
        )
        for sample in range(4):
            converted_rows.append(
                {
                    "name": name,
                    "sample": sample,
                    "value": duration,
                    "slots": slots,
                }
            )
    return (
        pd.DataFrame(calendar_rows),
        pd.DataFrame(converted_rows),
        base_calendar,
    )


class ResourceNumbersConfigurationGTests(unittest.TestCase):
    def test_extracts_and_validates_baseline_amounts(self):
        extracted = extract_resource_numbers(
            {
                "resource_profiles": [
                    {
                        "resource_list": [
                            {"id": "r1", "amount": 2},
                            {"id": "r2", "amount": 1},
                        ]
                    }
                ]
            }
        )
        self.assertEqual(extracted["baseline_amount"].tolist(), [2, 1])
        with self.assertRaisesRegex(ValueError, "positive integer"):
            extract_resource_numbers(
                {
                    "resource_profiles": [
                        {"resource_list": [{"id": "r1", "amount": 0}]}
                    ]
                }
            )

    def test_resource_magnitude_and_allocation_seed_are_independent(self):
        settings = ConfigurationGMagnitudes.from_mapping(
            {
                "trd_f": 0.2,
                "ad_f": 0.2,
                "rc_f": 0.2,
                "ac_f": 0.2,
                "gateway_aitchison_step": 0.23,
                "resource_quantity_f": 0.3,
                "resource_allocation_seed": 71,
            }
        )
        self.assertEqual(settings.resource_quantity_f, 0.3)
        self.assertEqual(settings.resource_allocation_seed, 71)
        defaults = ConfigurationGMagnitudes.from_mapping(
            {
                "trd_f": 0.2,
                "ad_f": 0.2,
                "rc_f": 0.2,
                "ac_f": 0.2,
                "gateway_aitchison_step": 0.23,
            }
        )
        self.assertEqual(defaults.resource_quantity_f, 0.2)
        self.assertEqual(defaults.resource_allocation_seed, 0)
        with self.assertRaisesRegex(ValueError, "resource_quantity_f"):
            ConfigurationGMagnitudes.from_mapping(
                {
                    "trd_f": 0.2,
                    "ad_f": 0.2,
                    "rc_f": 0.2,
                    "ac_f": 0.2,
                    "gateway_aitchison_step": 0.23,
                    "resource_quantity_f": 1.1,
                }
            )

    def test_heterogeneous_quantities_recover_baseline_and_respect_bounds(self):
        baseline = _resource_table([1, 2, 4, 3])
        merged = _merged_resource_parameters(baseline)
        inputs = np.tile(np.array([0.05, 0.35, 0.65, 0.95])[:, None], (1, 4))

        converted = convert_resource_numbers_g(
            samples=inputs,
            merged_parameters=merged,
            resource_numbers=baseline,
            max_increase=0.3,
            allocation_seed=1,
        )
        amounts = converted.pivot(index="sample", columns="name", values="value")[
            baseline["name"].tolist()
        ].to_numpy()
        totals = amounts.sum(axis=1)

        np.testing.assert_array_equal(amounts[0], [1, 2, 4, 3])
        np.testing.assert_array_equal(totals, [10, 11, 12, 13])
        self.assertTrue(np.all(amounts >= np.array([1, 2, 4, 3])))
        self.assertTrue(np.all(np.diff(amounts, axis=0) >= 0))
        self.assertTrue(np.all((totals - 10) / 10 <= 0.3))
        self.assertEqual(int(totals[-1] - totals[0]), 3)

    def test_allocation_order_is_reproducible_and_seed_specific(self):
        baseline = _resource_table([1, 2, 4, 3])
        merged = _merged_resource_parameters(baseline)
        inputs = np.tile(np.array([0.05, 0.35, 0.65, 0.95])[:, None], (1, 4))

        def result(seed):
            return convert_resource_numbers_g(
                samples=inputs,
                merged_parameters=merged,
                resource_numbers=baseline,
                max_increase=0.3,
                allocation_seed=seed,
            )

        first = result(0)
        repeated = result(0)
        different = result(1)
        pd.testing.assert_frame_equal(first, repeated)
        first_final = first.loc[first["sample"] == 3, "value"].to_numpy()
        other_final = different.loc[different["sample"] == 3, "value"].to_numpy()
        self.assertFalse(np.array_equal(first_final, other_final))

    def test_small_model_diagnostics_report_frozen_levels_and_hours(self):
        baseline = _resource_table([1, 1])
        merged = _merged_resource_parameters(baseline)
        inputs = np.tile(np.array([0.05, 0.35, 0.65, 0.95])[:, None], (1, 2))
        converted = convert_resource_numbers_g(
            samples=inputs,
            merged_parameters=merged,
            resource_numbers=baseline,
            max_increase=0.2,
            allocation_seed=5,
        )
        calendars, converted_calendars, base_calendar = _resource_calendar_tables(
            baseline, [2, 3]
        )
        diagnostics = resource_quantity_diagnostics(
            resource_numbers=baseline,
            resource_numbers_converted=converted,
            resource_calendars=calendars,
            resource_calendars_converted=converted_calendars,
            base_calendar=base_calendar,
            max_increase=0.2,
            allocation_seed=5,
            num_levels=4,
        )
        self.assertEqual(diagnostics["status"], "frozen")
        self.assertTrue(diagnostics["insufficient_integer_levels"])
        self.assertEqual(diagnostics["maximum_additional_instances"], 0)
        self.assertEqual(diagnostics["baseline_scheduled_hours_per_week"], 5.0)
        for row in diagnostics["samples"]:
            self.assertEqual(row["additional_instances"], 0)
            self.assertEqual(row["proportion_resource_entries_modified"], 0.0)
            self.assertEqual(row["resource_quantity_added_hours_per_week"], 0.0)

    def test_small_integer_domain_is_reported_as_coarse(self):
        baseline = _resource_table([1, 1, 1, 1, 1])
        merged = _merged_resource_parameters(baseline)
        inputs = np.tile(np.array([0.05, 0.35, 0.65, 0.95])[:, None], (1, 5))
        converted = convert_resource_numbers_g(
            samples=inputs,
            merged_parameters=merged,
            resource_numbers=baseline,
            max_increase=0.4,
            allocation_seed=5,
        )
        calendars, converted_calendars, base_calendar = _resource_calendar_tables(
            baseline, [1, 1, 1, 1, 1]
        )
        diagnostics = resource_quantity_diagnostics(
            resource_numbers=baseline,
            resource_numbers_converted=converted,
            resource_calendars=calendars,
            resource_calendars_converted=converted_calendars,
            base_calendar=base_calendar,
            max_increase=0.4,
            allocation_seed=5,
            num_levels=4,
        )
        self.assertEqual(diagnostics["realized_total_amount_levels"], [5, 6, 7])
        self.assertEqual(diagnostics["status"], "coarse")
        self.assertTrue(diagnostics["insufficient_integer_levels"])

    def test_diagnostics_measure_hours_and_modified_resource_proportion(self):
        baseline = _resource_table([1, 2, 4, 3])
        merged = _merged_resource_parameters(baseline)
        inputs = np.tile(np.array([0.05, 0.35, 0.65, 0.95])[:, None], (1, 4))
        converted = convert_resource_numbers_g(
            samples=inputs,
            merged_parameters=merged,
            resource_numbers=baseline,
            max_increase=0.3,
            allocation_seed=1,
        )
        calendars, converted_calendars, base_calendar = _resource_calendar_tables(
            baseline, [1, 2, 3, 4]
        )
        diagnostics = resource_quantity_diagnostics(
            resource_numbers=baseline,
            resource_numbers_converted=converted,
            resource_calendars=calendars,
            resource_calendars_converted=converted_calendars,
            base_calendar=base_calendar,
            max_increase=0.3,
            allocation_seed=1,
            num_levels=4,
        )
        final = converted.pivot(index="sample", columns="name", values="value")[
            baseline["name"].tolist()
        ].to_numpy()
        expected_added_hours = (final[-1] - np.array([1, 2, 4, 3])) @ np.array(
            [1, 2, 3, 4]
        )
        final_diagnostic = diagnostics["samples"][-1]
        self.assertEqual(
            final_diagnostic["resource_quantity_added_hours_per_week"],
            float(expected_added_hours),
        )
        self.assertAlmostEqual(
            final_diagnostic["proportion_resource_entries_modified"],
            np.count_nonzero(final[-1] != [1, 2, 4, 3]) / 4,
        )
        self.assertEqual(diagnostics["status"], "adequate")


if __name__ == "__main__":
    unittest.main()
