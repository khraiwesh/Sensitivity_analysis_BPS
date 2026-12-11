import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
from src.simulation_pipeline.individual_parameter_analysis import (
    build_individual_morris_design,
    generate_individual_morris_configuration,
    hierarchical_group_analysis_plan,
    individual_parameter_inventory,
    individual_analysis_method,
    iter_resource_number_intervention_configurations,
    resource_number_intervention_manifest,
    verify_prosimos_resource_expansion,
    write_individual_morris_generation,
)


def _magnitudes():
    return ConfigurationGMagnitudes(
        trd_f=0.2,
        ad_f=0.2,
        rc_f=0.2,
        ac_f=0.2,
        gateway_aitchison_step=0.23,
        resource_quantity_f=0.2,
        resource_allocation_seed=7,
    )


def _parameter_tables():
    base_calendar = pd.DataFrame(
        [
            {
                "slot_id": i,
                "day": "MONDAY",
                "beginTime": f"{8 + i:02d}:00:00",
                "endTime": f"{9 + i:02d}:00:00",
            }
            for i in range(10)
        ]
    )
    gateways = pd.DataFrame(
        [
            {"name": "gw1", "vis_name": "Gateway 1 path 1", "type": "gateway", "gateway_id": "g1", "path_id": 1, "value": 0.6},
            {"name": "gw2", "vis_name": "Gateway 1 path 2", "type": "gateway", "gateway_id": "g1", "path_id": 2, "value": 0.4},
            {"name": "gw3", "vis_name": "Gateway 1 path 3", "type": "gateway", "gateway_id": "g1", "path_id": 3, "value": 0.0},
        ]
    )
    tasks_resources = pd.DataFrame(
        [
            {
                "name": "Task Resource 1",
                "vis_name": "Task A Resource r1",
                "type": "task_resource",
                "task_id": "t1",
                "resource_id": "r1",
                "distribution_name": "gamma",
                "parameter_1": 100.0,
                "parameter_2": 400.0,
                "parameter_3": 1.0,
                "parameter_4": 500.0,
            },
            {
                "name": "Task Resource 2",
                "vis_name": "Task B Resource r2",
                "type": "task_resource",
                "task_id": "t2",
                "resource_id": "r2",
                "distribution_name": "fix",
                "parameter_1": 20.0,
                "parameter_2": np.nan,
                "parameter_3": np.nan,
                "parameter_4": np.nan,
            },
            {
                "name": "Task Resource 3",
                "vis_name": "Task C Resource r3",
                "type": "task_resource",
                "task_id": "t3",
                "resource_id": "r3",
                "distribution_name": "fix",
                "parameter_1": 0.0,
                "parameter_2": np.nan,
                "parameter_3": np.nan,
                "parameter_4": np.nan,
            },
        ]
    )
    calendar_slots = list(range(10))
    resource_calendars = pd.DataFrame(
        [
            {
                "name": f"Resource Calendar {i}",
                "vis_name": f"Resource Calendar r{i}",
                "type": "resource_calendar",
                "resource_id": f"r{i}",
                "assigned_calendar": f"cal{i}",
                "slots": calendar_slots.copy(),
                "working_hours": 10,
                "peel_order": calendar_slots.copy(),
            }
            for i in (1, 2)
        ]
    )
    arrival_calendar = pd.DataFrame(
        [
            {
                "name": "Arrival Calendar",
                "vis_name": "Arrival Calendar",
                "type": "arrival_calendar",
                "slots": calendar_slots.copy(),
                "working_hours": 10,
                "peel_order": calendar_slots.copy(),
            }
        ]
    )
    arrival_distribution = pd.DataFrame(
        [
            {
                "name": "Arrival Distribution",
                "vis_name": "Arrival Distribution",
                "type": "arrival_dist",
                "distribution_name": "gamma",
                "parameter_1": 100.0,
                "parameter_2": 400.0,
                "parameter_3": 1.0,
                "parameter_4": 500.0,
            }
        ]
    )
    resource_numbers = pd.DataFrame(
        [
            {
                "name": f"Resource Number {i}",
                "vis_name": f"Resource Numbers r{i}",
                "type": "resource_number",
                "resource_id": f"r{i}",
                "baseline_amount": 1,
            }
            for i in (1, 2)
        ]
    )
    return {
        "gateways": gateways,
        "tasks_resources": tasks_resources,
        "base_calendar": base_calendar,
        "arrival_calendar": arrival_calendar,
        "resource_calendars": resource_calendars,
        "arrival_distribution": arrival_distribution,
        "resource_numbers": resource_numbers,
    }


