"""Offline sensitivity analysis and hierarchical reporting for EXP04."""

from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy.stats import rankdata, spearmanr, t as student_t

from src.simulation_pipeline.individual_parameter_analysis import (
    MORRIS_LEVELS,
    SUPPORTED_DATASETS,
    _BOUNDS,
)
from src.simulation_pipeline.individual_parameter_execution import (
    CONFIGURATION_GENERATOR_VERSION,
    EXECUTION_IMPLEMENTATION_VERSION,
    KPI_ORDER,
    _array_sha256,
)
from src.simulation_pipeline.simulation.recovery_records import digest, read_record


MORRIS_GROUPS = ("TRD", "RC", "GW", "AD", "AC")
ALL_GROUPS = (*MORRIS_GROUPS, "RN")
REPORT_VERSION = 2
REPORTING_IMPLEMENTATION_VERSION = "exp04-reporting-v2-normalized-morris"
MORRIS_EFFECT_NORMALIZATION = "unit_interval"
BOOTSTRAP_CONFIDENCE = 0.95
_VIEW_METADATA_FIELDS = (
    "analysis_view_id",
    "analysis_view_path",
    "dataset",
    "group",
    "model_fingerprint",
    "requested_cases",
    "simulation_seeds",
    "replication_count",
    "simulator",
    "simulator_version",
    "starting_at",
    "execution_implementation_version",
    "configuration_generator_version",
    "configuration_count",
    "sampling_seed",
    "calendar_seed",
    "num_levels",
    "trajectory_count",
    "design_sha256",
    "design_scope_sha256",
    "configuration_g",
    "parameter_ids",
    "morris_indices_applicable",
    "morris_effect_normalization",
    "morris_sample_bounds",
    "reporting_implementation_version",
)
_SCREENING_ROW_METADATA_FIELDS = (
    "screening_source_experiment",
    "screening_source_analysis_id",
    "screening_source_manifest_path",
    "screening_method",
    "screening_metric",
)
_KPI_METRICS = {
    "ACT": "cycle_time",
    "APT": "processing_time",
    "AWT": "waiting_time",
}
_REQUIRED_REPORTS = (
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


@dataclass
class MorrisView:
    path: Path
    manifest: dict[str, Any]
    samples: np.ndarray
    parameter_ids: list[str]
    configuration_hashes: list[str]
    simulation_identity_hashes: list[list[str]]
    values: np.ndarray
    record_runtime_seconds: dict[str, float]

    @property
    def identity(self) -> dict[str, Any]:
        return self.manifest["identity"]

    @property
    def scope(self) -> dict[str, Any]:
        return self.manifest["design_scope"]

    @property
    def view_id(self) -> str:
        return self.path.name

    @property
    def dataset(self) -> str:
        return str(self.identity["dataset"])

    @property
    def group(self) -> str:
        return str(self.identity["group"])

    @property
    def sampling_seed(self) -> int:
        return int(self.scope["sampling_seed"])

    @property
    def trajectories(self) -> int:
        return int(self.identity["n_trajectories"])

    @property
    def simulation_seeds(self) -> tuple[int, ...]:
        return tuple(int(seed) for seed in self.identity["simulation_seeds"])


@dataclass
class RNView:
    path: Path
    manifest: dict[str, Any]
    values: np.ndarray
    pairs: list[dict[str, Any]]
    parameter_ids: list[str]
    record_runtime_seconds: dict[str, float]

    @property
    def identity(self) -> dict[str, Any]:
        return self.manifest["identity"]

    @property
    def view_id(self) -> str:
        return self.path.name

    @property
    def dataset(self) -> str:
        return str(self.identity["dataset"])

    @property
    def simulation_seeds(self) -> tuple[int, ...]:
        return tuple(int(seed) for seed in self.identity["simulation_seeds"])


class _RecordCache:
    def __init__(self, store_dir: Path):
        self.store_dir = store_dir
        self.payloads: dict[str, dict[str, Any]] = {}
        self.runtimes: dict[str, float] = {}

    def read(self, identity_hash: str) -> tuple[dict[str, Any], float]:
        if (
            not isinstance(identity_hash, str)
            or len(identity_hash) != 64
            or any(character not in "0123456789abcdef" for character in identity_hash)
        ):
            raise ValueError("Simulation identity hash is not a lowercase SHA-256.")
        if identity_hash in self.payloads:
            return self.payloads[identity_hash], self.runtimes[identity_hash]
        path = self.store_dir / "records" / identity_hash[:2] / f"{identity_hash}.json"
        envelope = json.loads(path.read_text(encoding="utf-8"))
        identity = envelope["payload"]["identity"]
        if digest(identity) != identity_hash:
            raise ValueError(f"Simulation identity digest mismatch: {identity_hash}")
        payload = read_record(path, identity)
        runtime = float(payload["runtime_seconds"])
        if not math.isfinite(runtime) or runtime < 0:
            raise ValueError(f"Invalid simulation runtime in record {identity_hash}.")
        self.payloads[identity_hash] = payload
        self.runtimes[identity_hash] = runtime
        return payload, runtime


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}.")
    return value


def _record_kpis(payload: dict[str, Any]) -> np.ndarray:
    result = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("Simulation record has no result object.")
    rows = result.get("process_rows")
    if not isinstance(rows, list):
        raise ValueError("Simulation record has no process KPI rows.")
    rows_by_metric = {row.get("metric"): row for row in rows if isinstance(row, dict)}
    values = []
    for kpi in KPI_ORDER:
        metric = _KPI_METRICS[kpi]
        row = rows_by_metric.get(metric)
        if row is None:
            raise ValueError(f"Simulation record is missing KPI {kpi}.")
        value = float(row["avg"])
        if not math.isfinite(value):
            raise ValueError(f"Simulation record has a non-finite KPI {kpi}.")
        values.append(value)
    return np.asarray(values, dtype=float)


def _read_sample_map(
    view_dir: Path,
) -> list[tuple[int, str, str, str | None, list[str]]]:
    path = view_dir / "sample_map.sqlite"
    with closing(sqlite3.connect(path)) as connection:
        rows = connection.execute(
            """
            SELECT sample_index, configuration_id, parameter_id,
                   configuration_sha256, simulation_identity_hashes_json
            FROM sample_map ORDER BY sample_index
            """
        ).fetchall()
    result = []
    for row in rows:
        index, configuration_id, parameter_id, config_hash, identities_json = row
        identity_hashes = json.loads(identities_json)
        if (
            not isinstance(configuration_id, str)
            or not configuration_id
            or not isinstance(config_hash, str)
            or len(config_hash) != 64
            or any(character not in "0123456789abcdef" for character in config_hash)
            or not isinstance(identity_hashes, list)
            or not all(isinstance(value, str) for value in identity_hashes)
        ):
            raise ValueError(f"Invalid simulation identity list at sample {index}.")
        result.append(
            (
                int(index),
                str(configuration_id),
                str(config_hash),
                parameter_id,
                identity_hashes,
            )
        )
    return result


def _validate_morris_samples(
    samples: np.ndarray,
    parameter_ids: Sequence[str],
    trajectories: int,
    num_levels: int,
) -> float:
    dimension = len(parameter_ids)
    if dimension < 1 or len(set(parameter_ids)) != dimension:
        raise ValueError("Morris parameter identifiers must be nonempty and unique.")
    expected_shape = (trajectories * (dimension + 1), dimension)
    if samples.shape != expected_shape:
        raise ValueError(f"Design shape {samples.shape} differs from {expected_shape}.")
    if num_levels != MORRIS_LEVELS:
        raise ValueError(f"EXP04 expects {MORRIS_LEVELS} Morris levels.")
    if not np.all(np.isfinite(samples)) or np.any(samples < 0.05 - 1e-12) or np.any(
        samples > 0.95 + 1e-12
    ):
        raise ValueError("Morris samples are non-finite or outside [0.05, 0.95].")
    expected_step = (0.95 - 0.05) * num_levels / (2.0 * (num_levels - 1))
    shaped = samples.reshape(trajectories, dimension + 1, dimension)
    for trajectory_index, trajectory in enumerate(shaped):
        changes = np.diff(trajectory, axis=0)
        changed = np.abs(changes) > 1e-12
        if not np.all(changed.sum(axis=1) == 1) or not np.array_equal(
            changed.sum(axis=0), np.ones(dimension, dtype=int)
        ):
            raise ValueError(
                f"Trajectory {trajectory_index} does not change every factor once."
            )
        if not np.allclose(
            np.abs(changes[changed]), expected_step, rtol=0.0, atol=1e-12
        ):
            raise ValueError(f"Trajectory {trajectory_index} has an invalid step.")
    return float(expected_step)


