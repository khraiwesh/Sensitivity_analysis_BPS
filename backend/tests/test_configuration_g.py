import math
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from pix_framework.statistics.distribution import DurationDistribution

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from src.simulation_pipeline.configuration_g import (
    ConfigurationGMagnitudes,
    calendar_feasibility_diagnostics,
    gateway_balance_parameter_rows,
    gateway_probabilities_from_ilr,
    grouped_morris_step_delta,
    helmert_ilr_basis,
)
from src.simulation_pipeline.convert_samples.convert_arrival_calendar import (
    convert_arrival_calendar,
)
from src.simulation_pipeline.convert_samples.convert_gateways import convert_gateways
from src.simulation_pipeline.convert_samples.convert_resource_calendars import (
    convert_resource_calendars,
)
from src.simulation_pipeline.convert_samples.restriction_utils import (
    scale_distribution_params,
)
from src.simulation_pipeline.convert_samples.write_converted_samples import (
    apply_sampled_values,
    slots_to_periods,
)
from src.simulation_pipeline.extract_parameters.extract_arrival_distribution import (
    extract_arrival_distribution,
)
from src.simulation_pipeline.extract_parameters.extract_parameters import (
    extract_parameters,
)
from src.simulation_pipeline.extract_parameters.build_base_calendar import (
    build_calendar_with_neighbors,
    infer_calendar_resolution_minutes,
)
from src.simulation_pipeline.extract_parameters.extract_arrival_calendar import (
    compute_peel_order_for_slots,
)
from src.simulation_pipeline.extract_parameters.extract_resource_calendars import (
    make_resource_peel_order,
)
from src.simulation_pipeline.extract_parameters.extract_tasks_resources import (
    extract_tasks_resources,
)
from src.simulation_pipeline.sampling.morris_sampling import morris_sampling
from src.simulation_pipeline.sampling.run_sampling import run_sampling


def _gateway_fixture():
    return pd.DataFrame(
        [
            ("b1", "g_binary_1", "p1", 0.3),
            ("b2", "g_binary_1", "p2", 0.7),
            ("t1", "g_ternary", "p1", 0.2),
            ("t2", "g_ternary", "p2", 0.3),
            ("t3", "g_ternary", "p3", 0.5),
            ("c1", "g_binary_2", "p1", 0.4),
            ("c2", "g_binary_2", "p2", 0.6),
        ],
        columns=["name", "gateway_id", "path_id", "value"],
    ).assign(type="gateway", vis_name="Gateway")


def _gateway_support_fixture():
    return pd.DataFrame(
        [
            ("b1", "binary", "p1", 0.3),
            ("b2", "binary", "p2", 0.7),
            ("m0", "multi", "p0", 0.0),
            ("m1", "multi", "p1", 0.2),
            ("m2", "multi", "p2", 0.3),
            ("m3", "multi", "p3", 0.5),
            ("h1", "highly_unbalanced", "p1", 1e-12),
            ("h2", "highly_unbalanced", "p2", 1.0 - 1e-12),
            ("s1", "single_support", "p1", 1.0),
            ("s2", "single_support", "p2", 0.0),
            ("s3", "single_support", "p3", 0.0),
        ],
        columns=["name", "gateway_id", "path_id", "value"],
    ).assign(type="gateway", vis_name="Gateway")


def _g_merged_parameters(gateways):
    gw = gateway_balance_parameter_rows(gateways)
    remaining = pd.DataFrame(
        [
            ("trd", "task_resource", "Tasks and Resources Distributions"),
            ("ac", "arrival_calendar", "Arrival Calendar"),
            ("rc", "resource_calendar", "Resource Calendars"),
            ("ad", "arrival_dist", "Arrival Distribution"),
        ],
        columns=["name", "type", "groups"],
    )
    return pd.concat([gw, remaining], ignore_index=True)


def _weekly_hours(periods):
    day_order = {
        "MONDAY": 0,
        "TUESDAY": 1,
        "WEDNESDAY": 2,
        "THURSDAY": 3,
        "FRIDAY": 4,
        "SATURDAY": 5,
        "SUNDAY": 6,
    }

    def seconds(clock):
        hour, minute, second = clock.split(":")
        return int(hour) * 3600 + int(minute) * 60 + float(second)

    total = 0.0
    for period in periods:
        duration = seconds(period["endTime"]) - seconds(period["beginTime"])
        if duration < 0:
            duration += 24 * 3600
        days = (
            day_order[period["to"].upper()]
            - day_order[period["from"].upper()]
        ) % 7 + 1
        total += days * duration / 3600
    return total