def _base_config():
    return {
        "gateway_branching_probabilities": [
            {
                "gateway_id": "g1",
                "probabilities": [
                    {"path_id": 1, "value": 0.6},
                    {"path_id": 2, "value": 0.4},
                    {"path_id": 3, "value": 0.0},
                ],
            }
        ],
        "task_resource_distribution": [
            {
                "task_id": "t1",
                "resources": [
                    {
                        "resource_id": "r1",
                        "distribution_name": "gamma",
                        "distribution_params": [
                            {"value": 100.0},
                            {"value": 400.0},
                            {"value": 1.0},
                            {"value": 500.0},
                        ],
                    }
                ],
            },
            {
                "task_id": "t2",
                "resources": [
                    {
                        "resource_id": "r2",
                        "distribution_name": "fix",
                        "distribution_params": [{"value": 20.0}],
                    }
                ],
            },
            {
                "task_id": "t3",
                "resources": [
                    {
                        "resource_id": "r3",
                        "distribution_name": "fix",
                        "distribution_params": [{"value": 0.0}],
                    }
                ],
            },
        ],
        "arrival_time_calendar": [
            {
                "from": "MONDAY",
                "to": "MONDAY",
                "beginTime": "08:00:00",
                "endTime": "18:00:00",
            }
        ],
        "arrival_time_distribution": {
            "distribution_name": "gamma",
            "distribution_params": [
                {"value": 100.0},
                {"value": 400.0},
                {"value": 1.0},
                {"value": 500.0},
            ],
        },
        "resource_calendars": [
            {"id": "cal1", "name": "cal1", "time_periods": []},
            {"id": "cal2", "name": "cal2", "time_periods": []},
        ],
        "resource_profiles": [
            {
                "id": "profile_r1",
                "name": "profile_r1",
                "resource_list": [
                    {
                        "id": "r1",
                        "name": "r1",
                        "amount": 1,
                        "calendar": "cal1",
                        "cost_per_hour": 10.0,
                    }
                ],
            },
            {
                "id": "profile_r2",
                "name": "profile_r2",
                "resource_list": [
                    {
                        "id": "r2",
                        "name": "r2",
                        "amount": 1,
                        "calendar": "cal2",
                        "cost_per_hour": 20.0,
                    }
                ],
            },
        ],
    }


