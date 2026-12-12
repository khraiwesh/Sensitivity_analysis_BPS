import csv
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import numpy as np
from SALib.analyze import morris as salib_morris

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "backend"))

from src.simulation_pipeline.individual_parameter_analysis import GROUP_LABELS
from src.simulation_pipeline.individual_parameter_execution import (
    EXECUTION_IMPLEMENTATION_VERSION,
    KPI_ORDER,
    _array_sha256,
)
from src.simulation_pipeline.individual_parameter_reporting import (
    _bootstrap_mu_star_matrix,
    _load_screening_documents,
    _rank_rows,
    _validate_screening_document,
    analyze_exp04_store,
    calculate_morris_statistics,
    read_exp04_json_report,
)
from src.simulation_pipeline.simulation.recovery_records import digest


_MODEL_FINGERPRINT = {
    "json_sha256": "1" * 64,
    "bpmn_sha256": "2" * 64,
}
_START = "2023-01-01T00:00:00+02:00"
_SIMULATOR_VERSION = "synthetic-Prosimos"
_GENERATOR_VERSION = "exp04-individual-generator-v2"
_CONFIGURATION_G = {
    "trd_f": 0.2,
    "ad_f": 0.2,
    "rc_f": 0.2,
    "ac_f": 0.2,
    "gateway_aitchison_step": 0.23,
    "resource_quantity_f": 0.2,
    "resource_allocation_seed": 7,
}
_SAMPLES = np.asarray([[0.05], [0.65], [0.35], [0.95]], dtype=float)


def _read_report(output_dir, name):
    return read_exp04_json_report(output_dir / f"{name}.json")


def _process_rows(sample_id, cases, value):
    rows = []
    for metric, multiplier in (
        ("cycle_time", 1.0),
        ("processing_time", 2.0),
        ("waiting_time", 3.0),
    ):
        average = value * multiplier
        rows.append(
            {
                "sample_id": sample_id,
                "metric": metric,
                "count": cases,
                "min": average,
                "max": average,
                "avg": average,
                "total": average * cases,
            }
        )
    return rows


