"""Bounded execution and recovery for EXP04 individual-parameter analyses."""

from __future__ import annotations

import hashlib
import itertools
import json
import os
from pathlib import Path
import sqlite3
import time
import tracemalloc
from contextlib import closing
from datetime import datetime, timezone
from importlib.metadata import version as package_version
from typing import Any, Callable, Iterable, Sequence

from joblib import Parallel, delayed
import numpy as np

from src.simulation_pipeline.individual_parameter_analysis import (
    MORRIS_SEEDS,
    MORRIS_TRAJECTORY_SIZES,
    SUPPORTED_DATASETS,
    IndividualMorrisDesign,
    build_individual_morris_design,
    iter_individual_morris_configurations,
    iter_resource_number_intervention_configurations,
    resource_number_intervention_manifest,
)
from src.simulation_pipeline.simulation.recovery_records import (
    atomic_json,
    digest,
    execute_or_reuse,
    read_record,
)
from src.simulation_pipeline.simulation.simulate_samples import simulate_sample


EXECUTION_SCHEMA_VERSION = 1
EXECUTION_IMPLEMENTATION_VERSION = "exp04-bounded-execution-v2-join-diagnostics"
CONFIGURATION_GENERATOR_VERSION = "exp04-individual-generator-v2"
DEFAULT_START_ISO = "2023-01-01T00:00:00+02:00"
KPI_ORDER = ("ACT", "APT", "AWT")
_KPI_METRICS = {
    "ACT": "cycle_time",
    "APT": "processing_time",
    "AWT": "waiting_time",
}
_SAMPLE_MAP_NAME = "sample_map.sqlite"

SimulationExecutor = Callable[..., dict[str, Any]]


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def _file_sha256(path: str | Path) -> str:
    hasher = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _array_sha256(values: np.ndarray) -> str:
    array = np.ascontiguousarray(values)
    hasher = hashlib.sha256()
    hasher.update(str(array.dtype).encode("ascii"))
    hasher.update(json.dumps(array.shape).encode("ascii"))
    hasher.update(array.tobytes())
    return hasher.hexdigest()


def _normalized_fingerprint(model_fingerprint: dict[str, str]) -> dict[str, str]:
    required = {"json_sha256", "bpmn_sha256"}
    if set(model_fingerprint) != required:
        raise ValueError("Model fingerprint must contain JSON and BPMN SHA-256 values.")
    normalized = {}
    for key, value in model_fingerprint.items():
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value.lower())
        ):
            raise ValueError(f"Invalid model fingerprint value for {key}.")
        normalized[key] = value.lower()
    return normalized


def _verify_source_models(
    json_model_path: str | Path,
    bpmn_path: str | Path,
    model_fingerprint: dict[str, str],
    source_data: dict[str, Any] | None = None,
) -> None:
    json_path = Path(json_model_path)
    if _file_sha256(json_path) != model_fingerprint["json_sha256"]:
        raise ValueError(f"Registered JSON model fingerprint changed: {json_path}")
    _verify_bpmn_model(bpmn_path, model_fingerprint["bpmn_sha256"])
    if source_data is not None:
        parsed = json.loads(json_path.read_text(encoding="utf-8"))
        if parsed != source_data:
            raise ValueError("Loaded source data differs from the fingerprinted model JSON.")


def _verify_bpmn_model(bpmn_path: str | Path, expected_sha256: str) -> None:
    if _file_sha256(bpmn_path) != expected_sha256:
        raise ValueError(f"Registered BPMN model fingerprint changed: {bpmn_path}")


def _validate_starting_at(starting_at: str) -> None:
    if not isinstance(starting_at, str) or not starting_at:
        raise ValueError("starting_at must be a nonempty ISO timestamp string.")
    try:
        datetime.fromisoformat(starting_at)
    except ValueError as error:
        raise ValueError("starting_at must be an ISO timestamp.") from error


def _resolve_replication_seeds(
    replications: int | None,
    simulation_seed: int,
    simulation_seeds: Sequence[int] | None,
) -> tuple[int, ...]:
    if (
        isinstance(simulation_seed, bool)
        or not isinstance(simulation_seed, int)
        or simulation_seed < 0
    ):
        raise ValueError("simulation_seed must be a nonnegative integer.")
    if simulation_seeds is not None:
        seeds = tuple(simulation_seeds)
        if not seeds or any(
            isinstance(seed, bool)
            or not isinstance(seed, int)
            or seed < 0
            or seed > 2**63 - 1
            for seed in seeds
        ):
            raise ValueError(
                "simulation_seeds must be a nonempty list of nonnegative 64-bit integers."
            )
        if len(set(seeds)) != len(seeds):
            raise ValueError("Simulation seeds must be unique across replications.")
        if replications is not None and replications != len(seeds):
            raise ValueError("replications must match the number of explicit simulation seeds.")
        return seeds

    count = 1 if replications is None else replications
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("replications must be a positive integer.")
    seeds = tuple(simulation_seed + offset for offset in range(count))
    if seeds[-1] > 2**63 - 1:
        raise ValueError("Resolved simulation seeds must fit in a signed 64-bit integer.")
    return seeds


def _resolve_workers(n_jobs: int, batch_size: int | None) -> tuple[int, int]:
    if isinstance(n_jobs, bool) or not isinstance(n_jobs, int) or n_jobs < 1:
        raise ValueError("n_jobs must be a positive integer.")
    resolved_batch = n_jobs if batch_size is None else batch_size
    if (
        isinstance(resolved_batch, bool)
        or not isinstance(resolved_batch, int)
        or resolved_batch < 1
    ):
        raise ValueError("batch_size must be a positive integer.")
    if resolved_batch > 2 * n_jobs:
        raise ValueError("batch_size may not exceed twice the configured worker limit.")
    return n_jobs, resolved_batch


def _simulator_version() -> str:
    return package_version("prosimos")


def _view_location(store_dir: Path, identity: dict[str, Any]) -> tuple[str, Path]:
    view_key = digest(identity)
    return view_key, store_dir / "analysis_views" / view_key