class IndividualMorrisTests(unittest.TestCase):
    def _design(self, group, trajectories=3, seed=100):
        tables = _parameter_tables()
        with patch(
            "src.simulation_pipeline.individual_parameter_analysis.extract_exp04_parameters",
            return_value=(tables, {}),
        ):
            return build_individual_morris_design(
                dataset="ACR",
                group=group,
                data=_base_config(),
                bpmn_path="unused.bpmn",
                n_trajectories=trajectories,
                seed=seed,
                calendar_seed=100,
                configuration_g=_magnitudes(),
            )

    def test_individual_morris_dimensions_steps_and_determinism(self):
        first = self._design("TRD", trajectories=3, seed=100)
        second = self._design("TRD", trajectories=3, seed=100)
        self.assertEqual(first.problem["num_vars"], 2)
        self.assertEqual(first.configuration_count, 3 * (2 + 1))
        self.assertEqual(first.morris_delta, 0.6)
        np.testing.assert_array_equal(first.samples, second.samples)
        for trajectory in first.samples.reshape(3, 3, 2):
            changes = np.diff(trajectory, axis=0)
            self.assertTrue(np.all((np.abs(changes) > 1e-12).sum(axis=1) == 1))
            self.assertEqual(
                sorted(np.flatnonzero(np.abs(changes).sum(axis=0) > 1e-12).tolist()),
                [0, 1],
            )

    def test_trd_configuration_preserves_family_and_other_groups(self):
        design = self._design("TRD", trajectories=2)
        self.assertEqual(design.problem["num_vars"], 2)
        self.assertEqual(
            [entry["parameter_id"] for entry in design.excluded_parameters],
            ["Task Resource 3"],
        )
        self.assertEqual(
            design.excluded_parameters[0]["reason"],
            "zero fixed duration is unchanged by multiplicative "
            "Configuration G scaling",
        )
        base = _base_config()
        fixed_column = design.parameters["name"].tolist().index("Task Resource 2")
        for sample_index in range(design.configuration_count):
            generated = generate_individual_morris_configuration(
                base, design, sample_index
            )
            self.assertEqual(
                generated["task_resource_distribution"][0]["resources"][0][
                    "distribution_name"
                ],
                "gamma",
            )
            fixed_distribution = generated["task_resource_distribution"][1][
                "resources"
            ][0]
            self.assertEqual(fixed_distribution["distribution_name"], "fix")
            percentile = design.samples[sample_index, fixed_column]
            theta = 0.9 + (1.1 - 0.9) * ((percentile - 0.05) / 0.90)
            self.assertAlmostEqual(
                fixed_distribution["distribution_params"][0]["value"],
                20.0 * theta,
            )
            zero_fixed_distribution = generated["task_resource_distribution"][2][
                "resources"
            ][0]
            self.assertEqual(zero_fixed_distribution["distribution_name"], "fix")
            self.assertEqual(
                zero_fixed_distribution["distribution_params"][0]["value"], 0.0
            )
            self.assertEqual(
                generated["arrival_time_distribution"],
                base["arrival_time_distribution"],
            )
            self.assertEqual(
                generated["arrival_time_calendar"], base["arrival_time_calendar"]
            )
            self.assertEqual(
                generated["gateway_branching_probabilities"],
                base["gateway_branching_probabilities"],
            )
            self.assertEqual(
                generated["resource_profiles"], base["resource_profiles"]
            )

    def test_gateway_ilr_keeps_structural_zero_and_probability_sum(self):
        design = self._design("GW", trajectories=2)
        generated = generate_individual_morris_configuration(
            _base_config(), design, 0
        )
        probabilities = generated["gateway_branching_probabilities"][0][
            "probabilities"
        ]
        values = [entry["value"] for entry in probabilities]
        self.assertEqual(values[2], 0.0)
        self.assertAlmostEqual(sum(values), 1.0, places=12)

    def test_calendar_design_reports_frozen_and_realized_levels(self):
        design = self._design("RC", trajectories=2)
        self.assertIsNotNone(design.calendar_diagnostics)
        self.assertEqual(design.calendar_diagnostics["eligible_count"], 2)
        self.assertTrue(
            all(
                len(row["realized_levels"]) >= 2
                for row in design.calendar_diagnostics["calendars"]
            )
        )
        generated = generate_individual_morris_configuration(
            _base_config(), design, 0
        )
        self.assertEqual(
            generated["task_resource_distribution"],
            _base_config()["task_resource_distribution"],
        )
        self.assertEqual(
            generated["arrival_time_calendar"],
            _base_config()["arrival_time_calendar"],
        )

    def test_single_parameter_groups_and_inventory(self):
        arrival_design = self._design("AD", trajectories=3)
        self.assertEqual(arrival_design.problem["num_vars"], 1)
        self.assertEqual(arrival_design.configuration_count, 6)
        for sample_index in range(arrival_design.configuration_count):
            generated = generate_individual_morris_configuration(
                _base_config(), arrival_design, sample_index
            )
            self.assertEqual(
                generated["arrival_time_distribution"]["distribution_name"],
                "gamma",
            )
            self.assertEqual(
                generated["gateway_branching_probabilities"],
                _base_config()["gateway_branching_probabilities"],
            )

        tables = _parameter_tables()
        tables["resource_calendars"].loc[1, "working_hours"] = 4
        tables["resource_calendars"].at[1, "slots"] = [0, 1, 2, 3]
        tables["resource_calendars"].at[1, "peel_order"] = [0, 1, 2, 3]
        inventory = individual_parameter_inventory(tables, _magnitudes())
        self.assertEqual(inventory["TRD"]["total_parameters"], 3)
        self.assertEqual(inventory["TRD"]["eligible_parameters"], 2)
        self.assertEqual(inventory["TRD"]["fixed_distribution_count"], 2)
        self.assertEqual(inventory["TRD"]["eligible_fixed_distribution_count"], 1)
        self.assertEqual(inventory["TRD"]["excluded_parameter_count"], 1)
        self.assertEqual(
            inventory["TRD"]["excluded_parameters"][0]["parameter_id"],
            "Task Resource 3",
        )
        self.assertEqual(inventory["RC"]["total_parameters"], 2)
        self.assertEqual(inventory["RC"]["eligible_parameters"], 1)
        self.assertEqual(inventory["RC"]["frozen_parameters"], 1)
        self.assertEqual(inventory["GW"]["eligible_parameters"], 1)

    def test_rn_is_not_a_morris_group(self):
        with self.assertRaisesRegex(ValueError, "not Morris"):
            self._design("RN")
        self.assertEqual(individual_analysis_method("RN"), "paired_capacity_intervention")
        plan = hierarchical_group_analysis_plan(["TRD", "RN"])
        self.assertTrue(plan[0]["morris_indices_applicable"])
        self.assertFalse(plan[1]["morris_indices_applicable"])
        self.assertEqual(plan[1]["analysis_method"], "paired_capacity_intervention")
        with self.assertRaisesRegex(ValueError, "unique"):
            hierarchical_group_analysis_plan(["RN", "Resource Numbers"])

    def test_morris_manifest_fingerprints_and_reuse_key(self):
        design = self._design("TRD", trajectories=1)
        fingerprint = {"json_sha256": "a" * 64, "bpmn_sha256": "b" * 64}
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "generation"
            manifest = write_individual_morris_generation(
                output,
                _base_config(),
                design,
                model_fingerprint=fingerprint,
            )
            persisted = json.loads(
                (output / "generation_manifest.json").read_text(encoding="utf-8")
            )
            configuration_files = sorted(
                (output / "configurations").glob("*.json")
            )
        self.assertEqual(persisted["model_fingerprint"], fingerprint)
        self.assertEqual(persisted["reuse_key"], manifest["reuse_key"])
        self.assertIn("EXP04-MORRIS:", manifest["reuse_key"])
        self.assertEqual(persisted["schema_version"], 2)
        self.assertEqual(
            manifest["parameter_eligibility_policy"],
            "retain-only-parameters-changed-by-configuration-g-scale-v1",
        )
        self.assertEqual(
            manifest["reuse_context"]["parameter_ids"],
            ["Task Resource 1", "Task Resource 2"],
        )
        self.assertEqual(
            manifest["reuse_context"]["excluded_parameter_ids"],
            ["Task Resource 3"],
        )
        self.assertEqual(len(configuration_files), design.configuration_count)
        self.assertEqual(
            configuration_files[0].name,
            f"{manifest['configuration_id_prefix']}-000000.json",
        )


