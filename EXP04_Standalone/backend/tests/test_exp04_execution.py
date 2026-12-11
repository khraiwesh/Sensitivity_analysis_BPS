import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.simulation_pipeline.configuration_g import ConfigurationGMagnitudes
from src.simulation_pipeline.individual_parameter_analysis import (
    IndividualMorrisDesign,
)
from src.simulation_pipeline.individual_parameter_execution import (
    reconstruct_kpi_arrays,
    run_individual_morris_analysis,
    run_resource_number_analysis,
)


def _successful_fake_simulation(
    *,
    sample_id,
    sample_data,
    bpmn_path,
    requested_cases,
    starting_at,
    simulation_seed,
    configuration_sha256,
):
    value = sample_data.get("value")
    if value is None:
        value = sum(
            item["amount"]
            for profile in sample_data.get("resource_profiles", [])
            for item in profile.get("resource_list", [])
        )
    value = float(value) + simulation_seed / 10000.0
    process_rows = []
    for metric, offset in (
        ("cycle_time", 0.0),
        ("processing_time", 1.0),
        ("waiting_time", 2.0),
    ):
        average = value + offset
        process_rows.append(
            {
                "sample_id": sample_id,
                "metric": metric,
                "count": requested_cases,
                "min": average,
                "max": average,
                "avg": average,
                "total": average * requested_cases,
            }
        )
    zero = {
        "total": 0,
        "reached_end": 0,
        "not_reached_end": 0,
        "not_represented": 0,
    }
    return {
        "sample_id": sample_id,
        "error": None,
        "process_rows": process_rows,
        "completion_summary": {
            "schema_version": 1,
            "requested_cases": requested_cases,
            "generated_cases": requested_cases,
            "kpi_case_counts": {
                "cycle_time": requested_cases,
                "processing_time": requested_cases,
                "waiting_time": requested_cases,
            },
            "cases_reaching_end": requested_cases,
            "cases_not_reaching_end": 0,
            "end_event_executions": {"end": requested_cases},
            "warnings": [],
            "loop_warnings": [],
            "execution_issues": [],
            "parallel_branch_completion_verified": False,
            "residual_tokens_available": False,
            "zero_kpis": {
                "cycle_time": dict(zero),
                "processing_time": dict(zero),
                "waiting_time": dict(zero),
            },
        },
    }


def _fake_design(trajectories, *, changed_prefix=False):
    trajectory_rows = [[0.05], [0.65]]
    for trajectory_index in range(1, trajectories):
        trajectory_rows.extend(
            [[0.15], [0.75]]
            if changed_prefix and trajectory_index == 0
            else (
                [[0.95], [0.35]]
                if trajectory_index % 2
                else [[0.05], [0.65]]
            )
        )
    samples = np.asarray(trajectory_rows, dtype=float)
    if changed_prefix:
        samples[0, 0] = 0.15
    return IndividualMorrisDesign(
        dataset="BPIC_2012",
        group="AD",
        label="Arrival Distribution",
        seed=100,
        calendar_seed=100,
        n_trajectories=trajectories,
        num_levels=4,
        parameters=pd.DataFrame([{"name": "arrival-time", "type": "arrival_dist"}]),
        parameter_tables={},
        problem={
            "num_vars": 1,
            "names": ["exp04_factor_00001"],
            "bounds": [[0.05, 0.95]],
            "groups": ["exp04_parameter_arrival-time"],
        },
        samples=samples,
        morris_delta=0.6,
        configuration_g=ConfigurationGMagnitudes(
            trd_f=0.2,
            ad_f=0.2,
            rc_f=0.2,
            ac_f=0.2,
            gateway_aitchison_step=0.23,
            resource_quantity_f=0.2,
            resource_allocation_seed=7,
        ),
        excluded_parameters=(),
        calendar_diagnostics=None,
        extraction_warnings={},
    )


def _fake_morris_iterator(data, design):
    for index, row in enumerate(design.samples):
        yield index, {"value": float(row[0])}


def _fake_morris_configuration(data, design, sample_index):
    return {"value": float(design.samples[sample_index, 0])}