def _valid_result(sample_id, cases, value):
    zero = {
        "total": 0,
        "reached_end": 0,
        "not_reached_end": 0,
        "not_represented": 0,
    }
    return {
        "sample_id": sample_id,
        "error": None,
        "process_rows": _process_rows(sample_id, cases, value),
        "completion_summary": {
            "schema_version": 1,
            "requested_cases": cases,
            "generated_cases": cases,
            "kpi_case_counts": {
                "cycle_time": cases,
                "processing_time": cases,
                "waiting_time": cases,
            },
            "cases_reaching_end": cases,
            "cases_not_reaching_end": 0,
            "end_event_executions": {"end": cases},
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


def _configuration_hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _write_record(store, *, config_hash, seed, replication, value):
    identity_without_sample = {
        "execution_schema_version": 1,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
        "configuration_generator_version": _GENERATOR_VERSION,
        "dataset": "BPIC_2012",
        "model_fingerprint": _MODEL_FINGERPRINT,
        "configuration_sha256": config_hash,
        "simulator": "Prosimos",
        "simulator_version": _SIMULATOR_VERSION,
        "requested_cases": 3,
        "starting_at": _START,
        "simulation_seed": seed,
        "replication": replication,
        "completion_diagnostics": True,
        "kpi_contract": list(KPI_ORDER),
        "recovery_record_schema_version": 1,
    }
    sample_id = int(digest(identity_without_sample)[:15], 16)
    identity = {**identity_without_sample, "sample_id": sample_id}
    payload = {
        "identity": identity,
        "runtime_seconds": 0.25,
        "result": _valid_result(sample_id, 3, value),
    }
    envelope = {
        "schema_version": 1,
        "status": "completed",
        "payload": payload,
        "sha256": digest(payload),
    }
    identity_hash = digest(identity)
    path = store / "records" / identity_hash[:2] / f"{identity_hash}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(envelope, sort_keys=True), encoding="utf-8")
    return identity_hash


def _write_view_map(view_dir, rows):
    with closing(sqlite3.connect(view_dir / "sample_map.sqlite")) as connection:
        connection.execute(
            """
            CREATE TABLE sample_map (
                sample_index INTEGER PRIMARY KEY,
                configuration_id TEXT NOT NULL,
                parameter_id TEXT,
                configuration_sha256 TEXT NOT NULL,
                simulation_identity_hashes_json TEXT NOT NULL
            )
            """
        )
        connection.executemany(
            "INSERT INTO sample_map VALUES (?, ?, ?, ?, ?)",
            [
                (
                    index,
                    config_id,
                    parameter_id,
                    config_hash,
                    json.dumps(identity_hashes, separators=(",", ":")),
                )
                for index, config_id, parameter_id, config_hash, identity_hashes in rows
            ],
        )
        connection.commit()


def _write_morris_view(
    store,
    group,
    *,
    sampling_seed=100,
    trajectories=2,
    simulation_seeds=(11, 12),
):
    parameter_id = f"{group}:synthetic-parameter"
    trajectory_starts = [0.05, 0.35, 0.15, 0.25, 0.45, 0.05]
    samples = np.asarray(
        [
            value
            for start in trajectory_starts[:trajectories]
            for value in (start, start + 0.6)
        ],
        dtype=float,
    ).reshape(-1, 1)
    if sampling_seed != 100:
        samples = np.asarray(
            [
                value
                for start in (0.15, 0.25, 0.05, 0.35, 0.45, 0.15)[:trajectories]
                for value in (start, start + 0.6)
            ],
            dtype=float,
        ).reshape(-1, 1)
    scope = {
        "dataset": "BPIC_2012",
        "group": group,
        "model_fingerprint": _MODEL_FINGERPRINT,
        "sampling_seed": sampling_seed,
        "calendar_seed": 100,
        "num_levels": 4,
        "problem": {
            "num_vars": 1,
            "names": ["factor_00001"],
            "bounds": [[0.05, 0.95]],
            "groups": [f"exp04_parameter_{parameter_id}"],
        },
        "parameter_ids": [parameter_id],
        "excluded_parameters": [],
        "configuration_g": _CONFIGURATION_G,
        "generator_version": _GENERATOR_VERSION,
        "requested_cases": 3,
        "starting_at": _START,
        "simulator": "Prosimos",
        "simulator_version": _SIMULATOR_VERSION,
        "completion_diagnostics": True,
        "kpi_contract": list(KPI_ORDER),
    }
    identity = {
        "analysis_type": "morris",
        "dataset": "BPIC_2012",
        "group": group,
        "n_trajectories": trajectories,
        "design_sha256": _array_sha256(samples),
        "design_scope_sha256": digest(scope),
        "simulation_seeds": list(simulation_seeds),
        "replication_count": len(simulation_seeds),
        "requested_cases": 3,
        "model_fingerprint": _MODEL_FINGERPRINT,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
    }
    view_dir = store / "analysis_views" / digest(identity)
    view_dir.mkdir(parents=True)
    (view_dir / "analysis_manifest.json").write_text(
        json.dumps(
            {
                "experiment": "EXP04",
                "analysis_type": "morris",
                "state": "complete",
                "configuration_count": len(samples),
                "identity": identity,
                "design_scope": scope,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    np.savez_compressed(
        view_dir / "morris_design.npz",
        samples=samples,
        parameter_ids=np.asarray([parameter_id], dtype=np.str_),
    )
    (view_dir / "morris_problem.json").write_text(
        json.dumps(
            {
                "problem": scope["problem"],
                "num_levels": 4,
                "n_trajectories": trajectories,
                "morris_delta": 0.6,
                "configuration_g": _CONFIGURATION_G,
                "excluded_parameters": [],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    mappings = []
    values = np.empty((len(samples), len(simulation_seeds), 3), dtype=float)
    config_hashes = []
    for sample_index, row in enumerate(samples):
        config = {"value": float(row[0])}
        config_hash = _configuration_hash(config)
        config_hashes.append(config_hash)
        identities = []
        for replication, seed in enumerate(simulation_seeds, start=1):
            output_value = float(row[0]) + seed / 1000.0
            identities.append(
                _write_record(
                    store,
                    config_hash=config_hash,
                    seed=seed,
                    replication=replication,
                    value=output_value,
                )
            )
            values[sample_index, replication - 1] = [
                output_value,
                output_value * 2,
                output_value * 3,
            ]
        mappings.append(
            (
                sample_index,
                f"morris_sample_{sample_index:08d}",
                None,
                config_hash,
                identities,
            )
        )
    _write_view_map(view_dir, mappings)
    np.savez_compressed(
        view_dir / "kpi_arrays.npz",
        kpi_values=values,
        kpi_names=np.asarray(KPI_ORDER, dtype=np.str_),
        simulation_seeds=np.asarray(simulation_seeds, dtype=np.int64),
        configuration_sha256=np.asarray(config_hashes, dtype=np.str_),
    )
    (view_dir / "kpi_arrays_manifest.json").write_text(
        json.dumps(
            {
                "shape": list(values.shape),
                "axes": ["configuration_in_design_order", "replication", "KPI"],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return view_dir


def _write_rn_view(store):
    configurations = [
        ("baseline", None, {"value": 0.05}),
        ("rn_1to2_r1", "RN:resource-1", {"value": 0.15}),
        ("rn_1to2_r2", "RN:resource-2", {"value": 0.25}),
    ]
    identity = {
        "analysis_type": "resource_number_paired_intervention",
        "dataset": "BPIC_2012",
        "model_fingerprint": _MODEL_FINGERPRINT,
        "resource_parameter_ids": [row[1] for row in configurations[1:]],
        "resource_ids": ["resource-1", "resource-2"],
        "calendar_seed": 100,
        "requested_cases": 3,
        "simulation_seeds": [11, 12],
        "replication_count": 2,
        "starting_at": _START,
        "simulator": "Prosimos",
        "simulator_version": _SIMULATOR_VERSION,
        "configuration_generator_version": _GENERATOR_VERSION,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
        "morris_indices_applicable": False,
    }
    view_dir = store / "analysis_views" / digest(identity)
    view_dir.mkdir(parents=True)
    (view_dir / "analysis_manifest.json").write_text(
        json.dumps(
            {
                "experiment": "EXP04",
                "analysis_type": "resource_number_paired_intervention",
                "state": "complete",
                "configuration_count": 3,
                "identity": identity,
                "design_scope": {
                    "requested_cases": 3,
                    "simulation_seeds": [11, 12],
                    "calendar_seed": 100,
                },
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    mappings = []
    values = np.empty((3, 2, 3), dtype=float)
    config_hashes = []
    identity_hashes_by_row = []
    for sample_index, (config_id, parameter_id, config) in enumerate(configurations):
        config_hash = _configuration_hash(config)
        config_hashes.append(config_hash)
        identity_hashes = []
        for replication, seed in enumerate((11, 12), start=1):
            output_value = float(config["value"]) + seed / 1000.0
            identity_hashes.append(
                _write_record(
                    store,
                    config_hash=config_hash,
                    seed=seed,
                    replication=replication,
                    value=output_value,
                )
            )
            values[sample_index, replication - 1] = [
                output_value,
                output_value * 2,
                output_value * 3,
            ]
        identity_hashes_by_row.append(identity_hashes)
        mappings.append(
            (
                sample_index,
                config_id,
                parameter_id,
                config_hash,
                identity_hashes,
            )
        )
    _write_view_map(view_dir, mappings)
    np.savez_compressed(
        view_dir / "kpi_arrays.npz",
        kpi_values=values,
        kpi_names=np.asarray(KPI_ORDER, dtype=np.str_),
        simulation_seeds=np.asarray([11, 12], dtype=np.int64),
        configuration_sha256=np.asarray(config_hashes, dtype=np.str_),
    )
    (view_dir / "kpi_arrays_manifest.json").write_text(
        json.dumps(
            {
                "shape": list(values.shape),
                "axes": ["configuration_in_design_order", "replication", "KPI"],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    pairs = []
    for index, (_, parameter_id, _) in enumerate(configurations[1:], start=1):
        pairs.append(
            {
                "parameter_id": parameter_id,
                "resource_id": f"resource-{index}",
                "configuration_id": f"rn_1to2_r{index}",
                "baseline_configuration_id": "baseline",
                "baseline_sample_index": 0,
                "intervention_sample_index": index,
                "replications": [
                    {
                        "replication": replication,
                        "simulation_seed": seed,
                        "baseline_simulation_identity_sha256": identity_hashes_by_row[0][
                            replication - 1
                        ],
                        "intervention_simulation_identity_sha256": identity_hashes_by_row[
                            index
                        ][replication - 1],
                    }
                    for replication, seed in enumerate((11, 12), start=1)
                ],
            }
        )
    (view_dir / "rn_pairs.json").write_text(
        json.dumps(
            {
                "pairing_state": "verified",
                "morris_indices_applicable": False,
                "pairs": pairs,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return view_dir


def _screening_document():
    return {
        "schema_version": 1,
        "experiment": "EXP04_group_screening_provenance",
        "source_experiment": "EXP01",
        "source_analysis_id": "synthetic-screening-run",
        "dataset": "BPIC_2012",
        "screening_method": "Morris",
        "screening_metric": "mu_star",
        "model_fingerprint": _MODEL_FINGERPRINT,
        "settings": {
            "requested_cases": 3,
            "starting_at": _START,
            "simulator": "Prosimos",
            "simulator_version": _SIMULATOR_VERSION,
            "calendar_seed": 100,
            "simulation_seeds": [11, 12],
            "replications": 2,
            "configuration_g": _CONFIGURATION_G,
        },
        "records": [
            {
                "kpi": kpi,
                "screening_seed": 100,
                "screening_view_id": "screening-view-seed-100",
                "screening_simulation_count": 3,
                "screening_runtime_seconds": 10.0,
                "screening_runtime_scope": "sum_simulation_record_runtime",
                "group_rankings": [
                    {"group": group, "rank": rank, "score": float(7 - rank)}
                    for rank, group in enumerate(
                        ("TRD", "RC", "GW", "AD", "AC", "RN"), start=1
                    )
                ],
            }
            for kpi in KPI_ORDER
        ],
    }


def _save_screening_document(path, document):
    source_manifest = path.parent / "source_analysis_manifest.json"
    source_manifest.write_text(
        json.dumps(
            {
                "source_experiment": document["source_experiment"],
                "analysis_id": document["source_analysis_id"],
                "dataset": document["dataset"],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    document["source_manifest_path"] = source_manifest.name
    document["source_manifest_sha256"] = hashlib.sha256(
        source_manifest.read_bytes()
    ).hexdigest()
    path.write_text(json.dumps(document, sort_keys=True), encoding="utf-8")


class Exp04ReportingTests(unittest.TestCase):
    def test_linear_morris_effects_and_bootstrap_are_correct(self):
        samples = np.asarray([[0.05], [0.65], [0.35], [0.95]])
        outputs = 3.0 + 2.0 * samples[:, 0]
        rows = calculate_morris_statistics(
            samples,
            outputs,
            ["duration"],
            bootstrap_resamples=200,
            bootstrap_seed=17,
        )
        self.assertAlmostEqual(rows[0]["mu"], 1.8)
        self.assertAlmostEqual(rows[0]["mu_star"], 1.8)
        self.assertAlmostEqual(rows[0]["sigma"], 0.0)
        self.assertAlmostEqual(rows[0]["mean_absolute_step_impact"], 1.2)
        self.assertAlmostEqual(rows[0]["mu_star_ci_low"], 1.8)
        self.assertAlmostEqual(rows[0]["mu_star_ci_high"], 1.8)
        again = calculate_morris_statistics(
            samples,
            outputs,
            ["duration"],
            bootstrap_resamples=200,
            bootstrap_seed=17,
        )
        self.assertEqual(rows, again)

    def test_normalized_effects_match_salib_in_both_directions(self):
        samples = np.asarray([
            [0.05, 0.05], [0.65, 0.05], [0.65, 0.65],
            [0.95, 0.95], [0.35, 0.95], [0.35, 0.35],
            [0.35, 0.05], [0.95, 0.05], [0.95, 0.65],
        ])
        outputs = 3 + 2 * samples[:, 0] + samples[:, 1] + 3 * samples[:, 0] * samples[:, 1]
        problem = {
            "num_vars": 2,
            "names": ["x", "z"],
            "groups": ["x", "z"],
            "bounds": [[0.05, 0.95], [0.05, 0.95]],
        }
        expected = salib_morris.analyze(
            problem, samples, outputs, num_levels=4, seed=17
        )
        actual = calculate_morris_statistics(
            samples, outputs, ["x", "z"], bootstrap_resamples=200,
            bootstrap_seed=17,
        )
        for index, row in enumerate(actual):
            for name in ("mu", "mu_star", "sigma"):
                self.assertAlmostEqual(row[name], float(expected[name][index]))
            self.assertLessEqual(row["mu_star_ci_low"], row["mu_star"])
            self.assertGreaterEqual(row["mu_star_ci_high"], row["mu_star"])
        physical_coordinate_effects = np.asarray([
            [[2.15], [2.95]], [[4.85], [2.05]], [[2.15], [3.85]],
        ])
        previous_intervals = _bootstrap_mu_star_matrix(
            physical_coordinate_effects, resamples=200, seed=17
        )
        for index, row in enumerate(actual):
            self.assertAlmostEqual(row["mu_star_ci_low"], 0.9 * previous_intervals[index][0])
            self.assertAlmostEqual(row["mu_star_ci_high"], 0.9 * previous_intervals[index][1])

    def test_single_trajectory_preserves_undefined_sigma_and_interval(self):
        rows = calculate_morris_statistics(
            np.asarray([[0.05], [0.65]]),
            np.asarray([0.05, 0.65]),
            ["one-factor"],
            bootstrap_resamples=200,
        )
        self.assertIsNone(rows[0]["sigma"])
        self.assertIsNone(rows[0]["mu_star_ci_low"])
        self.assertEqual(rows[0]["bootstrap_method"], "undefined_fewer_than_two_trajectories")

    def test_exact_ties_and_near_ties_are_reported(self):
        rows = [
            {"parameter_id": "a", "mu_star": 2.0},
            {"parameter_id": "b", "mu_star": 2.0},
            {"parameter_id": "c", "mu_star": 1.99},
        ]
        _rank_rows(rows, near_tie_abs_tolerance=0.02, near_tie_rel_tolerance=0.0)
        self.assertEqual(rows[0]["rank"], 1.5)
        self.assertEqual(rows[1]["rank"], 1.5)
        self.assertTrue(rows[0]["is_exact_tie"])
        self.assertIn("c", rows[0]["near_tie_parameter_ids"])

    @patch(
        "src.simulation_pipeline.individual_parameter_reporting._require_verified_screening",
        new=lambda path: _load_screening_documents(Path(path))[0],
    )
    def test_synthetic_store_reports_hierarchy_rn_and_deduplicated_costs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            for group in ("TRD", "RC", "GW", "AD", "AC"):
                _write_morris_view(store, group)
            rn_view = _write_rn_view(store)
            screening_path = root / "screening.json"
            _save_screening_document(screening_path, _screening_document())
            output = root / "reports"
            summary = analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                screening_results=screening_path,
                bootstrap_resamples=200,
                impact_thresholds={"ACT": 0.05, "APT": 0.05, "AWT": 0.05},
            )
            self.assertEqual(summary["morris_view_count"], 5)
            self.assertEqual(summary["rn_view_count"], 1)
            self.assertFalse(summary["simulations_executed"])
            self.assertIn("analysis_summary.csv", summary["report_files"])
            self.assertIn("analysis_summary.json", summary["report_files"])
            self.assertIn("report_metadata.csv", summary["report_files"])
            self.assertIn("report_metadata.json", summary["report_files"])
            self.assertTrue((output / "analysis_summary.csv").exists())
            self.assertTrue((output / "analysis_summary.json").exists())

            normalized_indices = json.loads(
                (output / "individual_sensitivity_indices.json").read_text(
                    encoding="utf-8"
                )
            )["records"]
            self.assertEqual(
                json.loads(
                    (output / "individual_sensitivity_indices.json").read_text(
                        encoding="utf-8"
                    )
                )["schema_version"],
                2,
            )
            self.assertNotIn("parameter_ids", normalized_indices[0])
            metadata = json.loads(
                (output / "report_metadata.json").read_text(encoding="utf-8")
            )
            self.assertEqual(len(metadata["analysis_views"]), 6)
            self.assertEqual(len(metadata["screening_sources"]), 1)
            with (output / "individual_sensitivity_indices.csv").open(
                encoding="utf-8", newline=""
            ) as stream:
                csv_row = next(csv.DictReader(stream))
            self.assertIn("analysis_view_id", csv_row)
            self.assertNotIn("parameter_ids", csv_row)
            with (output / "report_metadata.csv").open(
                encoding="utf-8", newline=""
            ) as stream:
                metadata_rows = list(csv.DictReader(stream))
            self.assertEqual(len(metadata_rows), 7)
            view_metadata_csv = next(
                row
                for row in metadata_rows
                if row["metadata_type"] == "analysis_view"
            )
            self.assertIn(
                "parameter_ids", json.loads(view_metadata_csv["metadata_json"])
            )
            indices = _read_report(output, "individual_sensitivity_indices")
            trd_act = next(
                row
                for row in indices
                if row["group"] == "TRD"
                and row["kpi"] == "ACT"
                and row["index_scope"] == "mean_over_simulation_replications"
            )
            self.assertAlmostEqual(trd_act["mu"], 0.9)
            self.assertAlmostEqual(trd_act["mu_star"], 0.9)
            self.assertAlmostEqual(trd_act["mean_absolute_step_impact"], 0.6)
            self.assertEqual(trd_act["morris_effect_normalization"], "unit_interval")
            self.assertEqual(trd_act["morris_sample_bounds"], [0.05, 0.95])
            self.assertEqual(
                summary["reporting_implementation_version"],
                "exp04-reporting-v2-normalized-morris",
            )
            effect = next(
                row for row in _read_report(output, "signed_elementary_effects")
                if row["group"] == "TRD" and row["kpi"] == "ACT"
            )
            self.assertAlmostEqual(abs(effect["input_delta"]), 0.6)
            self.assertAlmostEqual(abs(effect["normalized_input_delta"]), 2 / 3)
            self.assertAlmostEqual(
                effect["signed_elementary_effect"],
                effect["kpi_delta"] / effect["normalized_input_delta"],
            )
            self.assertEqual(
                trd_act["parameter_ids"], ["TRD:synthetic-parameter"]
            )

            rn_rows = _read_report(output, "rn_intervention_effects")
            rn_aggregate = next(
                row
                for row in rn_rows
                if row["kpi"] == "ACT"
                and row["effect_scope"] == "mean_over_independent_simulation_seeds"
                and row["parameter_id"] == "RN:resource-1"
            )
            self.assertAlmostEqual(rn_aggregate["mean_kpi_change"], 0.1)
            self.assertEqual(rn_aggregate["direction"], "increased")
            self.assertFalse(rn_aggregate["morris_indices_applicable"])
            self.assertEqual(rn_aggregate["rank"], 2.0)
            self.assertEqual(
                rn_aggregate["parameter_ids"],
                ["RN:resource-1", "RN:resource-2"],
            )

            savings = _read_report(output, "computational_savings")
            cost = next(row for row in savings if row["top_k"] == 4)
            self.assertEqual(cost["reference_unique_simulation_count"], 12)
            self.assertEqual(cost["selected_individual_unique_simulation_count"], 8)
            self.assertEqual(cost["screening_simulation_count"], 3)
            self.assertEqual(cost["hierarchical_simulation_count_upper_bound"], 11)
            self.assertIsNone(cost["hierarchical_total_simulation_count"])
            self.assertIsNone(cost["net_simulation_savings_vs_exhaustive"])
            self.assertEqual(cost["kpis_in_union"], ["ACT", "APT", "AWT"])

            comparison = next(
                row
                for row in _read_report(output, "hierarchical_comparison")
                if row["kpi"] == "ACT" and row["top_k"] == 4
            )
            self.assertEqual(
                comparison["screening_source_manifest_path"],
                str((root / "source_analysis_manifest.json").resolve()),
            )
            self.assertEqual(comparison["influential_parameter_count"], 5)
            self.assertEqual(comparison["covered_influential_parameter_count"], 4)
            self.assertAlmostEqual(comparison["influential_parameter_coverage"], 0.8)
            self.assertEqual(comparison["rn_influential_intervention_count"], 2)
            self.assertEqual(comparison["rn_covered_intervention_count"], 0)
            self.assertEqual(comparison["within_group_influential_coverage"]["TRD"]["coverage"], 1.0)

            expected_reports = (
                "individual_sensitivity_indices",
                "signed_elementary_effects",
                "individual_rankings",
                "rn_intervention_effects",
                "ranking_stability",
                "convergence",
                "hierarchical_comparison",
                "influential_parameter_coverage",
                "computational_savings",
                "missing_incompatible_results",
            )
            first_hashes = {
                (name, extension): hashlib.sha256(
                    (output / f"{name}.{extension}").read_bytes()
                ).hexdigest()
                for name in expected_reports
                for extension in ("csv", "json")
            }
            metadata_hashes = {
                name: hashlib.sha256((output / f"report_metadata.{name}").read_bytes()).hexdigest()
                for name in ("json", "csv")
            }
            analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                screening_results=screening_path,
                bootstrap_resamples=200,
                impact_thresholds={"ACT": 0.05, "APT": 0.05, "AWT": 0.05},
            )
            for name in expected_reports:
                for extension in ("csv", "json"):
                    self.assertEqual(
                        first_hashes[(name, extension)],
                        hashlib.sha256(
                            (output / f"{name}.{extension}").read_bytes()
                        ).hexdigest(),
                    )
            for extension, expected_hash in metadata_hashes.items():
                self.assertEqual(
                    expected_hash,
                    hashlib.sha256(
                        (output / f"report_metadata.{extension}").read_bytes()
                    ).hexdigest(),
                )
            self.assertTrue(rn_view.exists())

    def test_legacy_json_report_remains_readable(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "legacy.json"
            records = [{"analysis_view_id": "view-1", "mu_star": 2.0}]
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "report": "legacy",
                        "row_count": 1,
                        "records": records,
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(read_exp04_json_report(path), records)

    @patch(
        "src.simulation_pipeline.individual_parameter_reporting._require_verified_screening",
        new=lambda path: _load_screening_documents(Path(path))[0],
    )
    def test_incompatible_screening_settings_are_reported_not_used(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            for group in ("TRD", "RC", "GW", "AD", "AC"):
                _write_morris_view(store, group)
            screening = _screening_document()
            screening["settings"]["requested_cases"] = 4
            screening_path = root / "screening.json"
            _save_screening_document(screening_path, screening)
            output = root / "reports"
            analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                screening_results=screening_path,
                bootstrap_resamples=200,
            )
            issues = _read_report(output, "missing_incompatible_results")
            self.assertTrue(any(row["status"] == "incompatible" for row in issues))
            self.assertEqual(
                _read_report(output, "hierarchical_comparison"),
                [],
            )

    @patch(
        "src.simulation_pipeline.individual_parameter_reporting._require_verified_screening",
        new=lambda path: _load_screening_documents(Path(path))[0],
    )
    def test_screening_runtime_requires_comparable_scope(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            for group in ("TRD", "RC", "GW", "AD", "AC"):
                _write_morris_view(store, group)
            screening = _screening_document()
            for record in screening["records"]:
                record.pop("screening_runtime_scope")
            screening_path = root / "screening.json"
            _save_screening_document(screening_path, screening)
            output = root / "reports"

            with self.assertRaisesRegex(ValueError, "runtime is not in the comparable"):
                analyze_exp04_store(
                    store_dir=store,
                    output_dir=output,
                    screening_results=screening_path,
                    bootstrap_resamples=200,
                )

    @patch(
        "src.simulation_pipeline.individual_parameter_reporting._require_verified_screening",
        new=lambda path: _load_screening_documents(Path(path))[0],
    )
    def test_gateway_exclusion_and_cutoff_ties_are_explicit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            for group in ("TRD", "RC", "GW", "AD", "AC"):
                _write_morris_view(store, group)
            _write_rn_view(store)
            screening = _screening_document()
            for record in screening["records"]:
                record["group_rankings"] = [
                    row for row in record["group_rankings"] if row["group"] != "GW"
                ]
                for rank, row in enumerate(record["group_rankings"], start=1):
                    row["rank"] = rank
                record["group_rankings"][1]["score"] = record["group_rankings"][0]["score"]
                record["group_rankings"][1]["rank"] = 1
            screening_path = root / "screening.json"
            _save_screening_document(screening_path, screening)
            output = root / "reports"
            analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                screening_results=screening_path,
                bootstrap_resamples=200,
            )
            comparisons = _read_report(output, "hierarchical_comparison")
            self.assertTrue(comparisons)
            self.assertNotIn(1, {row["top_k"] for row in comparisons})
            self.assertTrue(all(
                row["screening_scope"] == "conditional_without_gateway"
                and row["not_screened_groups"] == ["GW"]
                for row in comparisons
            ))
            savings = _read_report(output, "computational_savings")
            self.assertNotIn(1, {row["top_k"] for row in savings})
            issues = _read_report(output, "missing_incompatible_results")
            self.assertTrue(any(
                row["status"] == "unresolved" and "Top-1" in row["reason"]
                for row in issues
            ))

    def test_inconsistent_gateway_scope_within_screening_view_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            screening = _screening_document()
            ranking = screening["records"][0]["group_rankings"]
            screening["records"][0]["group_rankings"] = [
                row for row in ranking if row["group"] != "GW"
            ]
            for rank, row in enumerate(screening["records"][0]["group_rankings"], 1):
                row["rank"] = rank
            path = root / "screening.json"
            _save_screening_document(path, screening)
            with self.assertRaisesRegex(ValueError, "inconsistent group scope"):
                _validate_screening_document(screening, root)

    def test_corrupt_rn_pair_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            rn_view = _write_rn_view(store)
            pair_path = rn_view / "rn_pairs.json"
            pairs = json.loads(pair_path.read_text(encoding="utf-8"))
            pairs["pairs"][0]["replications"][0][
                "baseline_simulation_identity_sha256"
            ] = "f" * 64
            pair_path.write_text(json.dumps(pairs), encoding="utf-8")
            output = root / "reports"
            summary = analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                bootstrap_resamples=200,
            )
            self.assertEqual(summary["rn_view_count"], 0)
            issues = _read_report(output, "missing_incompatible_results")
            self.assertTrue(any("RN pair identity mapping" in row["reason"] for row in issues))

    def test_seed_trajectory_and_replication_stability_are_separated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            _write_morris_view(store, "TRD", trajectories=2, simulation_seeds=(11,))
            _write_morris_view(
                store, "TRD", sampling_seed=200, trajectories=2, simulation_seeds=(11,)
            )
            _write_morris_view(store, "TRD", trajectories=4, simulation_seeds=(11,))
            _write_morris_view(
                store, "TRD", trajectories=2, simulation_seeds=(11, 12, 13)
            )
            output = root / "reports"
            analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                bootstrap_resamples=200,
                convergence_mu_star_relative_tolerance=0.01,
                convergence_minimum_spearman=0.0,
            )
            stability = _read_report(output, "ranking_stability")
            comparison_types = {row["comparison_type"] for row in stability}
            self.assertTrue(
                {"sampling_seed", "trajectory_count", "replication_count"}
                .issubset(comparison_types)
            )
            convergence = _read_report(output, "convergence")
            self.assertTrue(any(row["trajectory_prefix_verified"] for row in convergence))
            self.assertTrue(
                all(
                    row["convergence_candidate"] is not True
                    for row in convergence
                )
            )

    def test_incomplete_view_retains_undefined_parameter_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            store = root / "store"
            incomplete = store / "analysis_views" / "incomplete-view"
            incomplete.mkdir(parents=True)
            (incomplete / "analysis_manifest.json").write_text(
                json.dumps(
                    {
                        "experiment": "EXP04",
                        "analysis_type": "morris",
                        "state": "incomplete",
                        "identity": {
                            "analysis_type": "morris",
                            "dataset": "BPIC_2012",
                            "group": "TRD",
                        },
                        "design_scope": {
                            "parameter_ids": ["TRD:missing-output"]
                        },
                    }
                ),
                encoding="utf-8",
            )
            output = root / "reports"
            analyze_exp04_store(
                store_dir=store,
                output_dir=output,
                bootstrap_resamples=200,
            )
            rows = _read_report(output, "individual_sensitivity_indices")
            self.assertEqual(len(rows), len(KPI_ORDER))
            self.assertEqual({row["result_status"] for row in rows}, {"undefined"})
            self.assertTrue(all(row["mu_star"] is None for row in rows))


if __name__ == "__main__":
    unittest.main()