def _validate_view_identity(
    view_dir: Path, manifest: dict[str, Any], expected_type: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    identity = manifest.get("identity")
    scope = manifest.get("design_scope") or {}
    if not isinstance(identity, dict) or not isinstance(scope, dict):
        raise ValueError("Analysis manifest has no identity or design scope.")
    if manifest.get("experiment") != "EXP04" or manifest.get("state") != "complete":
        raise ValueError("Analysis view is not a completed EXP04 view.")
    if manifest.get("analysis_type") != expected_type:
        raise ValueError(f"Expected {expected_type} analysis view.")
    if digest(identity) != view_dir.name:
        raise ValueError("Analysis view directory does not match its identity hash.")
    if identity.get("analysis_type") != expected_type:
        raise ValueError("Analysis manifest identity type is inconsistent.")
    dataset = identity.get("dataset")
    if dataset not in SUPPORTED_DATASETS:
        raise ValueError(f"Unsupported EXP04 dataset in view: {dataset!r}.")
    fingerprint = identity.get("model_fingerprint")
    if (
        not isinstance(fingerprint, dict)
        or set(fingerprint) != {"json_sha256", "bpmn_sha256"}
        or any(
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
            for value in fingerprint.values()
        )
    ):
        raise ValueError("Analysis view has invalid model fingerprints.")
    requested_cases = identity.get("requested_cases")
    if (
        isinstance(requested_cases, bool)
        or not isinstance(requested_cases, int)
        or requested_cases < 1
    ):
        raise ValueError("Analysis view has an invalid requested case count.")
    return identity, scope


def _validate_record_identity(
    identity: dict[str, Any],
    *,
    dataset: str,
    model_fingerprint: dict[str, str],
    configuration_hash: str,
    requested_cases: int,
    simulation_seed: int,
    replication: int,
    starting_at: str,
    simulator_version: str,
    configuration_generator_version: str,
) -> None:
    expected = {
        "execution_schema_version": 1,
        "dataset": dataset,
        "model_fingerprint": model_fingerprint,
        "configuration_sha256": configuration_hash,
        "requested_cases": requested_cases,
        "simulation_seed": simulation_seed,
        "replication": replication,
        "starting_at": starting_at,
        "simulator": "Prosimos",
        "simulator_version": simulator_version,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
        "configuration_generator_version": configuration_generator_version,
        "completion_diagnostics": True,
        "kpi_contract": list(KPI_ORDER),
        "recovery_record_schema_version": 1,
    }
    for key, value in expected.items():
        if identity.get(key) != value:
            raise ValueError(f"Simulation record has incompatible {key}.")


def _load_morris_view(
    view_dir: Path, store_dir: Path, cache: _RecordCache
) -> MorrisView:
    manifest = _read_json(view_dir / "analysis_manifest.json")
    identity, scope = _validate_view_identity(view_dir, manifest, "morris")
    group = identity.get("group")
    if group not in MORRIS_GROUPS or scope.get("group") != group:
        raise ValueError("Morris group metadata is missing or inconsistent.")
    if scope.get("dataset") != identity.get("dataset"):
        raise ValueError("Morris dataset metadata is inconsistent.")
    if scope.get("model_fingerprint") != identity.get("model_fingerprint"):
        raise ValueError("Morris model fingerprint differs between scope and identity.")
    if digest(scope) != identity.get("design_scope_sha256"):
        raise ValueError("Morris design-scope checksum does not match the identity.")
    if scope.get("generator_version") != CONFIGURATION_GENERATOR_VERSION:
        raise ValueError("Morris configuration generator version is missing or mismatched.")
    if identity.get("execution_implementation_version") != EXECUTION_IMPLEMENTATION_VERSION:
        raise ValueError("Morris execution implementation version is incompatible.")
    source_seeds = identity.get("simulation_seeds")
    if (
        not isinstance(source_seeds, list)
        or not source_seeds
        or any(
            isinstance(seed, bool) or not isinstance(seed, int) or seed < 0
            for seed in source_seeds
        )
        or len(set(source_seeds)) != len(source_seeds)
    ):
        raise ValueError("Morris simulation seed list is invalid.")
    if scope.get("simulator") != "Prosimos":
        raise ValueError("Morris view was not generated for Prosimos.")
    if scope.get("kpi_contract") != list(KPI_ORDER):
        raise ValueError("Morris KPI contract is incompatible.")
    if isinstance(identity.get("n_trajectories"), bool) or not isinstance(
        identity.get("n_trajectories"), int
    ):
        raise ValueError("Morris trajectory count is invalid.")

    with np.load(view_dir / "morris_design.npz", allow_pickle=False) as design:
        samples = np.asarray(design["samples"], dtype=float)
        parameter_ids = design["parameter_ids"].astype(str).tolist()
    if identity.get("design_sha256") != _array_sha256(samples):
        raise ValueError("Morris design matrix checksum differs from its identity.")
    if parameter_ids != scope.get("parameter_ids"):
        raise ValueError("Morris parameter order differs from the saved design scope.")
    trajectories = int(identity["n_trajectories"])
    num_levels = int(scope.get("num_levels", 0))
    step = _validate_morris_samples(samples, parameter_ids, trajectories, num_levels)
    problem = _read_json(view_dir / "morris_problem.json")
    problem_spec = problem.get("problem")
    if (
        not isinstance(problem_spec, dict)
        or int(problem_spec.get("num_vars", -1)) != len(parameter_ids)
        or len(problem_spec.get("names", [])) != len(parameter_ids)
        or len(set(problem_spec.get("names", []))) != len(parameter_ids)
        or len(problem_spec.get("groups", [])) != len(parameter_ids)
        or len(set(problem_spec.get("groups", []))) != len(parameter_ids)
        or problem_spec.get("bounds") != [[0.05, 0.95]] * len(parameter_ids)
        or problem_spec != scope.get("problem")
        or problem_spec != scope.get("problem")
        or int(problem.get("num_levels", 0)) != num_levels
        or int(problem.get("n_trajectories", 0)) != trajectories
        or not math.isclose(float(problem.get("morris_delta", -1)), step)
        or problem.get("configuration_g") != scope.get("configuration_g")
        or problem.get("excluded_parameters") != scope.get("excluded_parameters")
    ):
        raise ValueError("Saved Morris problem metadata differs from its design.")
    if int(manifest.get("configuration_count", -1)) != samples.shape[0]:
        raise ValueError("Morris manifest configuration count differs from the design.")

    array_manifest = _read_json(view_dir / "kpi_arrays_manifest.json")
    with np.load(view_dir / "kpi_arrays.npz", allow_pickle=False) as arrays:
        values = np.asarray(arrays["kpi_values"], dtype=float)
        kpi_names = arrays["kpi_names"].astype(str).tolist()
        simulation_seeds = arrays["simulation_seeds"].astype(int).tolist()
        array_hashes = arrays["configuration_sha256"].astype(str).tolist()
    expected_shape = (
        samples.shape[0],
        len(identity["simulation_seeds"]),
        len(KPI_ORDER),
    )
    if (
        values.shape != expected_shape
        or not np.all(np.isfinite(values))
        or kpi_names != list(KPI_ORDER)
        or simulation_seeds != list(identity["simulation_seeds"])
        or len(set(simulation_seeds)) != len(simulation_seeds)
        or array_manifest.get("shape") != list(expected_shape)
        or array_manifest.get("axes")
        != ["configuration_in_design_order", "replication", "KPI"]
    ):
        raise ValueError("KPI arrays are incomplete, invalid, or in the wrong order.")
    mappings = _read_sample_map(view_dir)
    if len(mappings) != samples.shape[0] or len(array_hashes) != len(mappings):
        raise ValueError("Morris sample map or KPI configuration hashes are incomplete.")

    configuration_hashes: list[str] = []
    identity_hashes: list[list[str]] = []
    record_runtimes: dict[str, float] = {}
    requested_cases = int(identity["requested_cases"])
    model_fingerprint = identity["model_fingerprint"]
    starting_at = str(scope["starting_at"])
    simulator_version = str(scope["simulator_version"])
    for expected_index, (
        index,
        _configuration_id,
        config_hash,
        parameter_id,
        hashes,
    ) in enumerate(mappings):
        if index != expected_index or parameter_id is not None:
            raise ValueError("Morris sample map is out of order or has parameter IDs.")
        if config_hash != array_hashes[expected_index]:
            raise ValueError("Morris sample-map configuration hash differs from KPI array.")
        if len(hashes) != len(simulation_seeds):
            raise ValueError(f"Sample {index} has an incomplete replication mapping.")
        configuration_hashes.append(config_hash)
        identity_hashes.append(hashes)
        for replication_index, (identity_hash, simulation_seed) in enumerate(
            zip(hashes, simulation_seeds), start=1
        ):
            payload, runtime = cache.read(identity_hash)
            record_identity = payload["identity"]
            _validate_record_identity(
                record_identity,
                dataset=str(identity["dataset"]),
                model_fingerprint=model_fingerprint,
                configuration_hash=config_hash,
                requested_cases=requested_cases,
                simulation_seed=int(simulation_seed),
                replication=replication_index,
                starting_at=starting_at,
                simulator_version=simulator_version,
                configuration_generator_version=str(scope["generator_version"]),
            )
            expected_kpis = _record_kpis(payload)
            if not np.array_equal(
                expected_kpis, values[expected_index, replication_index - 1]
            ):
                raise ValueError(
                    f"KPI array differs from its simulation record at sample {index}."
                )
            record_runtimes[identity_hash] = runtime

    return MorrisView(
        path=view_dir,
        manifest=manifest,
        samples=samples,
        parameter_ids=parameter_ids,
        configuration_hashes=configuration_hashes,
        simulation_identity_hashes=identity_hashes,
        values=values,
        record_runtime_seconds=record_runtimes,
    )


def _load_rn_view(view_dir: Path, store_dir: Path, cache: _RecordCache) -> RNView:
    manifest = _read_json(view_dir / "analysis_manifest.json")
    identity, scope = _validate_view_identity(
        view_dir, manifest, "resource_number_paired_intervention"
    )
    if identity.get("morris_indices_applicable") is not False:
        raise ValueError("RN analysis must not claim Morris-index applicability.")
    seeds = [int(value) for value in identity["simulation_seeds"]]
    with np.load(view_dir / "kpi_arrays.npz", allow_pickle=False) as arrays:
        values = np.asarray(arrays["kpi_values"], dtype=float)
        kpi_names = arrays["kpi_names"].astype(str).tolist()
        array_seeds = arrays["simulation_seeds"].astype(int).tolist()
        config_hashes = arrays["configuration_sha256"].astype(str).tolist()
    mappings = _read_sample_map(view_dir)
    array_manifest = _read_json(view_dir / "kpi_arrays_manifest.json")
    if (
        values.shape != (int(manifest["configuration_count"]), len(seeds), len(KPI_ORDER))
        or not np.all(np.isfinite(values))
        or kpi_names != list(KPI_ORDER)
        or array_seeds != seeds
        or len(set(seeds)) != len(seeds)
        or len(mappings) != values.shape[0]
        or config_hashes != [row[2] for row in mappings]
        or array_manifest.get("shape") != list(values.shape)
        or array_manifest.get("axes")
        != ["configuration_in_design_order", "replication", "KPI"]
    ):
        raise ValueError("RN KPI arrays or sample map are incomplete or invalid.")
    if (
        not mappings
        or mappings[0][1] != "baseline"
        or mappings[0][3] is not None
    ):
        raise ValueError("RN configuration zero must be its shared baseline.")
    for index, row in enumerate(mappings):
        if row[0] != index or len(row[4]) != len(seeds):
            raise ValueError("RN sample map is out of order or has missing replications.")

    pairs_manifest = _read_json(view_dir / "rn_pairs.json")
    if pairs_manifest.get("pairing_state") != "verified":
        raise ValueError("RN baseline pairing is not verified.")
    if pairs_manifest.get("morris_indices_applicable") is not False:
        raise ValueError("RN pair manifest incorrectly applies Morris indices.")
    pair_rows = pairs_manifest.get("pairs")
    if not isinstance(pair_rows, list):
        raise ValueError("RN pair manifest has no pair rows.")
    pair_ids = []
    record_runtimes: dict[str, float] = {}
    model_fingerprint = identity["model_fingerprint"]
    requested_cases = int(identity["requested_cases"])
    starting_at = str(identity["starting_at"])
    simulator_version = str(identity["simulator_version"])
    for pair in pair_rows:
        parameter_id = str(pair["parameter_id"])
        baseline_index = int(pair["baseline_sample_index"])
        intervention_index = int(pair["intervention_sample_index"])
        if baseline_index != 0 or intervention_index <= 0 or intervention_index >= len(mappings):
            raise ValueError(f"RN pair has invalid sample indices for {parameter_id}.")
        if mappings[intervention_index][3] != parameter_id:
            raise ValueError(f"RN parameter ID differs from sample map for {parameter_id}.")
        replications = pair.get("replications")
        if not isinstance(replications, list) or len(replications) != len(seeds):
            raise ValueError(f"RN pair has an incomplete replication list for {parameter_id}.")
        for replication_index, replication in enumerate(replications):
            baseline_hash = mappings[0][4][replication_index]
            intervention_hash = mappings[intervention_index][4][replication_index]
            if (
                replication.get("baseline_simulation_identity_sha256") != baseline_hash
                or replication.get("intervention_simulation_identity_sha256")
                != intervention_hash
                or int(replication.get("simulation_seed", -1)) != seeds[replication_index]
                or pair.get("baseline_configuration_id") != "baseline"
                or pair.get("configuration_id") != mappings[intervention_index][1]
            ):
                raise ValueError(f"RN pair identity mapping is incompatible for {parameter_id}.")
            for sample_index, identity_hash in (
                (baseline_index, baseline_hash),
                (intervention_index, intervention_hash),
            ):
                payload, runtime = cache.read(identity_hash)
                record_identity = payload["identity"]
                _validate_record_identity(
                    record_identity,
                    dataset=str(identity["dataset"]),
                    model_fingerprint=model_fingerprint,
                    configuration_hash=mappings[sample_index][2],
                    requested_cases=requested_cases,
                    simulation_seed=seeds[replication_index],
                    replication=replication_index + 1,
                    starting_at=starting_at,
                    simulator_version=simulator_version,
                    configuration_generator_version=str(
                        identity["configuration_generator_version"]
                    ),
                )
                if not np.array_equal(
                    _record_kpis(payload), values[sample_index, replication_index]
                ):
                    raise ValueError(
                        f"RN KPI array differs from its record for {parameter_id}."
                    )
                record_runtimes[identity_hash] = runtime
        pair_ids.append(parameter_id)
    if (
        len(set(pair_ids)) != len(pair_ids)
        or pair_ids != identity.get("resource_parameter_ids")
        or len(pair_ids) != len(mappings) - 1
    ):
        raise ValueError("RN pair manifest contains duplicate resource parameters.")
    return RNView(
        path=view_dir,
        manifest=manifest,
        values=values,
        pairs=pair_rows,
        parameter_ids=pair_ids,
        record_runtime_seconds=record_runtimes,
    )


def _ee_tensor(samples: np.ndarray, outputs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    trajectories, edges, dimension = _trajectory_shape(samples)
    shaped_x = samples.reshape(trajectories, edges + 1, dimension)
    shaped_y = outputs.reshape(trajectories, edges + 1, outputs.shape[1])
    effects = np.empty((trajectories, dimension, outputs.shape[1]), dtype=float)
    edge_changes = np.empty_like(effects)
    for trajectory_index in range(trajectories):
        for edge_index in range(edges):
            dx = shaped_x[trajectory_index, edge_index + 1] - shaped_x[
                trajectory_index, edge_index
            ]
            changed = np.flatnonzero(np.abs(dx) > 1e-12)
            if len(changed) != 1:
                raise ValueError("Morris edge ordering is invalid.")
            factor = int(changed[0])
            dy = shaped_y[trajectory_index, edge_index + 1] - shaped_y[
                trajectory_index, edge_index
            ]
            normalized_delta = dx[factor] / (_BOUNDS[1] - _BOUNDS[0])
            effects[trajectory_index, factor] = dy / normalized_delta
            edge_changes[trajectory_index, factor] = dy
    return effects, edge_changes


def calculate_morris_statistics(
    samples: np.ndarray,
    outputs: np.ndarray,
    parameter_ids: Sequence[str],
    *,
    num_levels: int = MORRIS_LEVELS,
    bootstrap_resamples: int = 2000,
    bootstrap_seed: int = 100,
) -> list[dict[str, Any]]:
    """Calculate signed Morris statistics from ordered design rows and KPI values."""
    samples = np.asarray(samples, dtype=float)
    outputs = np.asarray(outputs, dtype=float)
    if outputs.ndim == 1:
        outputs = outputs[:, None]
    if outputs.ndim != 2 or outputs.shape[0] != samples.shape[0]:
        raise ValueError("KPI outputs must have one row per ordered Morris sample.")
    if outputs.shape[1] < 1:
        raise ValueError("At least one simulation replication is required.")
    if (
        isinstance(bootstrap_resamples, bool)
        or not isinstance(bootstrap_resamples, int)
        or bootstrap_resamples < 100
    ):
        raise ValueError("bootstrap_resamples must be an integer of at least 100.")
    if (
        isinstance(bootstrap_seed, bool)
        or not isinstance(bootstrap_seed, int)
        or bootstrap_seed < 0
    ):
        raise ValueError("bootstrap_seed must be a nonnegative integer.")
    if not np.all(np.isfinite(outputs)):
        raise ValueError("KPI outputs contain missing or non-finite values.")
    trajectories, _, dimension = _trajectory_shape(samples)
    if dimension != len(parameter_ids):
        raise ValueError("Morris parameter identifiers do not match design dimension.")
    _validate_morris_samples(
        samples, parameter_ids, trajectories, num_levels
    )
    effects, edge_changes = _ee_tensor(samples, outputs)
    aggregate_effects = np.mean(effects, axis=2)
    intervals = _bootstrap_mu_star_matrix(
        effects, resamples=bootstrap_resamples, seed=int(bootstrap_seed)
    )
    rows = []
    for parameter_index, parameter_id in enumerate(parameter_ids):
        low, high, method = intervals[parameter_index]
        values = aggregate_effects[:, parameter_index]
        rows.append(
            {
                "parameter_id": str(parameter_id),
                "mu": float(np.mean(values)),
                "mu_star": float(np.mean(np.abs(values))),
                "sigma": (
                    float(np.std(values, ddof=1)) if trajectories > 1 else None
                ),
                "mean_absolute_step_impact": float(
                    np.mean(
                        np.abs(
                            np.mean(edge_changes[:, parameter_index, :], axis=1)
                        )
                    )
                ),
                "mu_star_ci_low": low,
                "mu_star_ci_high": high,
                "mu_star_ci_width": (
                    high - low if low is not None and high is not None else None
                ),
                "bootstrap_method": method,
                "replication_count": outputs.shape[1],
            }
        )
    return rows


def _trajectory_shape(samples: np.ndarray) -> tuple[int, int, int]:
    if samples.ndim != 2 or samples.shape[1] < 1:
        raise ValueError("Morris samples must be a nonempty two-dimensional array.")
    dimension = samples.shape[1]
    rows_per_trajectory = dimension + 1
    if samples.shape[0] % rows_per_trajectory:
        raise ValueError("Morris sample count is not divisible by D+1.")
    trajectories = samples.shape[0] // rows_per_trajectory
    return trajectories, rows_per_trajectory - 1, dimension


def _bootstrap_mu_star_matrix(
    effects: np.ndarray,
    *,
    resamples: int,
    seed: int,
) -> list[tuple[float | None, float | None, str]]:
    trajectories, dimensions, replications = effects.shape
    if trajectories < 2:
        return [
            (None, None, "undefined_fewer_than_two_trajectories")
            for _ in range(dimensions)
        ]
    if (
        isinstance(resamples, bool)
        or not isinstance(resamples, int)
        or resamples < 100
    ):
        raise ValueError("bootstrap_resamples must be at least 100.")
    rng = np.random.default_rng(seed)
    bootstrap_values = np.empty((resamples, dimensions), dtype=float)
    batch_size = 16
    for start in range(0, resamples, batch_size):
        stop = min(start + batch_size, resamples)
        batch_count = stop - start
        trajectory_indices = rng.integers(
            0, trajectories, size=(batch_count, trajectories)
        )
        replication_indices = rng.integers(
            0, replications, size=(batch_count, replications)
        )
        selected = np.take(effects, replication_indices, axis=2)
        mean_by_draw = np.mean(selected, axis=3).transpose(2, 0, 1)
        draw_indices = np.arange(batch_count)[:, None]
        sampled_trajectories = mean_by_draw[
            draw_indices, trajectory_indices
        ]
        bootstrap_values[start:stop] = np.mean(
            np.abs(sampled_trajectories), axis=1
        )
    tail = (1.0 - BOOTSTRAP_CONFIDENCE) / 2.0
    intervals = np.quantile(bootstrap_values, [tail, 1.0 - tail], axis=0)
    return [
        (
            float(intervals[0, dimension]),
            float(intervals[1, dimension]),
            (
                "trajectory_cluster_bootstrap_single_replication"
                if replications == 1
                else "trajectory_and_replication_cluster_bootstrap"
            ),
        )
        for dimension in range(dimensions)
    ]


def _seed_for_bootstrap(base_seed: int, view_id: str, kpi: str, parameter_id: str) -> int:
    token = digest([view_id, kpi, parameter_id])
    return (int(base_seed) + int(token[:16], 16)) % (2**63 - 1)


def _base_provenance(view: MorrisView | RNView) -> dict[str, Any]:
    identity = view.identity
    result = {
        "analysis_view_id": view.view_id,
        "analysis_view_path": str(view.path),
        "dataset": view.dataset,
        "group": identity.get("group", "RN"),
        "model_fingerprint": identity.get("model_fingerprint"),
        "requested_cases": identity.get("requested_cases"),
        "simulation_seeds": list(view.simulation_seeds),
        "replication_count": len(view.simulation_seeds),
        "simulator": identity.get("simulator", "Prosimos"),
        "simulator_version": identity.get("simulator_version"),
        "starting_at": identity.get("starting_at")
        or view.manifest.get("design_scope", {}).get("starting_at"),
        "execution_implementation_version": identity.get(
            "execution_implementation_version"
        ),
        "configuration_generator_version": identity.get(
            "configuration_generator_version"
        )
        or view.manifest.get("design_scope", {}).get("generator_version"),
        "configuration_count": view.manifest.get("configuration_count"),
    }
    if isinstance(view, MorrisView):
        result.update(
            {
                "sampling_seed": view.sampling_seed,
                "calendar_seed": view.scope.get("calendar_seed"),
                "num_levels": view.scope.get("num_levels"),
                "trajectory_count": view.trajectories,
                "design_sha256": identity.get("design_sha256"),
                "design_scope_sha256": identity.get("design_scope_sha256"),
                "configuration_g": view.scope.get("configuration_g"),
                "parameter_ids": list(view.parameter_ids),
                "morris_effect_normalization": MORRIS_EFFECT_NORMALIZATION,
                "morris_sample_bounds": list(_BOUNDS),
                "reporting_implementation_version": REPORTING_IMPLEMENTATION_VERSION,
            }
        )
    else:
        result.update(
            {
                "calendar_seed": identity.get("calendar_seed"),
                "morris_indices_applicable": False,
                "parameter_ids": list(view.parameter_ids),
            }
        )
    return result


def _analysis_rows(
    view: MorrisView,
    *,
    bootstrap_resamples: int,
    bootstrap_seed: int,
    near_tie_abs_tolerance: float,
    near_tie_rel_tolerance: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    index_rows: list[dict[str, Any]] = []
    ee_rows: list[dict[str, Any]] = []
    rank_rows_by_kpi: dict[str, list[dict[str, Any]]] = {}
    provenance = _base_provenance(view)
    shaped_x = view.samples.reshape(
        view.trajectories, len(view.parameter_ids) + 1, len(view.parameter_ids)
    )
    for kpi_index, kpi in enumerate(KPI_ORDER):
        output_by_replication = view.values[:, :, kpi_index]
        effects, edge_changes = _ee_tensor(view.samples, output_by_replication)
        mean_effects = np.mean(effects, axis=2)
        bootstrap_intervals = _bootstrap_mu_star_matrix(
            effects,
            resamples=bootstrap_resamples,
            seed=_seed_for_bootstrap(
                bootstrap_seed, view.view_id, kpi, "__all_parameters__"
            ),
        )
        for parameter_index, parameter_id in enumerate(view.parameter_ids):
            low, high, bootstrap_method = bootstrap_intervals[parameter_index]
            aggregate = {
                "mu": float(np.mean(mean_effects[:, parameter_index])),
                "mu_star": float(np.mean(np.abs(mean_effects[:, parameter_index]))),
                "sigma": (
                    float(np.std(mean_effects[:, parameter_index], ddof=1))
                    if view.trajectories > 1
                    else None
                ),
                "mean_absolute_step_impact": float(
                    np.mean(np.abs(np.mean(edge_changes[:, parameter_index, :], axis=1)))
                ),
                "mu_star_ci_low": low,
                "mu_star_ci_high": high,
                "mu_star_ci_width": (
                    high - low if low is not None and high is not None else None
                ),
                "bootstrap_method": bootstrap_method,
                "sigma_status": (
                    "defined"
                    if view.trajectories > 1
                    else "undefined_fewer_than_two_trajectories"
                ),
                "mu_star_ci_status": bootstrap_method,
                "index_scope": "mean_over_simulation_replications",
                "replication_index": None,
                "simulation_seed": None,
            }
            index_rows.append(
                {
                    **provenance,
                    "kpi": kpi,
                    "parameter_id": parameter_id,
                    **aggregate,
                    "result_status": (
                        "defined"
                        if view.trajectories > 1
                        else "partial_undefined_single_trajectory"
                    ),
                }
            )
            for replication_index, simulation_seed in enumerate(
                view.simulation_seeds
            ):
                single = effects[:, parameter_index, replication_index]
                index_rows.append(
                    {
                        **provenance,
                        "kpi": kpi,
                        "parameter_id": parameter_id,
                        "mu": float(np.mean(single)),
                        "mu_star": float(np.mean(np.abs(single))),
                        "sigma": (
                            float(np.std(single, ddof=1))
                            if view.trajectories > 1
                            else None
                        ),
                        "mean_absolute_step_impact": float(
                            np.mean(
                                np.abs(
                                    edge_changes[
                                        :, parameter_index, replication_index
                                    ]
                                )
                            )
                        ),
                        "mu_star_ci_low": None,
                        "mu_star_ci_high": None,
                        "mu_star_ci_width": None,
                        "bootstrap_method": "not_bootstrapped_for_single_replication_view",
                        "sigma_status": (
                            "defined"
                            if view.trajectories > 1
                            else "undefined_fewer_than_two_trajectories"
                        ),
                        "mu_star_ci_status": (
                            "not_bootstrapped_for_single_replication_view"
                        ),
                        "index_scope": "single_simulation_replication",
                        "replication_index": replication_index + 1,
                        "simulation_seed": int(simulation_seed),
                        "result_status": (
                            "defined"
                            if view.trajectories > 1
                            else "sigma_undefined_single_trajectory"
                        ),
                    }
                )

        aggregate_rows = [
            row
            for row in index_rows
            if row["analysis_view_id"] == view.view_id
            and row["kpi"] == kpi
            and row["index_scope"] == "mean_over_simulation_replications"
        ]
        _rank_rows(
            aggregate_rows,
            near_tie_abs_tolerance=near_tie_abs_tolerance,
            near_tie_rel_tolerance=near_tie_rel_tolerance,
        )
        rank_rows_by_kpi[kpi] = aggregate_rows

        for trajectory_index in range(view.trajectories):
            for edge_index in range(len(view.parameter_ids)):
                before_index = trajectory_index * (len(view.parameter_ids) + 1) + edge_index
                after_index = before_index + 1
                before = shaped_x[trajectory_index, edge_index]
                after = shaped_x[trajectory_index, edge_index + 1]
                changed_parameter = int(
                    np.flatnonzero(np.abs(after - before) > 1e-12)[0]
                )
                dx = float(after[changed_parameter] - before[changed_parameter])
                normalized_dx = dx / (_BOUNDS[1] - _BOUNDS[0])
                dy_by_replication = (
                    output_by_replication[after_index]
                    - output_by_replication[before_index]
                )
                signed_by_replication = effects[
                    trajectory_index, changed_parameter, :
                ]
                for replication_index, simulation_seed in enumerate(
                    view.simulation_seeds
                ):
                    ee_rows.append(
                        {
                            **provenance,
                            "kpi": kpi,
                            "parameter_id": view.parameter_ids[changed_parameter],
                            "trajectory_index": trajectory_index + 1,
                            "edge_index": edge_index + 1,
                            "sample_from": before_index,
                            "sample_to": after_index,
                            "input_delta": dx,
                            "normalized_input_delta": normalized_dx,
                            "kpi_delta": float(dy_by_replication[replication_index]),
                            "signed_elementary_effect": float(
                                signed_by_replication[replication_index]
                            ),
                            "simulation_seed": int(simulation_seed),
                            "replication_index": replication_index + 1,
                            "simulation_identity_hashes_from": (
                                view.simulation_identity_hashes[before_index]
                            ),
                            "simulation_identity_hashes_to": (
                                view.simulation_identity_hashes[after_index]
                            ),
                            "configuration_sha256_from": view.configuration_hashes[
                                before_index
                            ],
                            "configuration_sha256_to": view.configuration_hashes[
                                after_index
                            ],
                        }
                    )
                ee_rows.append(
                    {
                        **provenance,
                        "kpi": kpi,
                        "parameter_id": view.parameter_ids[changed_parameter],
                        "trajectory_index": trajectory_index + 1,
                        "edge_index": edge_index + 1,
                        "sample_from": before_index,
                        "sample_to": after_index,
                        "input_delta": dx,
                        "normalized_input_delta": normalized_dx,
                        "kpi_delta": float(np.mean(dy_by_replication)),
                        "signed_elementary_effect": float(
                            np.mean(signed_by_replication)
                        ),
                        "simulation_seed": None,
                        "replication_index": None,
                        "index_scope": "mean_over_simulation_replications",
                        "simulation_identity_hashes_from": (
                            view.simulation_identity_hashes[before_index]
                        ),
                        "simulation_identity_hashes_to": (
                            view.simulation_identity_hashes[after_index]
                        ),
                        "configuration_sha256_from": view.configuration_hashes[
                            before_index
                        ],
                        "configuration_sha256_to": view.configuration_hashes[
                            after_index
                        ],
                    }
                )
    return index_rows, ee_rows, rank_rows_by_kpi


def _rank_rows(
    rows: list[dict[str, Any]],
    *,
    near_tie_abs_tolerance: float,
    near_tie_rel_tolerance: float,
) -> None:
    ordered = sorted(rows, key=lambda row: (-row["mu_star"], row["parameter_id"]))
    scores = np.asarray([row["mu_star"] for row in ordered], dtype=float)
    ranks = rankdata(-scores, method="average")
    for index, row in enumerate(ordered):
        score = float(row["mu_star"])
        exact_ties = [
            candidate["parameter_id"]
            for candidate in ordered
            if candidate["parameter_id"] != row["parameter_id"]
            and candidate["mu_star"] == score
        ]
        near_ties = []
        for candidate in ordered:
            if candidate["parameter_id"] == row["parameter_id"]:
                continue
            other = float(candidate["mu_star"])
            tolerance = max(
                near_tie_abs_tolerance,
                near_tie_rel_tolerance * max(abs(score), abs(other)),
            )
            if abs(score - other) <= tolerance:
                near_ties.append(candidate["parameter_id"])
        row["rank"] = float(ranks[index])
        row["exact_tie_parameter_ids"] = sorted(exact_ties)
        row["near_tie_parameter_ids"] = sorted(near_ties)
        row["is_exact_tie"] = bool(exact_ties)
        row["is_near_tie"] = bool(near_ties)


def _pairwise_order_agreement(
    first: dict[str, float], second: dict[str, float]
) -> tuple[float | None, int, int]:
    common = sorted(set(first).intersection(second))
    concordant = 0
    comparable = 0
    for first_id, second_id in itertools.combinations(common, 2):
        first_delta = first[first_id] - first[second_id]
        second_delta = second[first_id] - second[second_id]
        if first_delta == 0 or second_delta == 0:
            continue
        comparable += 1
        if first_delta * second_delta > 0:
            concordant += 1
    return (
        concordant / comparable if comparable else None,
        concordant,
        comparable,
    )


def _top_k_summary(
    first: dict[str, float], second: dict[str, float], k: int
) -> dict[str, Any]:
    effective_k = min(k, len(first), len(second))
    first_order = sorted(first, key=lambda key: (-first[key], key))
    second_order = sorted(second, key=lambda key: (-second[key], key))
    first_top = set(first_order[:effective_k])
    second_top = set(second_order[:effective_k])
    union = first_top | second_top
    first_boundary_ties = []
    second_boundary_ties = []
    if effective_k:
        first_boundary = first[first_order[effective_k - 1]]
        second_boundary = second[second_order[effective_k - 1]]
        first_boundary_ties = sorted(
            key for key, value in first.items() if value == first_boundary
        )
        second_boundary_ties = sorted(
            key for key, value in second.items() if value == second_boundary
        )
    return {
        "requested_k": k,
        "effective_k": effective_k,
        "first_top_parameter_ids": sorted(first_top),
        "second_top_parameter_ids": sorted(second_top),
        "top_k_agreement": first_top == second_top,
        "top_k_overlap_count": len(first_top & second_top),
        "top_k_overlap_fraction": (
            len(first_top & second_top) / effective_k if effective_k else None
        ),
        "top_k_jaccard": len(first_top & second_top) / len(union) if union else None,
        "first_top_k_boundary_tied": len(first_boundary_ties) > 1,
        "second_top_k_boundary_tied": len(second_boundary_ties) > 1,
        "first_top_k_boundary_tie_parameter_ids": first_boundary_ties,
        "second_top_k_boundary_tie_parameter_ids": second_boundary_ties,
    }


def _compare_rankings(
    first_rows: Sequence[dict[str, Any]],
    second_rows: Sequence[dict[str, Any]],
    *,
    comparison_type: str,
    first_view_id: str,
    second_view_id: str,
) -> list[dict[str, Any]]:
    first = {str(row["parameter_id"]): float(row["mu_star"]) for row in first_rows}
    second = {str(row["parameter_id"]): float(row["mu_star"]) for row in second_rows}
    if set(first) != set(second) or len(first) < 1:
        return [
            {
                "comparison_type": comparison_type,
                "first_analysis_view_id": first_view_id,
                "second_analysis_view_id": second_view_id,
                "comparison_status": "incompatible_parameter_inventory",
                "common_parameter_count": len(set(first).intersection(second)),
            }
        ]
    first_values = np.asarray([first[key] for key in sorted(first)])
    second_values = np.asarray([second[key] for key in sorted(first)])
    spearman_value = None
    spearman_status = "undefined_fewer_than_two_parameters"
    if len(first) >= 2:
        result = spearmanr(first_values, second_values)
        if math.isfinite(float(result.statistic)):
            spearman_value = float(result.statistic)
            spearman_status = "defined"
        else:
            spearman_status = "undefined_constant_ranking"
    order_agreement, concordant, comparable = _pairwise_order_agreement(
        first, second
    )
    per_parameter = [
        {
            "parameter_id": parameter_id,
            "first_mu_star": first[parameter_id],
            "second_mu_star": second[parameter_id],
            "absolute_mu_star_change": abs(second[parameter_id] - first[parameter_id]),
            "relative_mu_star_change": (
                abs(second[parameter_id] - first[parameter_id])
                / max(abs(first[parameter_id]), abs(second[parameter_id]), 1e-12)
            ),
        }
        for parameter_id in sorted(first)
    ]
    first_widths = [
        float(row["mu_star_ci_width"])
        for row in first_rows
        if row.get("mu_star_ci_width") is not None
    ]
    second_widths = [
        float(row["mu_star_ci_width"])
        for row in second_rows
        if row.get("mu_star_ci_width") is not None
    ]
    common = {
        "comparison_type": comparison_type,
        "first_analysis_view_id": first_view_id,
        "second_analysis_view_id": second_view_id,
        "comparison_status": "comparable",
        "common_parameter_count": len(first),
        "spearman_rank_correlation": spearman_value,
        "spearman_status": spearman_status,
        "pairwise_order_agreement": order_agreement,
        "pairwise_concordant_pairs": concordant,
        "pairwise_comparable_pairs": comparable,
        "mean_absolute_mu_star_change": float(
            np.mean([row["absolute_mu_star_change"] for row in per_parameter])
        ),
        "maximum_relative_mu_star_change": max(
            row["relative_mu_star_change"] for row in per_parameter
        ),
        "mean_first_mu_star_ci_width": (
            float(np.mean(first_widths)) if first_widths else None
        ),
        "mean_second_mu_star_ci_width": (
            float(np.mean(second_widths)) if second_widths else None
        ),
        "per_parameter_index_changes": per_parameter,
    }
    return [
        {**common, **_top_k_summary(first, second, k)}
        for k in (1, 3, 5, 10)
    ]


def _compatible_morris_pair(
    first: MorrisView, second: MorrisView, difference: str
) -> bool:
    first_scope = first.scope
    second_scope = second.scope
    first_identity = first.identity
    second_identity = second.identity
    stable_scope_keys = (
        "dataset",
        "group",
        "calendar_seed",
        "num_levels",
        "configuration_g",
        "requested_cases",
        "starting_at",
        "simulator",
        "simulator_version",
        "kpi_contract",
        "model_fingerprint",
        "parameter_ids",
    )
    if any(first_scope.get(key) != second_scope.get(key) for key in stable_scope_keys):
        return False
    if first.dataset != second.dataset or first.group != second.group:
        return False
    if difference == "sampling_seed":
        return (
            first.trajectories == second.trajectories
            and first.simulation_seeds == second.simulation_seeds
            and first.sampling_seed != second.sampling_seed
        )
    if difference == "trajectory_count":
        return (
            first.sampling_seed == second.sampling_seed
            and first.simulation_seeds == second.simulation_seeds
            and first.trajectories != second.trajectories
        )
    if difference == "replication_count":
        return (
            first.sampling_seed == second.sampling_seed
            and first.trajectories == second.trajectories
            and len(first.simulation_seeds) != len(second.simulation_seeds)
            and (
                first.simulation_seeds == second.simulation_seeds[: len(first.simulation_seeds)]
                or second.simulation_seeds == first.simulation_seeds[: len(second.simulation_seeds)]
            )
        )
    return False


def _ranking_stability(
    morris_views: Sequence[MorrisView],
    ranks_by_view_kpi: dict[tuple[str, str], list[dict[str, Any]]],
    rn_rows: Sequence[dict[str, Any]],
    *,
    convergence_mu_star_relative_tolerance: float | None,
    convergence_minimum_spearman: float | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    stability: list[dict[str, Any]] = []
    convergence: list[dict[str, Any]] = []
    for first, second in itertools.combinations(morris_views, 2):
        for difference in ("sampling_seed", "trajectory_count", "replication_count"):
            if not _compatible_morris_pair(first, second, difference):
                continue
            for kpi in KPI_ORDER:
                first_rows = ranks_by_view_kpi.get((first.view_id, kpi), [])
                second_rows = ranks_by_view_kpi.get((second.view_id, kpi), [])
                if not first_rows or not second_rows:
                    continue
                for row in _compare_rankings(
                    first_rows,
                    second_rows,
                    comparison_type=difference,
                    first_view_id=first.view_id,
                    second_view_id=second.view_id,
                ):
                    row.update(
                        {
                            "dataset": first.dataset,
                            "group": first.group,
                            "kpi": kpi,
                            "first_sampling_seed": first.sampling_seed,
                            "second_sampling_seed": second.sampling_seed,
                            "first_trajectory_count": first.trajectories,
                            "second_trajectory_count": second.trajectories,
                            "first_replication_count": len(first.simulation_seeds),
                            "second_replication_count": len(second.simulation_seeds),
                            "first_simulation_seeds": list(first.simulation_seeds),
                            "second_simulation_seeds": list(second.simulation_seeds),
                        }
                    )
                    stability.append(row)
                    if difference == "trajectory_count":
                        first_samples = first.samples
                        second_samples = second.samples
                        prefix = (
                            second.trajectories > first.trajectories
                            and np.array_equal(
                                first_samples,
                                second_samples[: first_samples.shape[0]],
                            )
                        ) or (
                            first.trajectories > second.trajectories
                            and np.array_equal(
                                second_samples,
                                first_samples[: second_samples.shape[0]],
                            )
                        )
                        mu_tolerance_met = (
                            convergence_mu_star_relative_tolerance is not None
                            and row.get("maximum_relative_mu_star_change") is not None
                            and row["maximum_relative_mu_star_change"]
                            <= convergence_mu_star_relative_tolerance
                        )
                        rank_threshold_met = (
                            convergence_minimum_spearman is not None
                            and row.get("spearman_rank_correlation") is not None
                            and row["spearman_rank_correlation"]
                            >= convergence_minimum_spearman
                        )
                        if convergence_mu_star_relative_tolerance is None or (
                            convergence_minimum_spearman is None
                        ):
                            candidate = None
                            status = "thresholds_not_fully_configured"
                        elif not prefix:
                            candidate = False
                            status = "trajectory_prefix_not_verified"
                        else:
                            candidate = bool(mu_tolerance_met and rank_threshold_met)
                            status = (
                                "candidate_thresholds_met"
                                if candidate
                                else "thresholds_not_met"
                            )
                        convergence.append(
                            {
                                **row,
                                "trajectory_prefix_verified": bool(prefix),
                                "mu_star_relative_change_threshold": (
                                    convergence_mu_star_relative_tolerance
                                ),
                                "minimum_spearman_threshold": (
                                    convergence_minimum_spearman
                                ),
                                "mu_star_threshold_met": mu_tolerance_met,
                                "rank_threshold_met": rank_threshold_met,
                                "convergence_candidate": candidate,
                                "convergence_status": status,
                            }
                        )

    stability.extend(_rn_seed_stability(rn_rows))
    return stability, convergence


def _rn_seed_stability(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    aggregates: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("effect_scope") == "single_simulation_seed":
            key = (
                str(row["analysis_view_id"]),
                str(row["dataset"]),
                str(row["kpi"]),
            )
            aggregates.setdefault(key, []).append(row)
    output = []
    for (view_id, dataset, kpi), seed_rows in aggregates.items():
        by_seed: dict[int, dict[str, float]] = {}
        for row in seed_rows:
            by_seed.setdefault(int(row["simulation_seed"]), {})[
                str(row["parameter_id"])
            ] = float(row["absolute_effect_magnitude"])
        for (first_seed, first), (second_seed, second) in itertools.combinations(
            sorted(by_seed.items()), 2
        ):
            for summary in _compare_rankings(
                [
                    {"parameter_id": key, "mu_star": value}
                    for key, value in first.items()
                ],
                [
                    {"parameter_id": key, "mu_star": value}
                    for key, value in second.items()
                ],
                comparison_type="rn_simulation_seed",
                first_view_id=view_id,
                second_view_id=view_id,
            ):
                summary.update(
                    {
                        "dataset": dataset,
                        "group": "RN",
                        "kpi": kpi,
                        "first_simulation_seed": first_seed,
                        "second_simulation_seed": second_seed,
                    }
                )
                output.append(summary)
    return output


def _rn_analysis_rows(
    view: RNView,
    *,
    near_tie_abs_tolerance: float,
    near_tie_rel_tolerance: float,
) -> list[dict[str, Any]]:
    provenance = _base_provenance(view)
    seed_rows: list[dict[str, Any]] = []
    aggregate_rows: list[dict[str, Any]] = []
    replication_count = len(view.simulation_seeds)
    baseline_values = view.values[0]
    for kpi_index, kpi in enumerate(KPI_ORDER):
        for pair in view.pairs:
            parameter_id = str(pair["parameter_id"])
            intervention_index = int(pair["intervention_sample_index"])
            deltas = (
                view.values[intervention_index, :, kpi_index]
                - baseline_values[:, kpi_index]
            )
            relative_values = []
            for replication_index, seed in enumerate(view.simulation_seeds):
                baseline = float(baseline_values[replication_index, kpi_index])
                delta = float(deltas[replication_index])
                relative = (
                    100.0 * delta / baseline
                    if baseline != 0.0
                    else None
                )
                if relative is not None:
                    relative_values.append(relative)
                seed_rows.append(
                    {
                        **provenance,
                        "kpi": kpi,
                        "parameter_id": parameter_id,
                        "resource_id": pair.get("resource_id"),
                        "configuration_id": pair.get("configuration_id"),
                        "effect_scope": "single_simulation_seed",
                        "simulation_seed": int(seed),
                        "replication_index": replication_index + 1,
                        "baseline_kpi": baseline,
                        "intervention_kpi": float(
                            view.values[intervention_index, replication_index, kpi_index]
                        ),
                        "absolute_kpi_change": delta,
                        "relative_percent_change": relative,
                        "relative_change_status": (
                            "defined" if relative is not None else "undefined_zero_baseline"
                        ),
                        "direction": (
                            "increased" if delta > 0 else "decreased" if delta < 0 else "unchanged"
                        ),
                        "absolute_effect_magnitude": abs(delta),
                        "baseline_simulation_identity_sha256": pair["replications"][
                            replication_index
                        ]["baseline_simulation_identity_sha256"],
                        "intervention_simulation_identity_sha256": pair["replications"][
                            replication_index
                        ]["intervention_simulation_identity_sha256"],
                    }
                )
            mean_delta = float(np.mean(deltas))
            standard_error = (
                float(np.std(deltas, ddof=1) / math.sqrt(replication_count))
                if replication_count > 1
                else None
            )
            ci_low = ci_high = None
            if replication_count > 1:
                critical = float(
                    student_t.ppf(
                        0.5 + BOOTSTRAP_CONFIDENCE / 2.0,
                        df=replication_count - 1,
                    )
                )
                ci_low = mean_delta - critical * standard_error
                ci_high = mean_delta + critical * standard_error
            relative_mean = (
                float(np.mean(relative_values)) if relative_values else None
            )
            aggregate_rows.append(
                {
                    **provenance,
                    "kpi": kpi,
                    "parameter_id": parameter_id,
                    "resource_id": pair.get("resource_id"),
                    "configuration_id": pair.get("configuration_id"),
                    "effect_scope": "mean_over_independent_simulation_seeds",
                    "simulation_seed": None,
                    "replication_count": replication_count,
                    "mean_kpi_change": mean_delta,
                    "mean_absolute_effect_magnitude": float(np.mean(np.abs(deltas))),
                    "mean_relative_percent_change": relative_mean,
                    "valid_relative_seed_count": len(relative_values),
                    "zero_baseline_seed_count": replication_count - len(relative_values),
                    "standard_error": standard_error,
                    "absolute_change_ci_low": ci_low,
                    "absolute_change_ci_high": ci_high,
                    "absolute_change_ci_width": (
                        ci_high - ci_low if ci_low is not None else None
                    ),
                    "direction": (
                        "increased"
                        if mean_delta > 0
                        else "decreased"
                        if mean_delta < 0
                        else "unchanged"
                    ),
                    "directional_consistency": max(
                        sum(value > 0 for value in deltas),
                        sum(value < 0 for value in deltas),
                        sum(value == 0 for value in deltas),
                    )
                    / replication_count,
                    "direction_by_seed": [
                        "increased"
                        if value > 0
                        else "decreased"
                        if value < 0
                        else "unchanged"
                        for value in deltas
                    ],
                    "absolute_effect_magnitude_by_seed": [
                        float(abs(value)) for value in deltas
                    ],
                    "uncertainty_status": (
                        "t_interval_independent_matched_seeds"
                        if replication_count > 1
                        else "undefined_single_simulation_seed"
                    ),
                    "morris_indices_applicable": False,
                }
            )
    for kpi in KPI_ORDER:
        rows = [row for row in aggregate_rows if row["kpi"] == kpi]
        ordered = sorted(
            rows,
            key=lambda row: (
                -row["mean_absolute_effect_magnitude"],
                row["parameter_id"],
            ),
        )
        ranks = rankdata(
            [-row["mean_absolute_effect_magnitude"] for row in ordered],
            method="average",
        )
        for index, row in enumerate(ordered):
            row["rank"] = float(ranks[index])
            score = float(row["mean_absolute_effect_magnitude"])
            exact_ties = [
                candidate["parameter_id"]
                for candidate in ordered
                if candidate["parameter_id"] != row["parameter_id"]
                and candidate["mean_absolute_effect_magnitude"] == score
            ]
            near_ties = []
            for candidate in ordered:
                if candidate["parameter_id"] == row["parameter_id"]:
                    continue
                other = float(candidate["mean_absolute_effect_magnitude"])
                tolerance = max(
                    near_tie_abs_tolerance,
                    near_tie_rel_tolerance * max(abs(score), abs(other)),
                )
                if abs(score - other) <= tolerance:
                    near_ties.append(candidate["parameter_id"])
            row["exact_tie_parameter_ids"] = sorted(exact_ties)
            row["near_tie_parameter_ids"] = sorted(near_ties)
            row["is_exact_tie"] = bool(exact_ties)
            row["is_near_tie"] = bool(near_ties)
    return seed_rows + aggregate_rows


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.generic):
        return _jsonable(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return str(value)
    return value


def _normalize_report_rows(
    reports: dict[str, list[dict[str, Any]]],
    screening_documents: Sequence[tuple[dict[str, Any], list[dict[str, Any]]]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    views: dict[str, dict[str, Any]] = {}
    screening_sources: dict[str, dict[str, Any]] = {}
    for document, _ in screening_documents:
        source_hash = document.get("source_manifest_sha256")
        if isinstance(source_hash, str):
            metadata = {
                key: _jsonable(value)
                for key, value in document.items()
                if key != "records"
            }
            existing = screening_sources.setdefault(source_hash, metadata)
            if existing != metadata:
                raise ValueError(
                    "One screening manifest hash has conflicting provenance."
                )

    normalized: dict[str, list[dict[str, Any]]] = {}
    for report_name, rows in reports.items():
        normalized_rows = []
        for source_row in rows:
            row = _jsonable(dict(source_row))
            view_id = row.get("analysis_view_id")
            if isinstance(view_id, str):
                metadata = {
                    field: row[field]
                    for field in _VIEW_METADATA_FIELDS
                    if field in row
                }
                existing = views.setdefault(view_id, {})
                for field, value in metadata.items():
                    if field in existing and existing[field] != value:
                        raise ValueError(
                            f"Analysis view {view_id} has conflicting "
                            f"{field} provenance."
                        )
                    existing[field] = value
                for field in _VIEW_METADATA_FIELDS:
                    if field != "analysis_view_id":
                        row.pop(field, None)

            source_hash = row.get("screening_source_manifest_sha256")
            source_metadata = (
                screening_sources.get(source_hash)
                if isinstance(source_hash, str)
                else None
            )
            if source_metadata is not None:
                for field in _SCREENING_ROW_METADATA_FIELDS:
                    row.pop(field, None)
            normalized_rows.append(row)
        normalized[report_name] = normalized_rows

    metadata = {
        "schema_version": 1,
        "analysis_views": {key: views[key] for key in sorted(views)},
        "screening_sources": {
            key: screening_sources[key] for key in sorted(screening_sources)
        },
    }
    return normalized, metadata


def _write_report_metadata(output_dir: Path, metadata: dict[str, Any]) -> None:
    json_path = output_dir / "report_metadata.json"
    temporary_json = json_path.with_suffix(".json.tmp")
    temporary_json.write_text(
        json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary_json.replace(json_path)

    csv_path = output_dir / "report_metadata.csv"
    temporary_csv = csv_path.with_suffix(".csv.tmp")
    with temporary_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=("metadata_type", "metadata_id", "metadata_json"),
        )
        writer.writeheader()
        for metadata_type, entries in (
            ("analysis_view", metadata["analysis_views"]),
            ("screening_source", metadata["screening_sources"]),
        ):
            for metadata_id in sorted(entries):
                writer.writerow(
                    {
                        "metadata_type": metadata_type,
                        "metadata_id": metadata_id,
                        "metadata_json": json.dumps(
                            entries[metadata_id],
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        ),
                    }
                )
    temporary_csv.replace(csv_path)


def read_exp04_json_report(path: str | Path) -> list[dict[str, Any]]:
    """Read schema v1/v2 JSON reports and rehydrate shared provenance."""
    report_path = Path(path)
    document = _read_json(report_path)
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError(f"EXP04 report has no records list: {report_path}")
    if document.get("schema_version") == 1:
        return records
    if document.get("schema_version") != REPORT_VERSION:
        raise ValueError(
            f"Unsupported EXP04 report schema version: "
            f"{document.get('schema_version')}"
        )
    metadata_name = document.get("metadata_file")
    if not isinstance(metadata_name, str) or not metadata_name:
        raise ValueError("EXP04 v2 report does not reference its metadata file.")
    metadata = _read_json(report_path.parent / metadata_name)
    views = metadata.get("analysis_views", {})
    screening_sources = metadata.get("screening_sources", {})
    if not isinstance(views, dict) or not isinstance(screening_sources, dict):
        raise ValueError("EXP04 report metadata registries are invalid.")
    rehydrated = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("EXP04 report record is not an object.")
        row = dict(record)
        view_id = row.get("analysis_view_id")
        view_metadata = views.get(view_id) if isinstance(view_id, str) else None
        if view_metadata is not None:
            if not isinstance(view_metadata, dict):
                raise ValueError(f"Invalid metadata for analysis view {view_id}.")
            row = {**view_metadata, **row}
        source_hash = row.get("screening_source_manifest_sha256")
        source_metadata = (
            screening_sources.get(source_hash)
            if isinstance(source_hash, str)
            else None
        )
        if source_metadata is not None:
            if not isinstance(source_metadata, dict):
                raise ValueError(
                    f"Invalid metadata for screening source {source_hash}."
                )
            row.update(
                {
                    field: source_metadata[source_key]
                    for field, source_key in (
                        ("screening_source_experiment", "source_experiment"),
                        ("screening_source_analysis_id", "source_analysis_id"),
                        ("screening_source_manifest_path", "source_manifest_path"),
                        ("screening_method", "screening_method"),
                        ("screening_metric", "screening_metric"),
                    )
                    if source_key in source_metadata
                }
            )
        rehydrated.append(row)
    return rehydrated


def _write_report(
    output_dir: Path,
    name: str,
    rows: Sequence[dict[str, Any]],
    *,
    metadata_file: str = "report_metadata.json",
) -> None:
    json_payload = {
        "schema_version": REPORT_VERSION,
        "report": name,
        "row_count": len(rows),
        "records": _jsonable(list(rows)),
        "metadata_file": metadata_file,
        "metadata_keys": {
            "analysis_view": "analysis_view_id",
            "screening_source": "screening_source_manifest_sha256",
        },
    }
    json_path = output_dir / f"{name}.json"
    temporary_json = json_path.with_suffix(".json.tmp")
    temporary_json.write_text(
        json.dumps(json_payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary_json.replace(json_path)
    csv_path = output_dir / f"{name}.csv"
    fields = sorted({key for row in rows for key in row})
    temporary_csv = csv_path.with_suffix(".csv.tmp")
    with temporary_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        for row in rows:
            cleaned = _jsonable(row)
            writer.writerow(
                {
                    key: (
                        json.dumps(
                            cleaned[key],
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        )
                        if isinstance(cleaned.get(key), (dict, list))
                        else cleaned.get(key)
                    )
                    for key in fields
                }
            )
    temporary_csv.replace(csv_path)


def _view_settings_key(view: MorrisView) -> tuple[Any, ...]:
    return (
        view.dataset,
        view.sampling_seed,
        view.trajectories,
        view.simulation_seeds,
        int(view.identity["requested_cases"]),
        int(view.scope["calendar_seed"]),
        str(view.scope["starting_at"]),
        str(view.scope["simulator_version"]),
        digest(view.scope["configuration_g"]),
        digest(view.identity["model_fingerprint"]),
    )


def _rn_matches_morris(rn_view: RNView, morris_view: MorrisView) -> bool:
    identity = rn_view.identity
    return (
        rn_view.dataset == morris_view.dataset
        and identity.get("model_fingerprint")
        == morris_view.identity.get("model_fingerprint")
        and identity.get("requested_cases")
        == morris_view.identity.get("requested_cases")
        and identity.get("simulation_seeds")
        == morris_view.identity.get("simulation_seeds")
        and identity.get("calendar_seed")
        == morris_view.scope.get("calendar_seed")
        and identity.get("starting_at") == morris_view.scope.get("starting_at")
        and identity.get("simulator") == morris_view.scope.get("simulator")
        and identity.get("simulator_version")
        == morris_view.scope.get("simulator_version")
    )


def _validate_screening_document(
    document: dict[str, Any],
    source_directory: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if document.get("schema_version") != 1 or document.get("experiment") != (
        "EXP04_group_screening_provenance"
    ):
        raise ValueError("Unsupported group-screening provenance schema.")
    if document.get("source_experiment") not in ("EXP01", "EXP02", "EXP03"):
        raise ValueError("Screening source must be EXP01, EXP02, or EXP03.")
    if not isinstance(document.get("source_analysis_id"), str) or not document[
        "source_analysis_id"
    ]:
        raise ValueError("Screening provenance requires a source analysis ID.")
    source_manifest_path = document.get("source_manifest_path")
    expected_source_sha256 = document.get("source_manifest_sha256")
    if not isinstance(source_manifest_path, str) or not source_manifest_path:
        raise ValueError("Screening provenance requires a source manifest path.")
    if (
        not isinstance(expected_source_sha256, str)
        or len(expected_source_sha256) != 64
        or any(character not in "0123456789abcdef" for character in expected_source_sha256.lower())
    ):
        raise ValueError("Screening provenance requires a SHA-256 source manifest checksum.")
    resolved_source_manifest = Path(source_manifest_path)
    if not resolved_source_manifest.is_absolute():
        resolved_source_manifest = source_directory / resolved_source_manifest
    source_bytes = resolved_source_manifest.read_bytes()
    actual_source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    if actual_source_sha256 != expected_source_sha256.lower():
        raise ValueError("Screening source manifest checksum does not match the file.")
    document["source_manifest_path"] = str(resolved_source_manifest.resolve())
    document["source_manifest_sha256"] = actual_source_sha256
    settings = document.get("settings")
    records = document.get("records")
    if not isinstance(settings, dict) or not isinstance(records, list) or not records:
        raise ValueError("Screening document is missing settings or result records.")
    required_settings = (
        "requested_cases",
        "starting_at",
        "simulator",
        "simulator_version",
        "configuration_g",
    )
    missing = [key for key in required_settings if key not in settings]
    if missing:
        raise ValueError(f"Screening settings are missing {missing}.")
    if settings.get("simulator") != "Prosimos":
        raise ValueError("EXP04 screening comparison currently requires Prosimos.")
    if (
        isinstance(settings.get("requested_cases"), bool)
        or not isinstance(settings.get("requested_cases"), int)
        or settings["requested_cases"] < 1
        or not isinstance(settings.get("simulator_version"), str)
        or not isinstance(settings.get("starting_at"), str)
        or not isinstance(settings.get("configuration_g"), dict)
    ):
        raise ValueError("Screening simulation settings are invalid or incomplete.")
    if not isinstance(document.get("model_fingerprint"), dict):
        raise ValueError("Screening document is missing model fingerprints.")
    if document.get("dataset") not in SUPPORTED_DATASETS:
        raise ValueError("Screening document dataset is outside the EXP04 scope.")
    for key in ("screening_method", "screening_metric"):
        if not isinstance(document.get(key), str) or not document[key]:
            raise ValueError(f"Screening document must specify {key}.")
    seen_records: set[tuple[str, int]] = set()
    groups_by_view: dict[str, set[str]] = {}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"Screening record {index} is not an object.")
        if record.get("kpi") not in KPI_ORDER:
            raise ValueError(f"Screening record {index} has an unsupported KPI.")
        seed = record.get("screening_seed")
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError(f"Screening record {index} has an invalid seed.")
        if not isinstance(record.get("screening_view_id"), str) or not record[
            "screening_view_id"
        ]:
            raise ValueError(f"Screening record {index} has no screening view ID.")
        record_key = (str(record["kpi"]), seed)
        if record_key in seen_records:
            raise ValueError(
                f"Screening record {index} duplicates KPI/seed provenance."
            )
        seen_records.add(record_key)
        rankings = record.get("group_rankings")
        if not isinstance(rankings, list) or not rankings:
            raise ValueError(f"Screening record {index} has no group rankings.")
        if record.get("screening_simulation_count") is None:
            raise ValueError(
                f"Screening record {index} is missing simulation-count provenance."
            )
        if (
            isinstance(record["screening_simulation_count"], bool)
            or not isinstance(record["screening_simulation_count"], int)
            or record["screening_simulation_count"] < 0
        ):
            raise ValueError(
                f"Screening record {index} has an invalid simulation count."
            )
        runtime = record.get("screening_runtime_seconds")
        if runtime is not None and (
            isinstance(runtime, bool)
            or not isinstance(runtime, (int, float))
            or not math.isfinite(runtime)
            or runtime < 0
        ):
            raise ValueError(
                f"Screening record {index} has an invalid measured runtime."
            )
        if runtime is not None and record.get("screening_runtime_scope") != (
            "sum_simulation_record_runtime"
        ):
            raise ValueError(
                f"Screening record {index} runtime is not in the comparable sum-of-records scope."
            )
        seen_groups = set()
        for ranking in rankings:
            if not isinstance(ranking, dict):
                raise ValueError(f"Screening record {index} has an invalid ranking row.")
            group = ranking.get("group")
            rank = ranking.get("rank")
            score = ranking.get("score")
            if group not in ALL_GROUPS or group in seen_groups:
                raise ValueError(f"Screening record {index} has invalid or duplicate groups.")
            if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
                raise ValueError(f"Screening record {index} has an invalid group rank.")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
                raise ValueError(f"Screening record {index} has a non-finite group score.")
            seen_groups.add(group)
        ordered = sorted(rankings, key=lambda row: row["rank"])
        if ordered[0]["rank"] != 1 or any(
            ordered[position]["rank"] > position + 1
            or ordered[position]["score"] > ordered[position - 1]["score"]
            for position in range(1, len(ordered))
        ):
            raise ValueError(f"Screening record {index} ranks or scores are inconsistent.")
        if seen_groups not in (set(ALL_GROUPS), set(ALL_GROUPS) - {"GW"}):
            raise ValueError(
                f"Screening record {index} must rank all groups or explicitly exclude GW."
            )
        view_id = record["screening_view_id"]
        if view_id in groups_by_view and groups_by_view[view_id] != seen_groups:
            raise ValueError(f"Screening view {view_id} has inconsistent group scope.")
        groups_by_view[view_id] = seen_groups
    return document, records


def _load_screening_documents(path: Path) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    source_files = (
        sorted(path.glob("*.json")) if path.is_dir() else [path]
    )
    if not source_files:
        raise ValueError(f"No screening JSON documents found in {path}.")
    documents = []
    for source_file in source_files:
        raw = _read_json(source_file)
        candidates = raw.get("documents", [raw])
        if not isinstance(candidates, list) or not candidates:
            raise ValueError(f"Screening bundle {source_file} has no documents.")
        for document in candidates:
            if not isinstance(document, dict):
                raise ValueError(f"Screening bundle {source_file} contains a non-object.")
            documents.append(
                _validate_screening_document(document, source_file.parent)
            )
    return documents


def _screening_compatibility_errors(
    document: dict[str, Any],
    record: dict[str, Any],
    candidates: Sequence[MorrisView],
) -> list[str]:
    settings = document["settings"]
    matches = [
        view
        for view in candidates
        if view.dataset == document.get("dataset")
        and view.sampling_seed == record.get("screening_seed")
    ]
    if not matches:
        return ["no individual reference design has the screening dataset and seed"]
    compatible = []
    observed_errors = []
    for view in matches:
        checks = {
            "model_fingerprint": (
                document.get("model_fingerprint"),
                view.identity.get("model_fingerprint"),
            ),
            "requested_cases": (
                settings.get("requested_cases"),
                view.identity.get("requested_cases"),
            ),
            "starting_at": (settings.get("starting_at"), view.scope.get("starting_at")),
            "simulator": (settings.get("simulator"), view.scope.get("simulator")),
            "simulator_version": (
                settings.get("simulator_version"),
                view.scope.get("simulator_version"),
            ),
            "calendar_seed": (
                settings.get("calendar_seed"),
                view.scope.get("calendar_seed"),
            ),
            "configuration_g": (
                settings.get("configuration_g"),
                view.scope.get("configuration_g"),
            ),
        }
        mismatches = [
            f"{key} differs for reference group {view.group}"
            for key, (screen_value, individual_value) in checks.items()
            if screen_value != individual_value
        ]
        if not mismatches:
            compatible.append(view)
        else:
            observed_errors.extend(mismatches)
    if compatible:
        return []
    return sorted(set(observed_errors))


def _screening_matches_cohort(
    document: dict[str, Any],
    record: dict[str, Any],
    cohort: dict[str, MorrisView],
) -> bool:
    if not cohort:
        return False
    settings = document["settings"]
    reference = next(iter(cohort.values()))
    return (
        reference.dataset == document.get("dataset")
        and reference.sampling_seed == int(record["screening_seed"])
        and int(reference.identity["requested_cases"]) == int(settings["requested_cases"])
        and reference.scope.get("starting_at") == settings.get("starting_at")
        and reference.scope.get("simulator") == settings.get("simulator")
        and reference.scope.get("simulator_version")
        == settings.get("simulator_version")
        and reference.scope.get("calendar_seed") == settings.get("calendar_seed")
        and reference.scope.get("configuration_g") == settings.get("configuration_g")
        and reference.identity.get("model_fingerprint")
        == document.get("model_fingerprint")
    )


def _write_issue(
    issues: list[dict[str, Any]],
    *,
    result_type: str,
    source: str,
    status: str,
    reason: str,
    dataset: str | None = None,
    group: str | None = None,
    analysis_view_id: str | None = None,
) -> None:
    issues.append(
        {
            "result_type": result_type,
            "source": source,
            "status": status,
            "reason": reason,
            "dataset": dataset,
            "group": group,
            "analysis_view_id": analysis_view_id,
        }
    )


def _undefined_rows(view_dir: Path, reason: str) -> list[dict[str, Any]]:
    rows = []
    try:
        manifest = _read_json(view_dir / "analysis_manifest.json")
        identity = manifest.get("identity") or {}
        scope = manifest.get("design_scope") or {}
        dataset = identity.get("dataset")
        group = identity.get("group")
        parameter_ids = scope.get("parameter_ids", [])
        if not parameter_ids:
            design_path = view_dir / "morris_design.npz"
            if design_path.exists():
                with np.load(design_path, allow_pickle=False) as design:
                    parameter_ids = design["parameter_ids"].astype(str).tolist()
        for parameter_id in parameter_ids:
            for kpi in KPI_ORDER:
                rows.append(
                    {
                        "analysis_view_id": view_dir.name,
                        "analysis_view_path": str(view_dir),
                        "dataset": dataset,
                        "group": group,
                        "parameter_id": str(parameter_id),
                        "kpi": kpi,
                        "mu": None,
                        "mu_star": None,
                        "sigma": None,
                        "mu_star_ci_low": None,
                        "mu_star_ci_high": None,
                        "mu_star_ci_width": None,
                        "result_status": "undefined",
                        "undefined_reason": reason,
                    }
                )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return rows
    return rows


def _influential_map(
    index_rows: Sequence[dict[str, Any]],
    rn_rows: Sequence[dict[str, Any]],
    impact_thresholds: dict[str, float] | None,
) -> dict[tuple[str, str, str, str], bool | None]:
    result: dict[tuple[str, str, str, str], bool | None] = {}
    for row in index_rows:
        if row.get("index_scope") != "mean_over_simulation_replications":
            continue
        threshold = None if impact_thresholds is None else impact_thresholds.get(row["kpi"])
        key = (
            str(row["analysis_view_id"]),
            str(row["kpi"]),
            str(row["group"]),
            str(row["parameter_id"]),
        )
        result[key] = (
            None
            if threshold is None
            else float(row["mean_absolute_step_impact"]) >= threshold
        )
    for row in rn_rows:
        if row.get("effect_scope") != "mean_over_independent_simulation_seeds":
            continue
        threshold = None if impact_thresholds is None else impact_thresholds.get(row["kpi"])
        key = (
            str(row["analysis_view_id"]),
            str(row["kpi"]),
            "RN",
            str(row["parameter_id"]),
        )
        result[key] = (
            None
            if threshold is None
            else float(row["mean_absolute_effect_magnitude"]) >= threshold
        )
    return result


def _selected_screening_groups(record: dict[str, Any], top_k: int) -> list[str] | None:
    rankings = sorted(record["group_rankings"], key=lambda row: int(row["rank"]))
    if len(rankings) < top_k:
        return None
    if top_k < len(rankings) and (
        rankings[top_k - 1]["rank"] == rankings[top_k]["rank"]
        or rankings[top_k - 1]["score"] == rankings[top_k]["score"]
    ):
        return None
    return [str(row["group"]) for row in rankings[:top_k]]


def _hierarchical_reports(
    *,
    screening_document: dict[str, Any] | None,
    screening_records: Sequence[dict[str, Any]],
    morris_views: Sequence[MorrisView],
    rn_views: Sequence[RNView],
    ranks_by_view_kpi: dict[tuple[str, str], list[dict[str, Any]]],
    index_rows: Sequence[dict[str, Any]],
    rn_rows: Sequence[dict[str, Any]],
    impact_thresholds: dict[str, float] | None,
    issues: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    comparisons: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    savings_rows: list[dict[str, Any]] = []
    if screening_document is None:
        _write_issue(
            issues,
            result_type="group_screening",
            source="screening_results",
            status="missing",
            reason="No compatible EXP01-03 screening provenance file was supplied.",
        )
        return comparisons, coverage_rows, savings_rows

    rank_lookup = {
        (view.view_id, kpi): rows
        for (view_id, kpi), rows in ranks_by_view_kpi.items()
        for view in morris_views
        if view.view_id == view_id
    }
    influence = _influential_map(index_rows, rn_rows, impact_thresholds)
    rn_by_dataset_key = {}
    for rn_view in rn_views:
        for morris_view in morris_views:
            if _rn_matches_morris(rn_view, morris_view):
                key = _view_settings_key(morris_view)
                rn_by_dataset_key.setdefault(key, rn_view)

    cohorts: dict[tuple[Any, ...], dict[str, MorrisView]] = {}
    ambiguous_cohorts: set[tuple[Any, ...]] = set()
    for view in morris_views:
        key = _view_settings_key(view)
        current = cohorts.setdefault(key, {})
        if view.group in current and current[view.group].view_id != view.view_id:
            ambiguous_cohorts.add(key)
            _write_issue(
                issues,
                result_type="hierarchical_reference",
                source=view.view_id,
                status="incompatible",
                reason="Multiple individual views share one cohort key and group.",
                dataset=view.dataset,
                group=view.group,
                analysis_view_id=view.view_id,
            )
        current[view.group] = view
    for key in ambiguous_cohorts:
        cohorts.pop(key, None)

    emitted_savings: set[tuple[str, int, tuple[Any, ...]]] = set()
    for screen_record in screening_records:
        dataset = str(screening_document["dataset"])
        seed = int(screen_record["screening_seed"])
        kpi = str(screen_record["kpi"])
        compatibility_errors = _screening_compatibility_errors(
            screening_document, screen_record, morris_views
        )
        if compatibility_errors:
            _write_issue(
                issues,
                result_type="group_screening",
                source=str(screen_record.get("screening_view_id")),
                status="incompatible",
                reason="; ".join(compatibility_errors),
                dataset=dataset,
            )
            continue

        matching_cohorts = [
            (key, cohort)
            for key, cohort in cohorts.items()
            if key[0] == dataset
            and key[1] == seed
            and _screening_matches_cohort(
                screening_document, screen_record, cohort
            )
        ]
        if not matching_cohorts:
            _write_issue(
                issues,
                result_type="hierarchical_reference",
                source=str(screen_record.get("screening_view_id")),
                status="missing_or_incompatible",
                reason="No exhaustive reference cohort matches screening provenance and settings.",
                dataset=dataset,
            )
        for cohort_key, cohort in matching_cohorts:
            missing_groups = sorted(set(MORRIS_GROUPS) - set(cohort))
            rn_view = rn_by_dataset_key.get(cohort_key)
            if missing_groups:
                for missing_group in missing_groups:
                    _write_issue(
                        issues,
                        result_type="hierarchical_reference",
                        source=str(screen_record.get("screening_view_id")),
                        status="missing",
                        reason="Exhaustive individual reference group is unavailable.",
                        dataset=dataset,
                        group=missing_group,
                    )
                continue
            if rn_view is None:
                _write_issue(
                    issues,
                    result_type="hierarchical_reference",
                    source=str(screen_record.get("screening_view_id")),
                    status="missing",
                    reason="Exhaustive RN paired-intervention reference is unavailable.",
                    dataset=dataset,
                    group="RN",
                )
            all_views: dict[str, MorrisView | RNView] = dict(cohort)
            if rn_view is not None:
                all_views["RN"] = rn_view
            screened_groups = {
                str(row["group"]) for row in screen_record["group_rankings"]
            }
            all_parameter_count = sum(
                len(view.parameter_ids) for view in cohort.values()
            ) + (len(rn_view.parameter_ids) if rn_view is not None else 0)
            reference_parameter_ids: dict[str, list[str]] = {
                group: list(view.parameter_ids) for group, view in cohort.items()
            }
            if rn_view is not None:
                reference_parameter_ids["RN"] = list(rn_view.parameter_ids)

            for top_k in (1, 2, 3, 4):
                selected_groups = _selected_screening_groups(screen_record, top_k)
                if selected_groups is None:
                    _write_issue(
                        issues,
                        result_type="group_screening",
                        source=str(screen_record.get("screening_view_id")),
                        status="unresolved",
                        reason=f"Top-{top_k} selection has a tie at the cutoff or insufficient screened groups.",
                        dataset=dataset,
                    )
                    continue
                screened_selected_groups = list(selected_groups)
                if "RN" in selected_groups and rn_view is None:
                    _write_issue(
                        issues,
                        result_type="hierarchical_reference",
                        source=str(screen_record.get("screening_view_id")),
                        status="missing",
                        reason="RN was selected but no compatible paired-intervention view exists.",
                        dataset=dataset,
                        group="RN",
                    )
                    selected_groups.remove("RN")
                retained_ids = {
                    (group, parameter_id)
                    for group in selected_groups
                    for parameter_id in reference_parameter_ids.get(group, [])
                }
                excluded_ids = {
                    (group, parameter_id)
                    for group, parameter_ids in reference_parameter_ids.items()
                    for parameter_id in parameter_ids
                } - retained_ids
                group_index_rows = [
                    row
                    for view in cohort.values()
                    for row in rank_lookup.get((view.view_id, kpi), [])
                ]
                reference_influential = []
                selected_influential = []
                unclassified_count = 0
                for row in group_index_rows:
                    key = (
                        str(row["analysis_view_id"]),
                        kpi,
                        str(row["group"]),
                        str(row["parameter_id"]),
                    )
                    is_influential = influence.get(key)
                    if is_influential is None:
                        unclassified_count += 1
                    elif is_influential:
                        identity = (str(row["group"]), str(row["parameter_id"]))
                        reference_influential.append(identity)
                        if row["group"] in selected_groups:
                            selected_influential.append(identity)
                missed = sorted(set(reference_influential) - set(selected_influential))
                morris_reference_influential = [
                    item for item in reference_influential if item[0] != "RN"
                ]
                morris_selected_influential = [
                    item for item in selected_influential if item[0] != "RN"
                ]
                rn_influential_ids = []
                rn_selected_ids = []
                if rn_view is not None:
                    for row in rn_rows:
                        if (
                            row.get("analysis_view_id") == rn_view.view_id
                            and row.get("kpi") == kpi
                            and row.get("effect_scope")
                            == "mean_over_independent_simulation_seeds"
                        ):
                            key = (
                                rn_view.view_id,
                                kpi,
                                "RN",
                                str(row["parameter_id"]),
                            )
                            if influence.get(key) is True:
                                rn_influential_ids.append(str(row["parameter_id"]))
                                if "RN" in selected_groups:
                                    rn_selected_ids.append(str(row["parameter_id"]))
                            elif influence.get(key) is None:
                                unclassified_count += 1
                within_group_coverage = {}
                for group in MORRIS_GROUPS:
                    group_influential = [
                        parameter_id
                        for item_group, parameter_id in morris_reference_influential
                        if item_group == group
                    ]
                    group_covered = [
                        parameter_id
                        for item_group, parameter_id in morris_selected_influential
                        if item_group == group
                    ]
                    within_group_coverage[group] = {
                        "reference_influential_count": len(group_influential),
                        "covered_influential_count": len(group_covered),
                        "coverage": (
                            len(group_covered) / len(group_influential)
                            if group_influential
                            else None
                        ),
                        "group_selected": group in selected_groups,
                    }
                row = {
                    "dataset": dataset,
                    "kpi": kpi,
                    "screening_source_experiment": screening_document[
                        "source_experiment"
                    ],
                    "screening_source_analysis_id": screening_document[
                        "source_analysis_id"
                    ],
                    "screening_source_manifest_path": screening_document[
                        "source_manifest_path"
                    ],
                    "screening_source_manifest_sha256": screening_document[
                        "source_manifest_sha256"
                    ],
                    "screening_view_id": screen_record["screening_view_id"],
                    "screening_seed": seed,
                    "screening_method": screening_document.get("screening_method"),
                    "screening_metric": screening_document.get("screening_metric"),
                    "screening_simulation_seeds": screening_document["settings"].get("simulation_seeds"),
                    "screening_replications": screening_document["settings"].get("replications"),
                    "screening_group_rankings": screen_record["group_rankings"],
                    "screening_scope": (
                        "all_six_groups" if "GW" in screened_groups
                        else "conditional_without_gateway"
                    ),
                    "screened_groups": sorted(screened_groups),
                    "not_screened_groups": sorted(set(ALL_GROUPS) - screened_groups),
                    "top_k": top_k,
                    "selected_groups": selected_groups,
                    "screened_selected_groups": screened_selected_groups,
                    "individual_sampling_seed": seed,
                    "trajectory_count": next(iter(cohort.values())).trajectories,
                    "simulation_seeds": list(next(iter(cohort.values())).simulation_seeds),
                    "requested_cases": next(iter(cohort.values())).identity[
                        "requested_cases"
                    ],
                    "retained_individual_parameter_count": len(retained_ids),
                    "excluded_individual_parameter_count": len(excluded_ids),
                    "total_individual_parameter_count": all_parameter_count,
                    "influential_threshold_kpi_units": (
                        None if impact_thresholds is None else impact_thresholds.get(kpi)
                    ),
                    "influential_parameter_count": len(morris_reference_influential),
                    "covered_influential_parameter_count": len(
                        morris_selected_influential
                    ),
                    "missed_influential_parameter_count": len(missed),
                    "influential_parameter_coverage": (
                        len(morris_selected_influential)
                        / len(morris_reference_influential)
                        if morris_reference_influential
                        else None
                    ),
                    "missed_influential_parameter_ids": [
                        f"{group}:{parameter_id}"
                        for group, parameter_id in missed
                        if group != "RN"
                    ],
                    "rn_reference_status": (
                        "complete" if rn_view is not None else "missing"
                    ),
                    "rn_influential_intervention_count": (
                        len(rn_influential_ids) if rn_view is not None else None
                    ),
                    "rn_covered_intervention_count": (
                        len(rn_selected_ids) if rn_view is not None else None
                    ),
                    "rn_missed_intervention_count": (
                        len(rn_influential_ids) - len(rn_selected_ids)
                        if rn_view is not None
                        else None
                    ),
                    "rn_intervention_coverage": (
                        len(rn_selected_ids) / len(rn_influential_ids)
                        if rn_view is not None and rn_influential_ids
                        else None
                    ),
                    "rn_missed_intervention_ids": (
                        sorted(set(rn_influential_ids) - set(rn_selected_ids))
                        if rn_view is not None
                        else None
                    ),
                    "within_group_influential_coverage": within_group_coverage,
                    "influential_status": (
                        "threshold_not_configured"
                        if impact_thresholds is None or kpi not in impact_thresholds
                        else "classified"
                    ),
                    "unclassified_parameter_count": unclassified_count,
                    "reference_analysis_view_ids": {
                        group: view.view_id for group, view in cohort.items()
                    },
                    "rn_reference_view_id": rn_view.view_id if rn_view else None,
                }
                comparisons.append(row)
                coverage_rows.append(row.copy())

            # Compute unique work once for the union of KPI-specific top-k choices.
            for top_k in (1, 2, 3, 4):
                savings_key = (
                    str(screen_record.get("screening_view_id")),
                    top_k,
                    cohort_key,
                )
                if savings_key in emitted_savings:
                    continue
                emitted_savings.add(savings_key)
                selected_by_kpi = {}
                for other_record in screening_records:
                    if (
                        other_record.get("screening_seed") != seed
                        or other_record.get("kpi") not in KPI_ORDER
                        or other_record.get("screening_view_id")
                        != screen_record.get("screening_view_id")
                    ):
                        continue
                    selected = _selected_screening_groups(other_record, top_k)
                    if selected is None:
                        selected_by_kpi = None
                        break
                    selected_by_kpi[str(other_record["kpi"])] = selected
                if selected_by_kpi is None:
                    continue
                union_groups = sorted(
                    {group for groups in selected_by_kpi.values() for group in groups}
                )
                reference_views: list[MorrisView | RNView] = list(cohort.values())
                if rn_view is not None:
                    reference_views.append(rn_view)
                selected_views = [
                    all_views[group]
                    for group in union_groups
                    if group in all_views
                ]
                reference_identity_hashes = {
                    identity_hash
                    for view in reference_views
                    for identity_hash in view.record_runtime_seconds
                }
                selected_identity_hashes = {
                    identity_hash
                    for view in selected_views
                    for identity_hash in view.record_runtime_seconds
                }
                screen_jobs = _unique_screening_cost(
                    screening_document, screening_records, seed, top_k
                )
                reference_runtime = _unique_runtime(reference_views)
                selected_runtime = _unique_runtime(selected_views)
                screening_runtime = screen_jobs.get("runtime_seconds")
                screening_count = screen_jobs.get("simulation_count")
                reference_complete = rn_view is not None
                total_hierarchical = (
                    None
                )
                net_savings = (
                    len(reference_identity_hashes) - total_hierarchical
                    if total_hierarchical is not None
                    else None
                )
                savings_rows.append(
                    {
                        "dataset": dataset,
                        "screening_seed": seed,
                        "screening_view_id": screen_record["screening_view_id"],
                        "kpi_scope": "union_of_available_kpis",
                        "kpis_in_union": sorted(selected_by_kpi),
                        "top_k": top_k,
                        "selected_groups_by_kpi": selected_by_kpi,
                        "union_selected_groups": union_groups,
                        "union_selected_group_count": len(union_groups),
                        "reference_unique_simulation_count": len(
                            reference_identity_hashes
                        ),
                        "selected_individual_unique_simulation_count": len(
                            selected_identity_hashes
                        ),
                        "screening_simulation_count": screening_count,
                        "cross_experiment_overlap_status": "not_verified",
                        "hierarchical_simulation_count_upper_bound": (
                            len(selected_identity_hashes) + screening_count
                            if screening_count is not None and reference_complete
                            else None
                        ),
                        "hierarchical_total_simulation_count": total_hierarchical,
                        "net_simulation_savings_vs_exhaustive": (
                            net_savings if total_hierarchical is not None else None
                        ),
                        "net_simulation_savings_fraction": (
                            net_savings / len(reference_identity_hashes)
                            if reference_identity_hashes and total_hierarchical is not None
                            else None
                        ),
                        "reference_unique_simulation_runtime_seconds": reference_runtime,
                        "selected_unique_simulation_runtime_seconds": selected_runtime,
                        "screening_runtime_seconds": screening_runtime,
                        "hierarchical_total_runtime_seconds": None,
                        "net_runtime_savings_seconds": None,
                        "runtime_scope": (
                            "sum of measured simulation-record runtimes plus supplied screening runtime; "
                            "excludes orchestration overhead and wall-clock parallelism"
                        ),
                        "screening_settings_verified": True,
                        "screening_source_analysis_id": screening_document[
                            "source_analysis_id"
                        ],
                        "screening_source_manifest_sha256": screening_document[
                            "source_manifest_sha256"
                        ],
                        "reference_cost_completeness_status": (
                            "complete" if reference_complete else "missing_RN_reference"
                        ),
                    }
                )
    return comparisons, coverage_rows, savings_rows


def _unique_screening_cost(
    document: dict[str, Any],
    records: Sequence[dict[str, Any]],
    seed: int,
    top_k: int,
) -> dict[str, Any]:
    del top_k
    unique: dict[str, dict[str, Any]] = {}
    for record in records:
        if int(record["screening_seed"]) != seed:
            continue
        view_id = str(record["screening_view_id"])
        simulation_count = record.get("screening_simulation_count")
        runtime = record.get("screening_runtime_seconds")
        runtime_scope = record.get("screening_runtime_scope")
        if isinstance(simulation_count, bool) or not isinstance(simulation_count, int) or simulation_count < 0:
            simulation_count = None
        if runtime is not None and (
            isinstance(runtime, bool)
            or not isinstance(runtime, (int, float))
            or not math.isfinite(runtime)
            or runtime < 0
        ):
            runtime = None
        if runtime_scope != "sum_simulation_record_runtime":
            runtime = None
        if view_id not in unique:
            unique[view_id] = {
                "simulation_count": simulation_count,
                "runtime_seconds": runtime,
            }
        elif unique[view_id] != {
            "simulation_count": simulation_count,
            "runtime_seconds": runtime,
        }:
            raise ValueError(
                f"Screening view {view_id} has conflicting computational costs."
            )
    if any(value["simulation_count"] is None for value in unique.values()):
        simulation_count = None
    else:
        simulation_count = sum(value["simulation_count"] for value in unique.values())
    if any(value["runtime_seconds"] is None for value in unique.values()):
        runtime_seconds = None
    else:
        runtime_seconds = sum(value["runtime_seconds"] for value in unique.values())
    return {
        "simulation_count": simulation_count,
        "runtime_seconds": runtime_seconds,
        "screening_view_ids": sorted(unique),
        "cost_provenance": document.get("source_experiment"),
    }


def _unique_runtime(views: Sequence[MorrisView | RNView]) -> float:
    runtimes: dict[str, float] = {}
    for view in views:
        runtimes.update(view.record_runtime_seconds)
    return float(sum(runtimes.values()))


def _validate_thresholds(
    thresholds: dict[str, float] | None,
) -> dict[str, float] | None:
    if thresholds is None:
        return None
    if not isinstance(thresholds, dict) or set(thresholds) - set(KPI_ORDER):
        raise ValueError("Impact thresholds must map only ACT, APT, and AWT.")
    result = {}
    for kpi, value in thresholds.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(f"Impact threshold for {kpi} must be finite and nonnegative.")
        result[kpi] = float(value)
    return result


def _require_verified_screening(path: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from .exp03_screening_import import import_exp03

    document = import_exp03(Path(path))
    return _validate_screening_document(document, Path(path).resolve().parent)


def analyze_exp04_store(
    *,
    store_dir: str | Path,
    output_dir: str | Path,
    screening_results: str | Path | None = None,
    bootstrap_resamples: int = 2000,
    bootstrap_seed: int = 100,
    near_tie_abs_tolerance: float = 0.0,
    near_tie_rel_tolerance: float = 0.01,
    impact_thresholds: dict[str, float] | None = None,
    convergence_mu_star_relative_tolerance: float | None = None,
    convergence_minimum_spearman: float | None = None,
) -> dict[str, Any]:
    """Analyze completed EXP04 recovery views without invoking a simulator."""
    verified_screening = (
        _require_verified_screening(screening_results)
        if screening_results is not None else None
    )
    store = Path(store_dir).resolve()
    output = Path(output_dir).resolve()
    if not store.is_dir():
        raise ValueError(f"EXP04 recovery store does not exist: {store}")
    for name, value in (
        ("near_tie_abs_tolerance", near_tie_abs_tolerance),
        ("near_tie_rel_tolerance", near_tie_rel_tolerance),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be a finite nonnegative number.")
    if (
        convergence_mu_star_relative_tolerance is not None
        and (
            isinstance(convergence_mu_star_relative_tolerance, bool)
            or not isinstance(convergence_mu_star_relative_tolerance, (int, float))
            or not math.isfinite(convergence_mu_star_relative_tolerance)
            or convergence_mu_star_relative_tolerance < 0
        )
    ):
        raise ValueError("Convergence index threshold must be finite and nonnegative.")
    if (
        convergence_minimum_spearman is not None
        and (
            isinstance(convergence_minimum_spearman, bool)
            or not isinstance(convergence_minimum_spearman, (int, float))
            or not math.isfinite(convergence_minimum_spearman)
            or not -1 <= convergence_minimum_spearman <= 1
        )
    ):
        raise ValueError("Minimum Spearman threshold must be in [-1, 1].")
    if (
        isinstance(bootstrap_resamples, bool)
        or not isinstance(bootstrap_resamples, int)
        or bootstrap_resamples < 100
    ):
        raise ValueError("bootstrap_resamples must be an integer of at least 100.")
    if (
        isinstance(bootstrap_seed, bool)
        or not isinstance(bootstrap_seed, int)
        or bootstrap_seed < 0
    ):
        raise ValueError("bootstrap_seed must be a nonnegative integer.")
    thresholds = _validate_thresholds(impact_thresholds)
    output.mkdir(parents=True, exist_ok=True)

    issues: list[dict[str, Any]] = []
    index_rows: list[dict[str, Any]] = []
    effect_rows: list[dict[str, Any]] = []
    ranking_rows: list[dict[str, Any]] = []
    rn_rows: list[dict[str, Any]] = []
    ranks_by_view_kpi: dict[tuple[str, str], list[dict[str, Any]]] = {}
    morris_views: list[MorrisView] = []
    rn_views: list[RNView] = []
    cache = _RecordCache(store)
    view_root = store / "analysis_views"
    manifest_paths = sorted(view_root.glob("*/analysis_manifest.json"))
    for manifest_path in manifest_paths:
        view_dir = manifest_path.parent
        try:
            manifest = _read_json(manifest_path)
            analysis_type = manifest.get("analysis_type")
            if analysis_type == "morris":
                view = _load_morris_view(view_dir, store, cache)
                morris_views.append(view)
                indices, effects, rank_map = _analysis_rows(
                    view,
                    bootstrap_resamples=bootstrap_resamples,
                    bootstrap_seed=bootstrap_seed,
                    near_tie_abs_tolerance=float(near_tie_abs_tolerance),
                    near_tie_rel_tolerance=float(near_tie_rel_tolerance),
                )
                index_rows.extend(indices)
                effect_rows.extend(effects)
                for kpi, rows in rank_map.items():
                    ranks_by_view_kpi[(view.view_id, kpi)] = rows
                    ranking_rows.extend(rows)
            elif analysis_type == "resource_number_paired_intervention":
                view = _load_rn_view(view_dir, store, cache)
                rn_views.append(view)
                rn_rows.extend(
                    _rn_analysis_rows(
                        view,
                        near_tie_abs_tolerance=float(near_tie_abs_tolerance),
                        near_tie_rel_tolerance=float(near_tie_rel_tolerance),
                    )
                )
            else:
                continue
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            sqlite3.Error,
            json.JSONDecodeError,
        ) as error:
            identity = {}
            try:
                identity = _read_json(manifest_path).get("identity", {})
            except (OSError, ValueError, json.JSONDecodeError):
                pass
            _write_issue(
                issues,
                result_type=str(identity.get("analysis_type", "analysis_view")),
                source=str(view_dir),
                status="incompatible_or_incomplete",
                reason=str(error),
                dataset=identity.get("dataset"),
                group=identity.get("group"),
                analysis_view_id=view_dir.name,
            )
            index_rows.extend(_undefined_rows(view_dir, str(error)))
    morris_views.sort(key=lambda view: (view.dataset, view.group, view.sampling_seed, view.trajectories, view.simulation_seeds))
    rn_views.sort(key=lambda view: (view.dataset, view.simulation_seeds, view.view_id))
    ranking_stability, convergence = _ranking_stability(
        morris_views,
        ranks_by_view_kpi,
        rn_rows,
        convergence_mu_star_relative_tolerance=(
            None
            if convergence_mu_star_relative_tolerance is None
            else float(convergence_mu_star_relative_tolerance)
        ),
        convergence_minimum_spearman=(
            None
            if convergence_minimum_spearman is None
            else float(convergence_minimum_spearman)
        ),
    )

    screening_documents = [verified_screening] if verified_screening is not None else []

    if not screening_documents:
        comparisons, coverage, savings = _hierarchical_reports(
            screening_document=None,
            screening_records=[],
            morris_views=morris_views,
            rn_views=rn_views,
            ranks_by_view_kpi=ranks_by_view_kpi,
            index_rows=index_rows,
            rn_rows=rn_rows,
            impact_thresholds=thresholds,
            issues=issues,
        )
    else:
        comparisons = []
        coverage = []
        savings = []
        for screen_document, screen_records in screening_documents:
            current_comparisons, current_coverage, current_savings = (
                _hierarchical_reports(
                    screening_document=screen_document,
                    screening_records=screen_records,
                    morris_views=morris_views,
                    rn_views=rn_views,
                    ranks_by_view_kpi=ranks_by_view_kpi,
                    index_rows=index_rows,
                    rn_rows=rn_rows,
                    impact_thresholds=thresholds,
                    issues=issues,
                )
            )
            comparisons.extend(current_comparisons)
            coverage.extend(current_coverage)
            savings.extend(current_savings)

    reports = {
        "individual_sensitivity_indices": index_rows,
        "signed_elementary_effects": effect_rows,
        "individual_rankings": ranking_rows,
        "rn_intervention_effects": rn_rows,
        "ranking_stability": ranking_stability,
        "convergence": convergence,
        "hierarchical_comparison": comparisons,
        "influential_parameter_coverage": coverage,
        "computational_savings": savings,
        "missing_incompatible_results": issues,
    }
    normalized_reports, report_metadata = _normalize_report_rows(
        reports, screening_documents
    )
    _write_report_metadata(output, report_metadata)
    for name in _REQUIRED_REPORTS:
        _write_report(output, name, normalized_reports[name])
    summary = {
        "schema_version": REPORT_VERSION,
        "experiment": "EXP04",
        "analysis_method": "offline_individual_morris_and_hierarchical_evaluation",
        "reporting_implementation_version": REPORTING_IMPLEMENTATION_VERSION,
        "morris_effect_normalization": MORRIS_EFFECT_NORMALIZATION,
        "morris_sample_bounds": list(_BOUNDS),
        "simulations_executed": False,
        "store_dir": str(store),
        "output_dir": str(output),
        "morris_view_count": len(morris_views),
        "rn_view_count": len(rn_views),
        "bootstrap_resamples": bootstrap_resamples,
        "bootstrap_seed": bootstrap_seed,
        "bootstrap_confidence": BOOTSTRAP_CONFIDENCE,
        "near_tie_abs_tolerance": near_tie_abs_tolerance,
        "near_tie_rel_tolerance": near_tie_rel_tolerance,
        "impact_thresholds_kpi_units": thresholds,
        "convergence_mu_star_relative_tolerance": convergence_mu_star_relative_tolerance,
        "convergence_minimum_spearman": convergence_minimum_spearman,
        "screening_provenance": [
            {
                "source_experiment": screen_document.get("source_experiment"),
                "source_analysis_id": screen_document.get("source_analysis_id"),
                "screening_method": screen_document.get("screening_method"),
                "screening_metric": screen_document.get("screening_metric"),
                "dataset": screen_document.get("dataset"),
                "settings": screen_document.get("settings"),
                "source_evidence": screen_document.get("source_evidence"),
                "records": screen_document.get("records"),
            }
            for screen_document, _ in screening_documents
        ],
        "report_files": [
            f"{name}.{extension}"
            for name in _REQUIRED_REPORTS
            for extension in ("csv", "json")
        ]
        + [
            "analysis_summary.csv",
            "analysis_summary.json",
            "report_metadata.csv",
            "report_metadata.json",
        ],
        "report_row_counts": {name: len(rows) for name, rows in reports.items()},
    }
    _write_report(output, "analysis_summary", [summary])
    return summary