class ResourceNumberInterventionTests(unittest.TestCase):
    def _resource_data(self, count=5):
        resources = []
        profiles = []
        table_rows = []
        for index in range(count):
            resource_id = f"r{index + 1}"
            resources.append(
                {
                    "id": resource_id,
                    "name": resource_id,
                    "amount": 1,
                    "calendar": f"cal_{resource_id}",
                    "cost_per_hour": 10.0 + index,
                }
            )
            profiles.append(
                {
                    "id": f"profile_{resource_id}",
                    "name": f"profile_{resource_id}",
                    "resource_list": [resources[-1]],
                }
            )
            table_rows.append(
                {
                    "name": f"Resource Number {index + 1}",
                    "resource_id": resource_id,
                    "baseline_amount": 1,
                }
            )
        return {
            "resource_profiles": profiles,
            "task_resource_distribution": [
                {
                    "task_id": "task",
                    "resources": [
                        {"resource_id": resource["id"], "distribution_name": "gamma"}
                        for resource in resources
                    ],
                }
            ],
            "resource_calendars": [
                {"id": f"cal_{resource['id']}", "time_periods": []}
                for resource in resources
            ],
        }, pd.DataFrame(table_rows)

    def test_one_shared_baseline_and_one_instance_per_intervention(self):
        data, table = self._resource_data()
        manifest = resource_number_intervention_manifest(
            dataset="Sepsis",
            resource_numbers=table,
            simulation_seeds=[100, 901],
        )
        generated = list(
            iter_resource_number_intervention_configurations(
                data,
                table,
                dataset="Sepsis",
                simulation_seeds=[100, 901],
            )
        )
        self.assertEqual(manifest["configuration_count"], 6)
        self.assertEqual(len(generated), 6)
        self.assertEqual(generated[0][0]["config_id"], "baseline")
        self.assertEqual(generated[0][1], data)
        for metadata, config in generated[1:]:
            expected = copy.deepcopy(data)
            rid = metadata["resource_id"]
            matches = [
                resource
                for profile in expected["resource_profiles"]
                for resource in profile["resource_list"]
                if resource["id"] == rid
            ]
            matches[0]["amount"] = 2
            self.assertEqual(config, expected)
            self.assertLessEqual(metadata["additional_instances"], 1)
            verified = verify_prosimos_resource_expansion(data, config, rid)
            self.assertEqual(verified["intervention_instances"], 2)
        self.assertEqual(generated[1][0]["simulation_seeds"], [100, 901])

    def test_capacity_limit_and_seed_validation(self):
        data, table = self._resource_data(count=4)
        with self.assertRaisesRegex(ValueError, "does not permit"):
            resource_number_intervention_manifest(
                dataset="ACR",
                resource_numbers=table,
                simulation_seeds=[100],
            )
        data, table = self._resource_data(count=5)
        with self.assertRaisesRegex(ValueError, "0.2"):
            resource_number_intervention_manifest(
                dataset="ACR",
                resource_numbers=table,
                simulation_seeds=[100],
                max_increase=0.3,
            )
        data, table = self._resource_data(count=5)
        with self.assertRaisesRegex(ValueError, "unique"):
            resource_number_intervention_manifest(
                dataset="ACR",
                resource_numbers=table,
                simulation_seeds=[100, 100],
            )

    def test_callcenter_is_excluded(self):
        _, table = self._resource_data()
        with self.assertRaisesRegex(ValueError, "supports only"):
            resource_number_intervention_manifest(
                dataset="CallCenter",
                resource_numbers=table,
                simulation_seeds=[100],
            )


if __name__ == "__main__":
    unittest.main()