class ConfigurationGTests(unittest.TestCase):
    def test_calendar_resolution_uses_source_boundaries_and_retains_hourly_default(self):
        self.assertEqual(infer_calendar_resolution_minutes({}), 60)
        self.assertEqual(len(build_calendar_with_neighbors()), 168)

        model_cases = [
            ("08:36:00", "09:00:00", 12),
            ("08:40:00", "09:00:00", 20),
            ("08:30:00", "09:00:00", 30),
        ]
        for begin, end, expected_minutes in model_cases:
            with self.subTest(expected_minutes=expected_minutes):
                config = {
                    "arrival_time_calendar": [
                        {
                            "from": "MONDAY",
                            "beginTime": begin,
                            "endTime": end,
                        }
                    ],
                    "resource_calendars": [],
                }
                self.assertEqual(
                    infer_calendar_resolution_minutes(config), expected_minutes
                )
                base_calendar = build_calendar_with_neighbors(expected_minutes)
                self.assertEqual(
                    len(base_calendar), 7 * 24 * 60 // expected_minutes
                )

    def test_calendar_extraction_uses_inferred_model_resolution(self):
        config = {
            "arrival_time_calendar": [
                {
                    "from": "MONDAY",
                    "beginTime": "08:40:00",
                    "endTime": "09:00:00",
                }
            ],
            "resource_profiles": [
                {
                    "resource_list": [
                        {"id": "r1", "calendar": "resource_calendar"}
                    ]
                }
            ],
            "resource_calendars": [
                {
                    "id": "resource_calendar",
                    "name": "Human-readable resource calendar",
                    "time_periods": [
                        {
                            "from": "MONDAY",
                            "beginTime": "08:40:00",
                            "endTime": "09:00:00",
                        }
                    ],
                }
            ],
        }
        tables, _, _ = extract_parameters(
            config,
            bpmn_path="unused.bpmn",
            is_gateway=False,
            is_arrival_distribution=False,
            is_arrival_calendar=True,
            is_tasks_resources=False,
            is_resource_calendars=True,
            is_resource_numbers=False,
            seed=100,
        )

        self.assertEqual(len(tables["base_calendar"]), 7 * 24 * 3)
        self.assertEqual(tables["arrival_calendar"].iloc[0]["slots"], [27])
        self.assertEqual(
            len(tables["arrival_calendar"].iloc[0]["peel_order"]), 1
        )
        self.assertEqual(tables["resource_calendars"].iloc[0]["slots"], [27])
        self.assertEqual(
            len(tables["resource_calendars"].iloc[0]["peel_order"]), 1
        )

    def test_complete_peeling_preserves_hourly_order_and_handles_fine_grid_paths(self):
        slots = list(range(1, 25))
        neighbors = {
            slot: {neighbor for neighbor in (slot - 1, slot + 1) if neighbor in slots}
            for slot in slots
        }
        self.assertEqual(
            compute_peel_order_for_slots(slots, neighbors, seed=100),
            [
                24, 1, 2, 23, 22, 3, 21, 4, 5, 20, 19, 6, 7, 18,
                8, 17, 9, 16, 15, 10, 14, 11, 12, 13,
            ],
        )

        fine_slots = list(range(1, 121))
        fine_neighbors = {
            slot: {
                neighbor
                for neighbor in (slot - 1, slot + 1)
                if neighbor in fine_slots
            }
            for slot in fine_slots
        }
        peel_order = compute_peel_order_for_slots(
            fine_slots, fine_neighbors, seed=100
        )
        self.assertEqual(len(peel_order), len(fine_slots))
        self.assertEqual(set(peel_order), set(fine_slots))

        resource_order = make_resource_peel_order(
            slots_row=fine_slots,
            arrival_slots=set(),
            arrival_peel_order=[],
            arrival_peel_set=set(),
            nbr_map=fine_neighbors,
            seed=100,
        )
        self.assertEqual(len(resource_order), len(fine_slots))
        self.assertEqual(set(resource_order), set(fine_slots))

    def test_complete_peeling_rejects_an_unpeelable_core(self):
        slots = [1, 2, 3, 4]
        neighbors = {
            1: {2, 4},
            2: {1, 3},
            3: {2, 4},
            4: {1, 3},
        }
        with self.assertRaisesRegex(ValueError, "unpeelable 2-core"):
            compute_peel_order_for_slots(slots, neighbors, seed=100)

    def test_group_magnitudes_are_independent_and_validated(self):
        settings = ConfigurationGMagnitudes.from_mapping(
            {
                "trd_f": 0.2,
                "ad_f": 0.1,
                "rc_f": 0.3,
                "ac_f": 0.15,
                "gateway_aitchison_step": 0.23,
            }
        )
        self.assertEqual(settings.trd_f, 0.2)
        self.assertEqual(settings.ad_f, 0.1)
        self.assertEqual(settings.rc_f, 0.3)
        self.assertEqual(settings.ac_f, 0.15)
        self.assertEqual(settings.gateway_aitchison_step, 0.23)
        with self.assertRaises(ValueError):
            ConfigurationGMagnitudes.from_mapping(
                {"trd_f": 0.2, "ad_f": 0.1}
            )
        with self.assertRaises(ValueError):
            ConfigurationGMagnitudes.from_mapping(
                {
                    "trd_f": 2.0,
                    "ad_f": 0.1,
                    "rc_f": 0.3,
                    "ac_f": 0.15,
                    "gateway_aitchison_step": 0.23,
                }
            )

    def test_ilr_baseline_validity_nonzero_changes_and_aitchison_step(self):
        gateways = _gateway_fixture()
        merged = _g_merged_parameters(gateways)
        baseline_inputs = np.full((1, len(merged)), 0.5)
        radius = 0.23

        baseline = gateway_probabilities_from_ilr(
            baseline_inputs,
            merged,
            gateways,
            aitchison_step=radius,
            morris_delta=0.6,
        )
        expected = gateways["value"].to_numpy(float)
        np.testing.assert_allclose(baseline[0], expected, atol=1e-12)
        self.assertTrue(np.all(baseline > 0.0))
        for _, branches in gateways.groupby("gateway_id", sort=False):
            positions = gateways.index.get_indexer(branches.index)
            np.testing.assert_allclose(
                baseline[:, positions].sum(axis=1), np.ones(1), atol=1e-12
            )

        step_start_inputs = baseline_inputs.copy()
        step_start_inputs[0, :4] = 0.35
        step_end_inputs = step_start_inputs.copy()
        step_end_inputs[0, :4] = 0.95
        step_start = gateway_probabilities_from_ilr(
            step_start_inputs,
            merged,
            gateways,
            aitchison_step=radius,
            morris_delta=0.6,
        )
        step_end = gateway_probabilities_from_ilr(
            step_end_inputs,
            merged,
            gateways,
            aitchison_step=radius,
            morris_delta=0.6,
        )
        branch_offset = 0
        balance_offset = 0
        for _, branches in gateways.groupby("gateway_id", sort=False):
            parts = len(branches)
            basis = helmert_ilr_basis(parts)
            p0 = step_start[0, branch_offset : branch_offset + parts]
            p1 = step_end[0, branch_offset : branch_offset + parts]
            distance = np.linalg.norm(
                basis.T @ (np.log(p1) - np.log(p0))
            )
            self.assertAlmostEqual(distance, radius, places=12)
            self.assertGreater(np.max(np.abs(p1 - p0)), 0.0)
            branch_offset += parts
            balance_offset += parts - 1
        self.assertEqual(balance_offset, 4)

        converted = convert_gateways(
            step_end_inputs,
            merged,
            gateways,
            transformation="ilr",
            aitchison_step=radius,
            morris_delta=0.6,
        )
        self.assertTrue(converted["probability"].between(0.0, 1.0).all())
        sums = converted.groupby("sample")["probability"].sum()
        self.assertTrue(np.allclose(sums, 3.0, atol=1e-12))

    def test_ilr_preserves_zero_support_and_handles_unbalanced_gateways(self):
        gateways = _gateway_support_fixture()
        merged = _g_merged_parameters(gateways)
        gateway_columns = np.flatnonzero(
            merged["type"].astype(str).eq("gateway").to_numpy()
        )
        self.assertEqual(gateway_columns.size, 4)
        self.assertEqual(len(gateway_balance_parameter_rows(gateways)), 4)

        neutral = np.full((1, len(merged)), 0.5)
        baseline = gateway_probabilities_from_ilr(
            neutral,
            merged,
            gateways,
            aitchison_step=0.23,
            morris_delta=0.6,
        )
        np.testing.assert_allclose(
            baseline[0], gateways["value"].to_numpy(float), atol=1e-12
        )
        self.assertTrue(np.all(baseline[:, [2, 9, 10]] == 0.0))

        start = neutral.copy()
        end = neutral.copy()
        start[:, gateway_columns] = 0.35
        end[:, gateway_columns] = 0.95
        p_start = gateway_probabilities_from_ilr(
            start,
            merged,
            gateways,
            aitchison_step=0.23,
            morris_delta=0.6,
        )
        p_end = gateway_probabilities_from_ilr(
            end,
            merged,
            gateways,
            aitchison_step=0.23,
            morris_delta=0.6,
        )

        for gateway_id, branches in gateways.groupby("gateway_id", sort=False):
            positions = gateways.index.get_indexer(branches.index)
            positive = branches["value"].to_numpy(float) > 0.0
            np.testing.assert_array_equal(p_end[:, positions[~positive]], 0.0)
            if positive.sum() == 1:
                np.testing.assert_array_equal(
                    p_end[:, positions], branches["value"].to_numpy(float)[None, :]
                )
                continue

            basis = helmert_ilr_basis(int(positive.sum()))
            distance = np.linalg.norm(
                basis.T
                @ (
                    np.log(p_end[0, positions[positive]])
                    - np.log(p_start[0, positions[positive]])
                )
            )
            self.assertAlmostEqual(distance, 0.23, places=12)
            self.assertGreater(
                np.max(
                    np.abs(
                        p_end[0, positions[positive]]
                        - p_start[0, positions[positive]]
                    )
                ),
                0.0,
            )
            self.assertTrue(np.all(p_end[:, positions[positive]] > 0.0))
            self.assertAlmostEqual(float(p_end[:, positions].sum()), 1.0)

        converted = convert_gateways(
            end,
            merged,
            gateways,
            transformation="ilr",
            aitchison_step=0.23,
            morris_delta=0.6,
        )
        base_gateway_config = {
            "gateway_branching_probabilities": [
                {
                    "gateway_id": gateway_id,
                    "probabilities": [
                        {"path_id": row.path_id, "value": float(row.value)}
                        for row in branches.itertuples(index=False)
                    ],
                }
                for gateway_id, branches in gateways.groupby(
                    "gateway_id", sort=False
                )
            ]
        }
        sampled_config = apply_sampled_values(
            data=base_gateway_config,
            is_gateway=True,
            is_tasks_resources=False,
            is_arrival_calendar=False,
            is_resource_calendars=False,
            is_arrival_distribution=False,
            is_resource_numbers=False,
            gateways=gateways,
            gateways_converted=converted,
            tasks_resources=None,
            tasks_resources_converted=None,
            base_calendar=None,
            arrival_calendar_converted=None,
            resource_calendars=None,
            resource_calendars_converted=None,
            arrival_distribution_converted=None,
            resource_numbers=None,
            resource_numbers_converted=None,
            sample=0,
        )
        for gateway in sampled_config["gateway_branching_probabilities"]:
            for branch in gateway["probabilities"]:
                if float(
                    gateways.loc[
                        (gateways["gateway_id"] == gateway["gateway_id"])
                        & (gateways["path_id"] == branch["path_id"]),
                        "value",
                    ].iloc[0]
                ) == 0.0:
                    self.assertEqual(branch["value"], 0.0)

    def test_single_positive_gateway_is_fixed_and_all_fixed_gateway_group_fails(self):
        gateways = pd.DataFrame(
            [
                ("s1", "single", "p1", 1.0),
                ("s2", "single", "p2", 0.0),
            ],
            columns=["name", "gateway_id", "path_id", "value"],
        ).assign(type="gateway", vis_name="Gateway")
        self.assertTrue(gateway_balance_parameter_rows(gateways).empty)
        merged = _g_merged_parameters(gateways)
        probabilities = gateway_probabilities_from_ilr(
            np.full((2, len(merged)), 0.5),
            merged,
            gateways,
            aitchison_step=0.23,
            morris_delta=0.6,
        )
        np.testing.assert_array_equal(
            probabilities,
            np.tile(gateways["value"].to_numpy(float), (2, 1)),
        )

        parameter_tables = {
            "gateways": gateways,
            "tasks_resources": pd.DataFrame(
                [("tr", "Task", "task_resource")],
                columns=["name", "vis_name", "type"],
            ),
            "arrival_calendar": pd.DataFrame(
                [("ac", "Arrival", "arrival_calendar")],
                columns=["name", "vis_name", "type"],
            ),
            "resource_calendars": pd.DataFrame(
                [("rc", "Resource", "resource_calendar")],
                columns=["name", "vis_name", "type"],
            ),
            "arrival_distribution": pd.DataFrame(
                [("ad", "Arrival", "arrival_dist")],
                columns=["name", "vis_name", "type"],
            ),
            "resource_numbers": pd.DataFrame(
                [
                    ("rn", "Resource Numbers r1", "resource_number", "r1", 1),
                ],
                columns=[
                    "name",
                    "vis_name",
                    "type",
                    "resource_id",
                    "baseline_amount",
                ],
            ),
        }
        with self.assertRaisesRegex(ValueError, "single-positive-support gateways"):
            run_sampling(
                parameter_tables,
                is_sobol=False,
                is_groups=True,
                is_gateway=True,
                is_arrival_distribution=True,
                is_arrival_calendar=True,
                is_tasks_resources=True,
                is_resource_calendars=True,
                is_resource_numbers=True,
                n_trajectories=2,
                num_levels=4,
                seed=1,
                configuration_mode="G",
                configuration_g={
                    "trd_f": 0.2,
                    "ad_f": 0.2,
                    "rc_f": 0.2,
                    "ac_f": 0.2,
                    "gateway_aitchison_step": 0.23,
                    "resource_quantity_f": 0.2,
                    "resource_allocation_seed": 13,
                },
            )

    def test_distribution_family_and_cv_are_preserved_by_scaling(self):
        examples = {
            "fix": [20.0],
            "uniform": [10.0, 30.0],
            "expon": [20.0, 0.0, 100.0],
            "norm": [20.0, 4.0, 0.0, 50.0],
            "gamma": [20.0, 64.0, 0.0, 100.0],
            "lognorm": [20.0, 64.0, 0.0, 100.0],
        }

        def coefficient_of_variation(family, parameters):
            if family == "fix":
                return 0.0
            if family == "uniform":
                mean = (parameters[0] + parameters[1]) / 2.0
                std = (parameters[1] - parameters[0]) / math.sqrt(12.0)
                return std / mean
            if family == "expon":
                return 1.0
            if family == "norm":
                return parameters[1] / parameters[0]
            if family == "gamma":
                return math.sqrt(parameters[1]) / parameters[0]
            mean, variance = parameters[:2]
            sigma_squared = math.log1p(variance / mean**2)
            return math.sqrt(math.expm1(sigma_squared))

        for family, parameters in examples.items():
            scaled = scale_distribution_params(family, parameters, 1.3)
            self.assertEqual(len(scaled), len(parameters))
            self.assertAlmostEqual(
                coefficient_of_variation(family, scaled),
                coefficient_of_variation(family, parameters),
                places=12,
                msg=family,
            )
            self.assertEqual(
                scale_distribution_params(family, parameters, 1.0),
                parameters,
            )

    def test_scaled_arrival_distribution_is_written_to_simulation_config(self):
        baseline = pd.DataFrame(
            [
                {
                    "name": "arrival",
                    "distribution_name": "gamma",
                    "parameter_1": 10.0,
                    "parameter_2": 25.0,
                    "parameter_3": 0.0,
                    "parameter_4": 40.0,
                }
            ]
        )
        converted = pd.DataFrame(
            [{"name": "arrival", "sample": 0, "theta": 1.2}]
        )
        config = apply_sampled_values(
            data={"arrival_time_distribution": {}},
            is_gateway=False,
            is_tasks_resources=False,
            is_arrival_calendar=False,
            is_resource_calendars=False,
            is_arrival_distribution=True,
            is_resource_numbers=False,
            gateways=None,
            gateways_converted=None,
            tasks_resources=None,
            tasks_resources_converted=None,
            base_calendar=None,
            arrival_calendar_converted=None,
            resource_calendars=None,
            resource_calendars_converted=None,
            arrival_distribution_converted=converted,
            arrival_distribution=baseline,
            duration_distribution_mode="scale",
            resource_numbers=None,
            resource_numbers_converted=None,
            sample=0,
        )

        self.assertEqual(config["arrival_time_distribution"]["distribution_name"], "gamma")
        self.assertEqual(
            [p["value"] for p in config["arrival_time_distribution"]["distribution_params"]],
            [12.0, 36.0, 0.0, 48.0],
        )

    def test_scaled_task_distribution_remains_sampleable(self):
        baseline = pd.DataFrame([{
            "name": "task_resource",
            "task_id": "task",
            "resource_id": "resource",
            "distribution_name": "uniform",
            "parameter_1": 10.0,
            "parameter_2": 20.0,
            "parameter_3": np.nan,
            "parameter_4": np.nan,
        }])
        config = apply_sampled_values(
            data={"task_resource_distribution": [{
                "task_id": "task",
                "resources": [{"resource_id": "resource"}],
            }]},
            is_gateway=False,
            is_tasks_resources=True,
            is_arrival_calendar=False,
            is_resource_calendars=False,
            is_arrival_distribution=False,
            is_resource_numbers=False,
            gateways=None,
            gateways_converted=None,
            tasks_resources=baseline,
            tasks_resources_converted=pd.DataFrame(
                [{"name": "task_resource", "sample": 0, "theta": 1.2}]
            ),
            base_calendar=None,
            arrival_calendar_converted=None,
            resource_calendars=None,
            resource_calendars_converted=None,
            arrival_distribution_converted=None,
            arrival_distribution=None,
            duration_distribution_mode="scale",
            resource_numbers=None,
            resource_numbers_converted=None,
            sample=0,
        )
        distribution = config["task_resource_distribution"][0]["resources"][0]
        self.assertEqual(distribution["distribution_name"], "uniform")
        self.assertEqual(
            distribution["distribution_params"], [{"value": 12.0}, {"value": 24.0}]
        )
        random_state = np.random.get_state()
        try:
            np.random.seed(100)
            samples = DurationDistribution.from_dict(distribution).generate_sample(10)
        finally:
            np.random.set_state(random_state)
        self.assertEqual(len(samples), 10)
        self.assertTrue(all(12.0 <= value <= 24.0 for value in samples))
        self.assertGreater(len(set(samples)), 1)

    def test_fixed_distributions_are_g_only_opt_in(self):
        config = {
            "task_resource_distribution": [
                {
                    "task_id": "task",
                    "resources": [
                        {
                            "resource_id": "r1",
                            "distribution_name": "fix",
                            "distribution_params": [{"value": 12.0}],
                        }
                    ],
                }
            ],
            "arrival_time_distribution": {
                "distribution_name": "fix",
                "distribution_params": [{"value": 24.0}],
            },
        }
        legacy_tasks, _ = extract_tasks_resources(config, "missing.bpmn")
        g_tasks, _ = extract_tasks_resources(
            config, "missing.bpmn", include_fixed=True
        )
        self.assertTrue(legacy_tasks.empty)
        self.assertEqual(g_tasks["distribution_name"].tolist(), ["fix"])

        legacy_arrivals, _ = extract_arrival_distribution(config)
        g_arrivals, warning = extract_arrival_distribution(
            config, include_fixed=True
        )
        self.assertTrue(legacy_arrivals.empty)
        self.assertEqual(g_arrivals["distribution_name"].tolist(), ["fix"])
        self.assertIsNone(warning)

    def test_calendar_bounds_ceiling_and_generated_weekly_hours(self):
        base_calendar = pd.DataFrame(
            [
                {
                    "slot_id": hour + 1,
                    "day": "MONDAY",
                    "beginTime": f"{hour:02}:00:00",
                    "endTime": f"{hour + 1:02}:00:00",
                }
                for hour in range(10)
            ]
        )
        merged = pd.DataFrame(
            [
                ("ac", "arrival_calendar"),
                ("rc", "resource_calendar"),
            ],
            columns=["name", "type"],
        )
        samples = np.array([[0.05, 0.05], [0.5, 0.5], [0.95, 0.95]])
        arrival = pd.DataFrame(
            [
                {
                    "name": "ac",
                    "working_hours": 10,
                    "peel_order": list(range(1, 11)),
                    "slots": list(range(1, 11)),
                }
            ]
        )
        resources = pd.DataFrame(
            [
                {
                    "name": "rc",
                    "working_hours": 10,
                    "resource_id": "r1",
                    "peel_order": list(range(1, 11)),
                    "slots": list(range(1, 11)),
                }
            ]
        )
        ac_values = convert_arrival_calendar(
            samples,
            merged,
            arrival,
            rescaling_mode="corrected",
            min_retained_fraction=0.8,
            rounding_mode="ceiling",
        )
        rc_values = convert_resource_calendars(
            samples,
            merged,
            resources,
            rescaling_mode="corrected",
            min_retained_fraction=0.7,
            rounding_mode="ceiling",
        )

        for converted, minimum in ((ac_values, 0.8), (rc_values, 0.7)):
            self.assertTrue((converted["value"] >= math.ceil(10 * minimum)).all())
            self.assertTrue((converted["value"] <= 10).all())
            for row in converted.itertuples(index=False):
                periods = slots_to_periods(row.slots, base_calendar)
                self.assertAlmostEqual(
                    _weekly_hours(periods), float(row.value), places=12
                )

    def test_calendar_diagnostics_identify_frozen_and_coarse_levels(self):
        baseline = pd.DataFrame(
            [
                ("adequate", 84),
                ("coarse", 10),
                ("frozen", 4),
            ],
            columns=["name", "working_hours"],
        )
        converted = pd.DataFrame(
            [
                ("adequate", 0, 68),
                ("adequate", 1, 73),
                ("adequate", 2, 79),
                ("adequate", 3, 84),
                ("coarse", 0, 9),
                ("coarse", 1, 10),
                ("coarse", 2, 9),
                ("frozen", 0, 4),
                ("frozen", 1, 4),
            ],
            columns=["name", "sample", "value"],
        )
        diagnostics = calendar_feasibility_diagnostics(
            baseline, converted, "Resource Calendars"
        )

        self.assertEqual(diagnostics["calendar_count"], 3)
        self.assertEqual(diagnostics["insufficient_calendar_count"], 2)
        self.assertEqual(diagnostics["coarse_calendar_count"], 1)
        self.assertEqual(diagnostics["frozen_calendar_count"], 1)
        by_name = {row["name"]: row for row in diagnostics["calendars"]}
        self.assertEqual(by_name["adequate"]["status"], "adequate")
        self.assertEqual(by_name["coarse"]["status"], "coarse")
        self.assertEqual(by_name["frozen"]["status"], "frozen")

    def test_grouped_morris_has_five_groups_and_changes_group_together(self):
        gateways = _gateway_fixture()
        merged = _g_merged_parameters(gateways)
        raw, problem, expanded = morris_sampling(
            merged,
            n_trajectories=20,
            num_levels=4,
            seed=100,
            is_groups=True,
        )
        self.assertEqual(raw.shape, (120, 8))
        self.assertEqual(expanded.shape, raw.shape)
        self.assertEqual(len(set(problem["groups"])), 5)
        self.assertEqual(problem["groups"].count("Gateways"), 4)

        group_columns = {
            group: np.flatnonzero(np.asarray(problem["groups"]) == group)
            for group in set(problem["groups"])
        }
        trajectories = raw.reshape(20, 6, raw.shape[1])
        gateway_steps = 0
        for trajectory in trajectories:
            for before, after in zip(trajectory[:-1], trajectory[1:]):
                changed_columns = np.flatnonzero(np.abs(after - before) > 1e-12)
                changed_groups = {
                    problem["groups"][column] for column in changed_columns
                }
                self.assertEqual(len(changed_groups), 1)
                changed_group = next(iter(changed_groups))
                if changed_group == "Gateways":
                    gateway_steps += 1
                    np.testing.assert_allclose(
                        np.abs(after[group_columns["Gateways"]] - before[group_columns["Gateways"]]),
                        np.full(4, 0.6),
                        atol=1e-12,
                    )
                    self.assertEqual(changed_columns.size, 4)
        self.assertEqual(gateway_steps, 20)

if __name__ == "__main__":
    unittest.main()