class Exp04ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model_data = {"fixture_model": True}
        self.json_model_path = self.root / "model.json"
        self.json_model_path.write_text(
            json.dumps(self.model_data, sort_keys=True), encoding="utf-8"
        )
        self.bpmn_path = self.root / "model.bpmn"
        self.bpmn_path.write_text("<definitions />", encoding="utf-8")
        self.fingerprint = {
            "json_sha256": hashlib.sha256(self.json_model_path.read_bytes()).hexdigest(),
            "bpmn_sha256": hashlib.sha256(self.bpmn_path.read_bytes()).hexdigest(),
        }
        self.store = self.root / "recovery"

    def tearDown(self):
        self.temporary.cleanup()

    def _run_morris(
        self,
        *,
        trajectories=1,
        simulation_seeds=(77,),
        executor=_successful_fake_simulation,
        extend_from=None,
        n_jobs=1,
        batch_size=1,
        cases=3,
        design_changed_prefix=False,
    ):
        design = _fake_design(
            trajectories, changed_prefix=design_changed_prefix
        )
        with (
            patch(
                "src.simulation_pipeline.individual_parameter_execution."
                "build_individual_morris_design",
                return_value=design,
            ),
            patch(
                "src.simulation_pipeline.individual_parameter_execution."
                "iter_individual_morris_configurations",
                side_effect=_fake_morris_iterator,
            ),
            patch(
                "src.simulation_pipeline.individual_parameter_analysis."
                "generate_individual_morris_configuration",
                side_effect=_fake_morris_configuration,
            ),
            patch(
                "src.simulation_pipeline.individual_parameter_execution."
                "_simulator_version",
                return_value="test-Prosimos",
            ),
        ):
            return run_individual_morris_analysis(
                dataset="BPIC_2012",
                group="AD",
                data=self.model_data,
                json_model_path=self.json_model_path,
                bpmn_path=self.bpmn_path,
                model_fingerprint=self.fingerprint,
                configuration_g=design.configuration_g,
                n_trajectories=trajectories,
                sampling_seed=100,
                calendar_seed=100,
                requested_cases=cases,
                store_dir=self.store,
                simulation_seeds=simulation_seeds,
                n_jobs=n_jobs,
                batch_size=batch_size,
                extend_from=extend_from,
                simulation_executor=executor,
            )

    def test_on_demand_ordering_diagnostics_and_deterministic_kpi_rebuild(self):
        result = self._run_morris()
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["configuration_count"], 2)
        self.assertEqual(result["expected_simulation_assignments"], 2)
        self.assertEqual(result["execution_summary"]["executed_replications"], 2)

        arrays_path = Path(result["kpi_arrays"])
        with np.load(arrays_path, allow_pickle=False) as first:
            expected = first["kpi_values"].copy()
            self.assertEqual(first["kpi_names"].tolist(), ["ACT", "APT", "AWT"])
            self.assertEqual(first["kpi_values"].shape, (2, 1, 3))
        reconstruct_kpi_arrays(result["analysis_view"], self.store)
        with np.load(arrays_path, allow_pickle=False) as second:
            np.testing.assert_array_equal(expected, second["kpi_values"])

        with closing(sqlite3.connect(
            Path(result["analysis_view"]) / "sample_map.sqlite"
        )) as connection:
            mapped = connection.execute(
                "SELECT sample_index FROM sample_map ORDER BY sample_index"
            ).fetchall()
        self.assertEqual(mapped, [(0,), (1,)])

    def test_replication_extension_reuses_compatible_records(self):
        first = self._run_morris(simulation_seeds=(10,))
        self.assertEqual(first["state"], "complete")
        second = self._run_morris(simulation_seeds=(10, 11, 12))
        self.assertEqual(second["state"], "complete")
        self.assertEqual(second["execution_summary"]["reused_replications"], 2)
        self.assertEqual(second["execution_summary"]["executed_replications"], 4)
        with np.load(second["kpi_arrays"], allow_pickle=False) as arrays:
            self.assertEqual(arrays["kpi_values"].shape, (2, 3, 3))

    def test_interrupted_run_resumes_without_repeating_successes(self):
        calls = []

        def fail_second_configuration(**kwargs):
            calls.append(kwargs["sample_data"]["value"])
            result = _successful_fake_simulation(**kwargs)
            if kwargs["sample_data"]["value"] > 0.5:
                result["error"] = "mock interruption"
            return result

        first = self._run_morris(executor=fail_second_configuration)
        self.assertEqual(first["state"], "incomplete")
        self.assertEqual(calls, [0.05, 0.65])

        resumed_calls = []

        def successful_retry(**kwargs):
            resumed_calls.append(kwargs["sample_data"]["value"])
            return _successful_fake_simulation(**kwargs)

        second = self._run_morris(executor=successful_retry)
        self.assertEqual(second["state"], "complete")
        self.assertEqual(resumed_calls, [0.65])
        self.assertEqual(second["execution_summary"]["reused_replications"], 1)

    def test_corrupt_record_is_quarantined_and_reexecuted(self):
        first = self._run_morris()
        view = Path(first["analysis_view"])
        with closing(sqlite3.connect(view / "sample_map.sqlite")) as connection:
            identity_hash = connection.execute(
                "SELECT simulation_identity_hashes_json FROM sample_map "
                "WHERE sample_index = 0"
            ).fetchone()[0]
        identity_hash = json.loads(identity_hash)[0]
        record_path = (
            self.store / "records" / identity_hash[:2] / f"{identity_hash}.json"
        )
        record_path.write_text("{corrupt", encoding="utf-8")

        calls = []

        def record_retry(**kwargs):
            calls.append(kwargs["sample_data"]["value"])
            return _successful_fake_simulation(**kwargs)

        retried = self._run_morris(executor=record_retry)
        self.assertEqual(retried["state"], "complete")
        self.assertEqual(calls, [0.05])
        self.assertEqual(retried["execution_summary"]["invalidated_records"], 1)
        self.assertTrue(list(record_path.parent.joinpath("invalid").glob("*.reason.json")))

    def test_incompatible_case_count_does_not_reuse_records(self):
        first = self._run_morris(cases=3)
        self.assertEqual(first["state"], "complete")
        calls = []

        def changed_case_run(**kwargs):
            calls.append(kwargs["requested_cases"])
            return _successful_fake_simulation(**kwargs)

        second = self._run_morris(cases=4, executor=changed_case_run)
        self.assertEqual(second["state"], "complete")
        self.assertEqual(calls, [4, 4])
        self.assertEqual(second["execution_summary"]["reused_replications"], 0)

    def test_verified_trajectory_prefix_reuses_old_design_points(self):
        first = self._run_morris(trajectories=16)
        calls = []

        def capture_new_only(**kwargs):
            calls.append(kwargs["sample_data"]["value"])
            return _successful_fake_simulation(**kwargs)

        second = self._run_morris(
            trajectories=32,
            extend_from=first["analysis_view"],
            executor=capture_new_only,
        )
        self.assertEqual(second["state"], "complete")
        self.assertEqual(calls, [])
        self.assertEqual(second["execution_summary"]["reused_replications"], 64)
        manifest = json.loads(
            (Path(second["analysis_view"]) / "analysis_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertTrue(
            manifest["trajectory_extension"]["configuration_prefix_verified"]
        )

    def test_incompatible_trajectory_prefix_is_rejected_before_execution(self):
        first = self._run_morris(trajectories=16)
        calls = []

        def should_not_run(**kwargs):
            calls.append(kwargs)
            return _successful_fake_simulation(**kwargs)

        with self.assertRaisesRegex(ValueError, "does not have the source trajectory prefix"):
            self._run_morris(
                trajectories=32,
                extend_from=first["analysis_view"],
                executor=should_not_run,
                design_changed_prefix=True,
            )
        self.assertEqual(calls, [])

    def test_parallel_dispatch_obeys_worker_limit(self):
        result = self._run_morris(
            n_jobs=2,
            batch_size=2,
            executor=_successful_fake_simulation,
        )
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["execution_summary"]["unique_configurations_scheduled"], 2)

    def test_rn_interventions_share_matched_baseline_records(self):
        data = {
            "resource_profiles": [
                {
                    "id": f"profile_r{index}",
                    "resource_list": [
                        {
                            "id": f"r{index}",
                            "name": f"r{index}",
                            "amount": 1,
                            "calendar": f"cal{index}",
                            "cost_per_hour": 10.0 * index,
                        }
                    ],
                }
                for index in range(1, 6)
            ]
        }
        self.json_model_path.write_text(
            json.dumps(data, sort_keys=True), encoding="utf-8"
        )
        self.fingerprint["json_sha256"] = hashlib.sha256(
            self.json_model_path.read_bytes()
        ).hexdigest()
        resources = pd.DataFrame(
            [
                {
                    "name": f"Resource Number r{index}",
                    "resource_id": f"r{index}",
                    "baseline_amount": 1,
                }
                for index in range(1, 6)
            ]
        )
        with patch(
            "src.simulation_pipeline.individual_parameter_execution."
            "_simulator_version",
            return_value="test-Prosimos",
        ):
            result = run_resource_number_analysis(
                dataset="BPIC_2012",
                data=data,
                resource_numbers=resources,
                json_model_path=self.json_model_path,
                bpmn_path=self.bpmn_path,
                model_fingerprint=self.fingerprint,
                requested_cases=3,
                store_dir=self.store,
                simulation_seeds=(71, 82),
                n_jobs=1,
                batch_size=1,
                simulation_executor=_successful_fake_simulation,
            )
        self.assertEqual(result["state"], "complete")
        self.assertEqual(result["configuration_count"], 6)
        self.assertEqual(result["expected_simulation_assignments"], 12)
        self.assertFalse(result["morris_indices_applicable"])
        pair_manifest = json.loads(
            (Path(result["analysis_view"]) / "rn_pairs.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(pair_manifest["pairing_state"], "verified")
        self.assertEqual(len(pair_manifest["pairs"]), 5)
        baseline_ids = {
            replication["baseline_simulation_identity_sha256"]
            for pair in pair_manifest["pairs"]
            for replication in pair["replications"]
        }
        self.assertEqual(len(baseline_ids), 2)
        for pair in pair_manifest["pairs"]:
            self.assertEqual(
                [item["simulation_seed"] for item in pair["replications"]],
                [71, 82],
            )

    def test_incomplete_completion_diagnostics_are_not_cached(self):
        def invalid_diagnostics(**kwargs):
            result = _successful_fake_simulation(**kwargs)
            result["completion_summary"]["generated_cases"] -= 1
            return result

        first = self._run_morris(executor=invalid_diagnostics)
        self.assertEqual(first["state"], "incomplete")
        self.assertEqual(first["execution_summary"]["failed_replications"], 2)

        second = self._run_morris()
        self.assertEqual(second["state"], "complete")
        self.assertEqual(second["execution_summary"]["executed_replications"], 2)


if __name__ == "__main__":
    unittest.main()