def _initialize_view(
    view_dir: Path,
    identity: dict[str, Any],
    analysis_type: str,
    configuration_count: int,
    *,
    design_scope: dict[str, Any] | None = None,
    design: IndividualMorrisDesign | None = None,
) -> dict[str, Any]:
    view_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = view_dir / "analysis_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("identity") != identity:
            raise ValueError(f"Existing EXP04 analysis view is incompatible: {view_dir}")
        if manifest.get("configuration_count") != configuration_count:
            raise ValueError(f"Existing EXP04 view has a different configuration count: {view_dir}")
    else:
        manifest = {
            "schema_version": EXECUTION_SCHEMA_VERSION,
            "experiment": "EXP04",
            "analysis_type": analysis_type,
            "identity": _jsonable(identity),
            "configuration_count": int(configuration_count),
            "state": "running",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "design_scope": _jsonable(design_scope),
        }
        atomic_json(manifest_path, manifest)

    if design is not None:
        _write_design(view_dir, design)
    _initialize_sample_map(view_dir / _SAMPLE_MAP_NAME)
    return manifest


def _write_design(view_dir: Path, design: IndividualMorrisDesign) -> None:
    design_path = view_dir / "morris_design.npz"
    if design_path.exists():
        with np.load(design_path, allow_pickle=False) as saved:
            if not np.array_equal(saved["samples"], design.samples):
                raise ValueError(f"Existing Morris design differs: {design_path}")
            if saved["parameter_ids"].tolist() != design.parameters["name"].astype(str).tolist():
                raise ValueError(f"Existing Morris parameter order differs: {design_path}")
    else:
        temporary = design_path.with_name(f".{design_path.name}.{os.getpid()}.tmp")
        try:
            with temporary.open("wb") as stream:
                np.savez_compressed(
                    stream,
                    samples=design.samples,
                    parameter_ids=np.asarray(
                        design.parameters["name"].astype(str).tolist(), dtype=np.str_
                    ),
                )
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, design_path)
        finally:
            if temporary.exists():
                temporary.unlink()
    atomic_json(
        view_dir / "morris_problem.json",
        {
            "problem": _jsonable(design.problem),
            "num_levels": design.num_levels,
            "n_trajectories": design.n_trajectories,
            "morris_delta": design.morris_delta,
            "configuration_g": design.configuration_g.to_dict(),
            "excluded_parameters": _jsonable(list(design.excluded_parameters)),
            "calendar_diagnostics": _jsonable(design.calendar_diagnostics),
            "extraction_warnings": _jsonable(design.extraction_warnings),
        },
    )


def _initialize_sample_map(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sample_map (
                sample_index INTEGER PRIMARY KEY,
                configuration_id TEXT NOT NULL,
                parameter_id TEXT,
                configuration_sha256 TEXT NOT NULL,
                simulation_identity_hashes_json TEXT NOT NULL
            )
            """
        )
        connection.commit()


def _insert_or_verify_sample_map(
    connection: sqlite3.Connection,
    *,
    sample_index: int,
    configuration_id: str,
    parameter_id: str | None,
    configuration_sha256: str,
    simulation_identity_hashes: Sequence[str],
) -> None:
    identities_json = json.dumps(list(simulation_identity_hashes), separators=(",", ":"))
    existing = connection.execute(
        """
        SELECT configuration_id, parameter_id, configuration_sha256,
               simulation_identity_hashes_json
        FROM sample_map WHERE sample_index = ?
        """,
        (sample_index,),
    ).fetchone()
    expected = (
        configuration_id,
        parameter_id,
        configuration_sha256,
        identities_json,
    )
    if existing is not None:
        if tuple(existing) != expected:
            raise ValueError(f"Generated EXP04 configuration changed at sample {sample_index}.")
        return
    connection.execute(
        """
        INSERT INTO sample_map (
            sample_index, configuration_id, parameter_id, configuration_sha256,
            simulation_identity_hashes_json
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (sample_index, *expected),
    )


def _simulation_identity(
    *,
    dataset: str,
    model_fingerprint: dict[str, str],
    configuration_sha256: str,
    requested_cases: int,
    starting_at: str,
    simulation_seed: int,
    replication: int,
    simulator_version: str,
) -> dict[str, Any]:
    identity_without_sample = {
        "execution_schema_version": EXECUTION_SCHEMA_VERSION,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
        "configuration_generator_version": CONFIGURATION_GENERATOR_VERSION,
        "dataset": dataset,
        "model_fingerprint": model_fingerprint,
        "configuration_sha256": configuration_sha256,
        "simulator": "Prosimos",
        "simulator_version": simulator_version,
        "requested_cases": requested_cases,
        "starting_at": starting_at,
        "simulation_seed": simulation_seed,
        "replication": replication,
        "completion_diagnostics": True,
        "kpi_contract": list(KPI_ORDER),
        "recovery_record_schema_version": 1,
    }
    sample_id = int(digest(identity_without_sample)[:15], 16)
    return {**identity_without_sample, "sample_id": sample_id}


def _record_path(store_dir: Path, identity_hash: str) -> Path:
    return store_dir / "records" / identity_hash[:2] / f"{identity_hash}.json"


def _default_simulation_executor(
    *,
    sample_id: int,
    sample_data: dict[str, Any],
    bpmn_path: str,
    requested_cases: int,
    starting_at: str,
    simulation_seed: int,
    configuration_sha256: str,
) -> dict[str, Any]:
    return simulate_sample(
        sample_id=sample_id,
        sample_data=sample_data,
        bpmn_path=bpmn_path,
        total_cases=requested_cases,
        start_iso=starting_at,
        simulation_seed=simulation_seed,
        configuration_sha256=configuration_sha256,
        capture_completion_summary=True,
    )


def _execute_configuration(
    *,
    store_dir: Path,
    attempt_dir: Path,
    dataset: str,
    configuration_id: str,
    parameter_id: str | None,
    sample_data: dict[str, Any],
    configuration_sha256: str,
    simulation_identities: Sequence[dict[str, Any]],
    bpmn_path: str,
    bpmn_sha256: str,
    executor: SimulationExecutor | None,
) -> dict[str, Any]:
    statuses = []
    for identity in simulation_identities:
        identity_hash = digest(identity)
        record_path = _record_path(store_dir, identity_hash)
        peak_python_heap_bytes = None

        def execute() -> dict[str, Any]:
            nonlocal peak_python_heap_bytes
            _verify_bpmn_model(bpmn_path, bpmn_sha256)
            active_tracing = tracemalloc.is_tracing()
            if not active_tracing:
                tracemalloc.start()
            try:
                result = (executor or _default_simulation_executor)(
                    sample_id=identity["sample_id"],
                    sample_data=sample_data,
                    bpmn_path=bpmn_path,
                    requested_cases=identity["requested_cases"],
                    starting_at=identity["starting_at"],
                    simulation_seed=identity["simulation_seed"],
                    configuration_sha256=configuration_sha256,
                )
                if tracemalloc.is_tracing():
                    _, peak_python_heap_bytes = tracemalloc.get_traced_memory()
                _verify_bpmn_model(bpmn_path, bpmn_sha256)
                return result
            finally:
                if not active_tracing and tracemalloc.is_tracing():
                    tracemalloc.stop()

        try:
            result, status, invalidated = _execute_with_lock_wait(
                record_path, identity, execute
            )
            payload = None
            if status != "failed":
                payload = read_record(record_path, identity)
            runtime_seconds = (
                payload.get("runtime_seconds") if payload is not None else None
            )
            error = result.get("error")
        except (ValueError, TypeError, RuntimeError, OSError, KeyError) as error_value:
            status = "failed"
            invalidated = None
            runtime_seconds = None
            error = f"{type(error_value).__name__}: {error_value}"

        event = {
            "simulation_identity_sha256": identity_hash,
            "configuration_id": configuration_id,
            "parameter_id": parameter_id,
            "replication": identity["replication"],
            "simulation_seed": identity["simulation_seed"],
            "status": status,
            "invalidated_record_reason": invalidated,
            "runtime_seconds": runtime_seconds,
            "recovery_record_bytes": (
                record_path.stat().st_size
                if status in ("executed", "reused") and record_path.exists()
                else 0
            ),
            "peak_traced_python_heap_bytes": peak_python_heap_bytes,
            "error": error,
        }
        event_name = f"{identity_hash}-{digest(configuration_id)[:12]}.json"
        atomic_json(attempt_dir / "events" / event_name, event)
        statuses.append(event)
    return {
        "configuration_sha256": configuration_sha256,
        "configuration_id": configuration_id,
        "replications": statuses,
    }


def _execute_with_lock_wait(
    path: Path,
    identity: dict[str, Any],
    execute: Callable[[], dict[str, Any]],
) -> tuple[dict[str, Any], str, str | None]:
    deadline = time.monotonic() + 120.0
    while True:
        try:
            return execute_or_reuse(path, identity, execute)
        except RuntimeError as error:
            if "Recovery lock is held:" not in str(error):
                raise
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for compatible recovery record: {path}")
            time.sleep(0.25)


def _configuration_jobs(
    rows: Iterable[tuple[int, dict[str, Any], dict[str, Any]]],
    *,
    dataset: str,
    store_dir: Path,
    attempt_dir: Path,
    model_fingerprint: dict[str, str],
    simulator_version: str,
    requested_cases: int,
    starting_at: str,
    simulation_seeds: Sequence[int],
    bpmn_path: Path,
    bpmn_sha256: str,
    executor: SimulationExecutor | None,
) -> Iterable[tuple[dict[str, Any], dict[str, Any]]]:
    for sample_index, metadata, sample_data in rows:
        config_hash = digest(sample_data)
        identities = [
            _simulation_identity(
                dataset=dataset,
                model_fingerprint=model_fingerprint,
                configuration_sha256=config_hash,
                requested_cases=requested_cases,
                starting_at=starting_at,
                simulation_seed=seed,
                replication=replication,
                simulator_version=simulator_version,
            )
            for replication, seed in enumerate(simulation_seeds, start=1)
        ]
        job = {
            "store_dir": store_dir,
            "attempt_dir": attempt_dir,
            "dataset": dataset,
            "configuration_id": str(metadata["configuration_id"]),
            "parameter_id": metadata.get("parameter_id"),
            "sample_data": sample_data,
            "configuration_sha256": config_hash,
            "simulation_identities": identities,
            "bpmn_path": str(bpmn_path),
            "bpmn_sha256": bpmn_sha256,
            "executor": executor,
        }
        mapping = {
            "sample_index": sample_index,
            "configuration_id": str(metadata["configuration_id"]),
            "parameter_id": metadata.get("parameter_id"),
            "configuration_sha256": config_hash,
            "simulation_identity_hashes": [digest(identity) for identity in identities],
        }
        yield job, mapping


def _run_configuration_stream(
    rows: Iterable[tuple[int, dict[str, Any], dict[str, Any]]],
    *,
    expected_configuration_count: int,
    dataset: str,
    store_dir: Path,
    view_dir: Path,
    attempt_dir: Path,
    model_fingerprint: dict[str, str],
    simulator_version: str,
    requested_cases: int,
    starting_at: str,
    simulation_seeds: Sequence[int],
    bpmn_path: Path,
    bpmn_sha256: str,
    n_jobs: int,
    batch_size: int,
    executor: SimulationExecutor | None,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    connection = sqlite3.connect(view_dir / _SAMPLE_MAP_NAME)
    counters = {
        "configuration_rows_processed": 0,
        "unique_configurations_scheduled": 0,
        "executed_replications": 0,
        "reused_replications": 0,
        "failed_replications": 0,
        "invalidated_records": 0,
        "simulated_runtime_seconds": 0.0,
        "reused_record_runtime_seconds": 0.0,
        "new_recovery_record_bytes": 0,
        "peak_traced_python_heap_bytes": 0,
    }
    row_iterator = iter(rows)
    try:
        while True:
            batch = list(itertools.islice(row_iterator, batch_size))
            if not batch:
                break
            _verify_bpmn_model(bpmn_path, bpmn_sha256)
            jobs_by_configuration: dict[str, dict[str, Any]] = {}
            mappings = []
            for job, mapping in _configuration_jobs(
                batch,
                dataset=dataset,
                store_dir=store_dir,
                attempt_dir=attempt_dir,
                model_fingerprint=model_fingerprint,
                simulator_version=simulator_version,
                requested_cases=requested_cases,
                starting_at=starting_at,
                simulation_seeds=simulation_seeds,
                bpmn_path=bpmn_path,
                bpmn_sha256=bpmn_sha256,
                executor=executor,
            ):
                mappings.append(mapping)
                jobs_by_configuration.setdefault(mapping["configuration_sha256"], job)
            connection.execute("BEGIN")
            for mapping in mappings:
                _insert_or_verify_sample_map(
                    connection,
                    sample_index=mapping["sample_index"],
                    configuration_id=mapping["configuration_id"],
                    parameter_id=mapping["parameter_id"],
                    configuration_sha256=mapping["configuration_sha256"],
                    simulation_identity_hashes=mapping["simulation_identity_hashes"],
                )
            connection.commit()

            jobs = list(jobs_by_configuration.values())
            results = Parallel(n_jobs=n_jobs, backend="loky")(
                delayed(_execute_configuration)(**job) for job in jobs
            )
            _verify_bpmn_model(bpmn_path, bpmn_sha256)
            counters["configuration_rows_processed"] += len(batch)
            counters["unique_configurations_scheduled"] += len(jobs)
            for result in results:
                for event in result["replications"]:
                    status = event["status"]
                    if status == "executed":
                        counters["executed_replications"] += 1
                        counters["simulated_runtime_seconds"] += (
                            event["runtime_seconds"] or 0.0
                        )
                    elif status == "reused":
                        counters["reused_replications"] += 1
                        counters["reused_record_runtime_seconds"] += (
                            event["runtime_seconds"] or 0.0
                        )
                    else:
                        counters["failed_replications"] += 1
                    if event["invalidated_record_reason"] is not None:
                        counters["invalidated_records"] += 1
                    if status == "executed":
                        counters["new_recovery_record_bytes"] += event[
                            "recovery_record_bytes"
                        ]
                    peak = event["peak_traced_python_heap_bytes"]
                    if peak is not None:
                        counters["peak_traced_python_heap_bytes"] = max(
                            counters["peak_traced_python_heap_bytes"], peak
                        )

            manifest["state"] = "running"
            manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
            manifest["progress"] = dict(counters)
            atomic_json(view_dir / "analysis_manifest.json", manifest)
            atomic_json(
                attempt_dir / "run_attempt.json",
                {
                    "state": "running",
                    "updated_at_utc": datetime.now(timezone.utc).isoformat(),
                    "progress": counters,
                },
            )
    finally:
        connection.close()

    if counters["configuration_rows_processed"] != expected_configuration_count:
        raise ValueError(
            "Generated configuration count differs from the declared design count: "
            f"{counters['configuration_rows_processed']} != {expected_configuration_count}."
        )
    return counters


def _validate_mapped_records(
    view_dir: Path,
    store_dir: Path,
    expected_configuration_count: int,
    expected_replications: int,
) -> tuple[bool, list[str]]:
    failures = []
    manifest = json.loads(
        (view_dir / "analysis_manifest.json").read_text(encoding="utf-8")
    )
    view_identity = manifest["identity"]
    design_scope = manifest.get("design_scope") or {}
    expected_cases = int(view_identity["requested_cases"])
    expected_seeds = view_identity["simulation_seeds"]
    expected_dataset = view_identity["dataset"]
    expected_fingerprint = view_identity["model_fingerprint"]
    expected_starting_at = design_scope.get(
        "starting_at", view_identity.get("starting_at")
    )
    expected_simulator_version = design_scope.get(
        "simulator_version", view_identity.get("simulator_version")
    )
    with closing(sqlite3.connect(view_dir / _SAMPLE_MAP_NAME)) as connection:
        rows = connection.execute(
            """
            SELECT sample_index, configuration_sha256,
                   simulation_identity_hashes_json
            FROM sample_map ORDER BY sample_index
            """
        ).fetchall()
    if len(rows) != expected_configuration_count:
        failures.append(
            f"sample mapping has {len(rows)} rows; expected {expected_configuration_count}"
        )
    for expected_index, (sample_index, config_hash, identities_json) in enumerate(rows):
        if sample_index != expected_index:
            failures.append(f"sample mapping is missing index {expected_index}")
            continue
        identity_hashes = json.loads(identities_json)
        if len(identity_hashes) != expected_replications:
            failures.append(f"sample {sample_index} has an incorrect replication count")
            continue
        for replication_index, identity_hash in enumerate(identity_hashes):
            record_path = _record_path(store_dir, identity_hash)
            try:
                record = json.loads(record_path.read_text(encoding="utf-8"))
                identity = record["payload"]["identity"]
                if digest(identity) != identity_hash:
                    raise ValueError("record identity digest differs from its mapping")
                if (
                    identity.get("dataset") != expected_dataset
                    or identity.get("model_fingerprint") != expected_fingerprint
                    or identity.get("configuration_sha256") != config_hash
                    or identity.get("requested_cases") != expected_cases
                    or identity.get("replication") != replication_index + 1
                    or identity.get("simulation_seed")
                    != expected_seeds[replication_index]
                    or identity.get("starting_at") != expected_starting_at
                    or identity.get("simulator_version") != expected_simulator_version
                ):
                    raise ValueError("record execution settings differ from the analysis view")
                read_record(record_path, identity)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                failures.append(
                    f"sample {sample_index} record {identity_hash} is invalid: {error}"
                )
    return not failures, failures


def reconstruct_kpi_arrays(
    view_dir: str | Path,
    store_dir: str | Path,
) -> Path:
    """Rebuild KPI arrays in design order from integrity-checked records."""
    view_dir = Path(view_dir)
    store_dir = Path(store_dir)
    manifest = json.loads(
        (view_dir / "analysis_manifest.json").read_text(encoding="utf-8")
    )
    count = int(manifest["configuration_count"])
    view_identity = manifest["identity"]
    design_scope = manifest.get("design_scope") or {}
    seeds = view_identity["simulation_seeds"]
    expected_cases = int(view_identity["requested_cases"])
    expected_starting_at = design_scope.get(
        "starting_at", view_identity.get("starting_at")
    )
    expected_simulator_version = design_scope.get(
        "simulator_version", view_identity.get("simulator_version")
    )
    values = np.empty((count, len(seeds), len(KPI_ORDER)), dtype=np.float64)
    config_hashes = []
    with closing(sqlite3.connect(view_dir / _SAMPLE_MAP_NAME)) as connection:
        rows = connection.execute(
            """
            SELECT sample_index, configuration_sha256,
                   simulation_identity_hashes_json
            FROM sample_map ORDER BY sample_index
            """
        ).fetchall()
    if len(rows) != count:
        raise ValueError("Cannot reconstruct KPI arrays from an incomplete sample map.")
    for expected_index, (sample_index, config_hash, identities_json) in enumerate(rows):
        if sample_index != expected_index:
            raise ValueError(f"Sample map is out of order at index {expected_index}.")
        identity_hashes = json.loads(identities_json)
        if len(identity_hashes) != len(seeds):
            raise ValueError(f"Sample {sample_index} has an invalid replication mapping.")
        config_hashes.append(config_hash)
        for replication_index, identity_hash in enumerate(identity_hashes):
            record_path = _record_path(store_dir, identity_hash)
            envelope = json.loads(record_path.read_text(encoding="utf-8"))
            identity = envelope["payload"]["identity"]
            if digest(identity) != identity_hash:
                raise ValueError("KPI array record identity differs from its sample mapping.")
            if (
                identity.get("dataset") != view_identity["dataset"]
                or identity.get("model_fingerprint")
                != view_identity["model_fingerprint"]
                or identity.get("configuration_sha256") != config_hash
                or identity.get("requested_cases") != expected_cases
                or identity.get("replication") != replication_index + 1
                or identity.get("simulation_seed") != seeds[replication_index]
                or identity.get("starting_at") != expected_starting_at
                or identity.get("simulator_version") != expected_simulator_version
                or identity.get("execution_implementation_version")
                != EXECUTION_IMPLEMENTATION_VERSION
                or identity.get("configuration_generator_version")
                != CONFIGURATION_GENERATOR_VERSION
            ):
                raise ValueError("KPI array record is incompatible with its analysis view.")
            payload = read_record(record_path, identity)
            rows_by_metric = {
                row["metric"]: row
                for row in payload["result"]["process_rows"]
            }
            for kpi_index, kpi_name in enumerate(KPI_ORDER):
                metric = _KPI_METRICS[kpi_name]
                values[expected_index, replication_index, kpi_index] = float(
                    rows_by_metric[metric]["avg"]
                )

    output = view_dir / "kpi_arrays.npz"
    temporary = output.with_name(f".{output.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("wb") as stream:
            np.savez_compressed(
                stream,
                kpi_values=values,
                kpi_names=np.asarray(KPI_ORDER, dtype=np.str_),
                simulation_seeds=np.asarray(seeds, dtype=np.int64),
                configuration_sha256=np.asarray(config_hashes, dtype=np.str_),
            )
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
    atomic_json(
        view_dir / "kpi_arrays_manifest.json",
        {
            "schema_version": 1,
            "shape": list(values.shape),
            "axes": ["configuration_in_design_order", "replication", "KPI"],
            "kpi_names": list(KPI_ORDER),
            "simulation_seeds": list(seeds),
            "aggregation": "per-configuration, per-replication KPI averages",
        },
    )
    return output


def _view_size_bytes(view_dir: Path) -> int:
    return sum(path.stat().st_size for path in view_dir.rglob("*") if path.is_file())


def _finish_view(
    *,
    view_dir: Path,
    store_dir: Path,
    attempt_dir: Path,
    manifest: dict[str, Any],
    counters: dict[str, Any],
    expected_configuration_count: int,
    expected_replications: int,
    started_at: float,
) -> dict[str, Any]:
    complete, validation_errors = _validate_mapped_records(
        view_dir,
        store_dir,
        expected_configuration_count,
        expected_replications,
    )
    if complete:
        reconstruct_kpi_arrays(view_dir, store_dir)
    manifest["state"] = "complete" if complete else "incomplete"
    manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["completion_validation_errors"] = validation_errors
    manifest["execution_summary"] = dict(counters)
    manifest["execution_summary"]["elapsed_wall_seconds"] = time.perf_counter() - started_at
    manifest["execution_summary"]["view_storage_bytes"] = _view_size_bytes(view_dir)
    atomic_json(view_dir / "analysis_manifest.json", manifest)
    manifest["execution_summary"]["view_storage_bytes"] = _view_size_bytes(view_dir)
    atomic_json(view_dir / "analysis_manifest.json", manifest)
    summary = {
        "analysis_id": view_dir.name,
        "analysis_view": str(view_dir),
        "state": manifest["state"],
        "configuration_count": expected_configuration_count,
        "replication_count": expected_replications,
        "expected_simulation_assignments": expected_configuration_count * expected_replications,
        "completion_validation_errors": validation_errors,
        "execution_summary": manifest["execution_summary"],
        "kpi_arrays": str(view_dir / "kpi_arrays.npz") if complete else None,
    }
    atomic_json(
        attempt_dir / "run_attempt.json",
        {
            "state": manifest["state"],
            "updated_at_utc": manifest["updated_at_utc"],
            "summary": summary,
        },
    )
    return summary


def _new_attempt(view_dir: Path) -> Path:
    attempt_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{os.getpid()}"
    attempt_dir = view_dir / "attempts" / attempt_id
    suffix = 1
    while attempt_dir.exists():
        attempt_dir = view_dir / "attempts" / f"{attempt_id}-{suffix}"
        suffix += 1
    (attempt_dir / "events").mkdir(parents=True)
    return attempt_dir


def _morris_design_scope(
    design: IndividualMorrisDesign,
    *,
    model_fingerprint: dict[str, str],
    requested_cases: int,
    starting_at: str,
    simulator_version: str,
) -> dict[str, Any]:
    return _jsonable(
        {
            "dataset": design.dataset,
            "group": design.group,
            "model_fingerprint": model_fingerprint,
            "sampling_seed": design.seed,
            "calendar_seed": design.calendar_seed,
            "num_levels": design.num_levels,
            "problem": design.problem,
            "parameter_ids": design.parameters["name"].astype(str).tolist(),
            "excluded_parameters": list(design.excluded_parameters),
            "configuration_g": design.configuration_g.to_dict(),
            "generator_version": CONFIGURATION_GENERATOR_VERSION,
            "requested_cases": requested_cases,
            "starting_at": starting_at,
            "simulator": "Prosimos",
            "simulator_version": simulator_version,
            "completion_diagnostics": True,
            "kpi_contract": list(KPI_ORDER),
        }
    )


def verify_morris_trajectory_prefix(
    source_view: str | Path,
    target_design: IndividualMorrisDesign,
    *,
    target_scope: dict[str, Any],
    target_simulation_seeds: Sequence[int],
    data: dict[str, Any],
) -> dict[str, Any]:
    """Verify matrix and generated-configuration prefixes before trajectory reuse."""
    source_view = Path(source_view)
    source_manifest = json.loads(
        (source_view / "analysis_manifest.json").read_text(encoding="utf-8")
    )
    if source_manifest.get("analysis_type") != "morris":
        raise ValueError("Trajectory extension source is not an individual Morris view.")
    if source_manifest.get("state") != "complete":
        raise ValueError("Trajectory extension requires a completed source view.")
    source_identity = source_manifest["identity"]
    source_scope = source_manifest.get("design_scope")
    if source_scope != _jsonable(target_scope):
        raise ValueError("Trajectory extension source has incompatible design or simulation settings.")
    source_seeds = source_identity.get("simulation_seeds", [])
    if (
        not source_seeds
        or list(target_simulation_seeds[: len(source_seeds)]) != list(source_seeds)
    ):
        raise ValueError("Trajectory extension simulation seeds are not a source prefix.")
    if target_design.n_trajectories <= int(source_identity["n_trajectories"]):
        raise ValueError("Trajectory extension must increase the trajectory count.")

    with np.load(source_view / "morris_design.npz", allow_pickle=False) as saved:
        source_samples = saved["samples"]
        source_parameter_ids = saved["parameter_ids"].tolist()
    if source_parameter_ids != target_design.parameters["name"].astype(str).tolist():
        raise ValueError("Trajectory extension parameter order differs.")
    if (
        source_samples.shape[1:] != target_design.samples.shape[1:]
        or source_samples.shape[0] > target_design.samples.shape[0]
        or not np.array_equal(
            source_samples, target_design.samples[: source_samples.shape[0]]
        )
    ):
        raise ValueError("Target Morris design does not have the source trajectory prefix.")

    with closing(sqlite3.connect(source_view / _SAMPLE_MAP_NAME)) as connection:
        source_rows = connection.execute(
            """
            SELECT sample_index, configuration_sha256
            FROM sample_map ORDER BY sample_index
            """
        ).fetchall()
    if len(source_rows) != source_samples.shape[0]:
        raise ValueError("Trajectory extension source sample map is incomplete.")
    from src.simulation_pipeline.individual_parameter_analysis import (
        generate_individual_morris_configuration,
    )

    for sample_index, saved_hash in source_rows:
        generated = generate_individual_morris_configuration(
            data, target_design, int(sample_index)
        )
        if digest(generated) != saved_hash:
            raise ValueError(
                f"Trajectory extension configuration differs at sample {sample_index}."
            )
    return {
        "source_analysis_id": source_view.name,
        "source_trajectories": int(source_identity["n_trajectories"]),
        "target_trajectories": target_design.n_trajectories,
        "verified_sample_prefix_count": int(source_samples.shape[0]),
        "verified_design_prefix_sha256": _array_sha256(source_samples),
        "configuration_prefix_verified": True,
    }


def run_individual_morris_analysis(
    *,
    dataset: str,
    group: str,
    data: dict[str, Any],
    json_model_path: str | Path,
    bpmn_path: str | Path,
    model_fingerprint: dict[str, str],
    configuration_g: Any,
    n_trajectories: int,
    sampling_seed: int,
    calendar_seed: int,
    requested_cases: int,
    store_dir: str | Path,
    simulation_seed: int = 1000,
    simulation_seeds: Sequence[int] | None = None,
    replications: int | None = None,
    starting_at: str = DEFAULT_START_ISO,
    n_jobs: int = 1,
    batch_size: int | None = None,
    extend_from: str | Path | None = None,
    simulation_executor: SimulationExecutor | None = None,
) -> dict[str, Any]:
    """Execute a conditional Morris design on demand with recoverable records."""
    if dataset not in SUPPORTED_DATASETS:
        raise ValueError(f"Unsupported EXP04 dataset: {dataset!r}.")
    if group not in ("TRD", "RC", "GW", "AD", "AC"):
        raise ValueError(f"Unsupported EXP04 Morris group: {group!r}.")
    if (
        isinstance(n_trajectories, bool)
        or not isinstance(n_trajectories, int)
        or n_trajectories not in (1, *MORRIS_TRAJECTORY_SIZES)
    ):
        raise ValueError(
            "n_trajectories must be 1 (engineering smoke test) or one of "
            f"{MORRIS_TRAJECTORY_SIZES}."
        )
    if sampling_seed not in MORRIS_SEEDS:
        raise ValueError(f"sampling_seed must be one of {MORRIS_SEEDS}.")
    if (
        isinstance(calendar_seed, bool)
        or not isinstance(calendar_seed, int)
        or calendar_seed < 0
    ):
        raise ValueError("calendar_seed must be a nonnegative integer.")
    if isinstance(requested_cases, bool) or not isinstance(requested_cases, int) or requested_cases < 1:
        raise ValueError("requested_cases must be a positive integer.")
    _validate_starting_at(starting_at)
    n_jobs, batch_size = _resolve_workers(n_jobs, batch_size)
    seeds = _resolve_replication_seeds(replications, simulation_seed, simulation_seeds)
    fingerprint = _normalized_fingerprint(model_fingerprint)
    json_model_path = Path(json_model_path).resolve()
    bpmn_path = Path(bpmn_path).resolve()
    _verify_source_models(json_model_path, bpmn_path, fingerprint, data)
    simulator_version = _simulator_version()
    design = build_individual_morris_design(
        dataset=dataset,
        group=group,
        data=data,
        bpmn_path=bpmn_path,
        n_trajectories=n_trajectories,
        seed=sampling_seed,
        calendar_seed=calendar_seed,
        configuration_g=configuration_g,
    )
    design_scope = _morris_design_scope(
        design,
        model_fingerprint=fingerprint,
        requested_cases=requested_cases,
        starting_at=starting_at,
        simulator_version=simulator_version,
    )
    extension = None
    if extend_from is not None:
        extension = verify_morris_trajectory_prefix(
            extend_from,
            design,
            target_scope=design_scope,
            target_simulation_seeds=seeds,
            data=data,
        )
    identity = {
        "analysis_type": "morris",
        "dataset": dataset,
        "group": group,
        "n_trajectories": n_trajectories,
        "design_sha256": _array_sha256(design.samples),
        "design_scope_sha256": digest(design_scope),
        "simulation_seeds": list(seeds),
        "replication_count": len(seeds),
        "requested_cases": requested_cases,
        "model_fingerprint": fingerprint,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
    }
    store_dir = Path(store_dir).resolve()
    store_dir.mkdir(parents=True, exist_ok=True)
    view_key, view_dir = _view_location(store_dir, identity)
    view_dir.mkdir(parents=True, exist_ok=True)
    from src.simulation_pipeline.simulation.recovery_records import exclusive_lock

    with exclusive_lock(view_dir / ".execution.lock"):
        manifest = _initialize_view(
            view_dir,
            identity,
            "morris",
            design.configuration_count,
            design_scope=design_scope,
            design=design,
        )
        attempt_dir = _new_attempt(view_dir)
        if extension is not None:
            manifest["trajectory_extension"] = extension
        else:
            manifest.setdefault("trajectory_extension", None)
        manifest["state"] = "running"
        manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        atomic_json(view_dir / "analysis_manifest.json", manifest)
        started = time.perf_counter()
        rows = (
            (
                sample_index,
                {
                    "configuration_id": f"morris_sample_{sample_index:08d}",
                    "parameter_id": None,
                },
                configuration,
            )
            for sample_index, configuration in iter_individual_morris_configurations(
                data, design
            )
        )
        counters = _run_configuration_stream(
            rows,
            expected_configuration_count=design.configuration_count,
            dataset=dataset,
            store_dir=store_dir,
            view_dir=view_dir,
            attempt_dir=attempt_dir,
            model_fingerprint=fingerprint,
            simulator_version=simulator_version,
            requested_cases=requested_cases,
            starting_at=starting_at,
            simulation_seeds=seeds,
            bpmn_path=bpmn_path,
            bpmn_sha256=fingerprint["bpmn_sha256"],
            n_jobs=n_jobs,
            batch_size=batch_size,
            executor=simulation_executor,
            manifest=manifest,
        )
        _verify_source_models(json_model_path, bpmn_path, fingerprint)
        summary = _finish_view(
            view_dir=view_dir,
            store_dir=store_dir,
            attempt_dir=attempt_dir,
            manifest=manifest,
            counters=counters,
            expected_configuration_count=design.configuration_count,
            expected_replications=len(seeds),
            started_at=started,
        )
    return {**summary, "group": group, "view_key": view_key}


def run_resource_number_analysis(
    *,
    dataset: str,
    data: dict[str, Any],
    resource_numbers: Any,
    json_model_path: str | Path,
    bpmn_path: str | Path,
    model_fingerprint: dict[str, str],
    requested_cases: int,
    store_dir: str | Path,
    simulation_seed: int = 1000,
    simulation_seeds: Sequence[int] | None = None,
    replications: int | None = None,
    calendar_seed: int = 100,
    starting_at: str = DEFAULT_START_ISO,
    n_jobs: int = 1,
    batch_size: int | None = None,
    simulation_executor: SimulationExecutor | None = None,
) -> dict[str, Any]:
    """Execute RN 1-to-2 capacity interventions against a shared baseline."""
    if dataset not in SUPPORTED_DATASETS:
        raise ValueError(f"Unsupported EXP04 dataset: {dataset!r}.")
    if isinstance(requested_cases, bool) or not isinstance(requested_cases, int) or requested_cases < 1:
        raise ValueError("requested_cases must be a positive integer.")
    if (
        isinstance(calendar_seed, bool)
        or not isinstance(calendar_seed, int)
        or calendar_seed < 0
    ):
        raise ValueError("calendar_seed must be a nonnegative integer.")
    _validate_starting_at(starting_at)
    n_jobs, batch_size = _resolve_workers(n_jobs, batch_size)
    seeds = _resolve_replication_seeds(replications, simulation_seed, simulation_seeds)
    fingerprint = _normalized_fingerprint(model_fingerprint)
    json_model_path = Path(json_model_path).resolve()
    bpmn_path = Path(bpmn_path).resolve()
    _verify_source_models(json_model_path, bpmn_path, fingerprint, data)
    simulator_version = _simulator_version()
    rn_manifest = resource_number_intervention_manifest(
        dataset=dataset,
        resource_numbers=resource_numbers,
        simulation_seeds=seeds,
        model_fingerprint=fingerprint,
    )
    identity = {
        "analysis_type": "resource_number_paired_intervention",
        "dataset": dataset,
        "model_fingerprint": fingerprint,
        "resource_parameter_ids": rn_manifest["resource_parameter_ids"],
        "resource_ids": rn_manifest["resource_ids"],
        "calendar_seed": calendar_seed,
        "requested_cases": requested_cases,
        "simulation_seeds": list(seeds),
        "replication_count": len(seeds),
        "starting_at": starting_at,
        "simulator": "Prosimos",
        "simulator_version": simulator_version,
        "configuration_generator_version": CONFIGURATION_GENERATOR_VERSION,
        "execution_implementation_version": EXECUTION_IMPLEMENTATION_VERSION,
        "morris_indices_applicable": False,
    }
    store_dir = Path(store_dir).resolve()
    store_dir.mkdir(parents=True, exist_ok=True)
    view_key, view_dir = _view_location(store_dir, identity)
    view_dir.mkdir(parents=True, exist_ok=True)
    from src.simulation_pipeline.simulation.recovery_records import exclusive_lock

    with exclusive_lock(view_dir / ".execution.lock"):
        manifest = _initialize_view(
            view_dir,
            identity,
            "resource_number_paired_intervention",
            rn_manifest["configuration_count"],
            design_scope={
                "rn_manifest": rn_manifest,
                "requested_cases": requested_cases,
                "simulation_seeds": list(seeds),
                "calendar_seed": calendar_seed,
            },
        )
        attempt_dir = _new_attempt(view_dir)
        manifest["state"] = "running"
        manifest["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        atomic_json(view_dir / "analysis_manifest.json", manifest)
        started = time.perf_counter()
        generated = iter_resource_number_intervention_configurations(
            data,
            resource_numbers,
            dataset=dataset,
            simulation_seeds=seeds,
        )
        rows = (
            (
                sample_index,
                {
                    "configuration_id": metadata["config_id"],
                    "parameter_id": metadata.get("parameter_id"),
                },
                configuration,
            )
            for sample_index, (metadata, configuration) in enumerate(generated)
        )
        counters = _run_configuration_stream(
            rows,
            expected_configuration_count=rn_manifest["configuration_count"],
            dataset=dataset,
            store_dir=store_dir,
            view_dir=view_dir,
            attempt_dir=attempt_dir,
            model_fingerprint=fingerprint,
            simulator_version=simulator_version,
            requested_cases=requested_cases,
            starting_at=starting_at,
            simulation_seeds=seeds,
            bpmn_path=bpmn_path,
            bpmn_sha256=fingerprint["bpmn_sha256"],
            n_jobs=n_jobs,
            batch_size=batch_size,
            executor=simulation_executor,
            manifest=manifest,
        )
        _verify_source_models(json_model_path, bpmn_path, fingerprint)
        _write_rn_pairs(
            view_dir, store_dir, resource_numbers, len(seeds), seeds
        )
        summary = _finish_view(
            view_dir=view_dir,
            store_dir=store_dir,
            attempt_dir=attempt_dir,
            manifest=manifest,
            counters=counters,
            expected_configuration_count=rn_manifest["configuration_count"],
            expected_replications=len(seeds),
            started_at=started,
        )
    return {
        **summary,
        "view_key": view_key,
        "group": "RN",
        "morris_indices_applicable": False,
        "intervention_count": rn_manifest["intervention_count"],
    }


def _write_rn_pairs(
    view_dir: Path,
    store_dir: Path,
    resource_numbers: Any,
    replication_count: int,
    simulation_seeds: Sequence[int],
) -> None:
    with closing(sqlite3.connect(view_dir / _SAMPLE_MAP_NAME)) as connection:
        rows = connection.execute(
            """
            SELECT sample_index, configuration_id, parameter_id,
                   simulation_identity_hashes_json
            FROM sample_map ORDER BY sample_index
            """
        ).fetchall()
    if not rows:
        raise ValueError("RN analysis has no sample mappings.")
    baseline_index, baseline_id, _, baseline_json = rows[0]
    if baseline_index != 0 or baseline_id != "baseline":
        raise ValueError("RN configuration zero must be the shared baseline.")
    baseline_hashes = json.loads(baseline_json)
    if len(baseline_hashes) != replication_count:
        raise ValueError("RN baseline has an invalid replication mapping.")

    resource_id_by_parameter = {
        str(row.name): str(row.resource_id)
        for row in resource_numbers.itertuples(index=False)
    }
    pairs = []
    pairing_verified = True
    for expected_index, row in enumerate(rows[1:], start=1):
        sample_index, configuration_id, parameter_id, identities_json = row
        if sample_index != expected_index:
            raise ValueError(f"RN sample map is out of order at index {expected_index}.")
        intervention_hashes = json.loads(identities_json)
        if len(intervention_hashes) != replication_count:
            raise ValueError(f"RN intervention {parameter_id!r} has an invalid replication mapping.")
        resource_id = resource_id_by_parameter.get(parameter_id)
        if resource_id is None:
            raise ValueError(f"RN parameter ID {parameter_id!r} has no resource mapping.")
        replications = []
        for replication_index, (baseline_hash, intervention_hash) in enumerate(
            zip(baseline_hashes, intervention_hashes), start=1
        ):
            baseline_path = _record_path(store_dir, baseline_hash)
            intervention_path = _record_path(store_dir, intervention_hash)
            baseline_identity = None
            intervention_identity = None
            try:
                baseline_envelope = json.loads(
                    baseline_path.read_text(encoding="utf-8")
                )
                intervention_envelope = json.loads(
                    intervention_path.read_text(encoding="utf-8")
                )
            except FileNotFoundError:
                pairing_verified = False
            else:
                baseline_identity = baseline_envelope["payload"]["identity"]
                intervention_identity = intervention_envelope["payload"]["identity"]
                if (
                    digest(baseline_identity) != baseline_hash
                    or digest(intervention_identity) != intervention_hash
                ):
                    raise ValueError("RN pair identity differs from its stored mapping.")
                read_record(baseline_path, baseline_identity)
                read_record(intervention_path, intervention_identity)
                differing_fields = {"configuration_sha256", "sample_id"}
                if {
                    key: value
                    for key, value in baseline_identity.items()
                    if key not in differing_fields
                } != {
                    key: value
                    for key, value in intervention_identity.items()
                    if key not in differing_fields
                }:
                    raise ValueError(
                        f"RN baseline and intervention are incompatible for {parameter_id!r}."
                    )
                if baseline_identity["simulation_seed"] != simulation_seeds[
                    replication_index - 1
                ]:
                    raise ValueError("RN baseline simulation seed differs from the requested seed.")
            replications.append(
                {
                    "replication": replication_index,
                    "simulation_seed": simulation_seeds[replication_index - 1],
                    "baseline_simulation_identity_sha256": baseline_hash,
                    "intervention_simulation_identity_sha256": intervention_hash,
                }
            )
        pairs.append(
            {
                "parameter_id": parameter_id,
                "resource_id": resource_id,
                "configuration_id": configuration_id,
                "baseline_configuration_id": "baseline",
                "baseline_sample_index": 0,
                "intervention_sample_index": sample_index,
                "replications": replications,
            }
        )
    if len(pairs) != len(resource_numbers):
        raise ValueError("RN intervention count differs from the extracted resource inventory.")
    atomic_json(
        view_dir / "rn_pairs.json",
        {
            "schema_version": 1,
            "analysis_method": "paired_capacity_intervention",
            "morris_indices_applicable": False,
            "pairing_state": "verified" if pairing_verified else "pending_recovery_records",
            "shared_baseline_sample_index": 0,
            "pairs": pairs,
        },
    )
