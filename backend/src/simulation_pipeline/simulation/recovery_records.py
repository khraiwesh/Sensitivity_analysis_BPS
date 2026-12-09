"""Integrity-checked, atomic records for individual EXP01 simulations."""

import hashlib
from contextlib import contextmanager
import json
import math
import numbers
import os
from pathlib import Path
import tempfile
import time
import uuid
import numpy as np


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=_json_value).encode("utf-8")


def _json_value(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(canonical_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


@contextmanager
def exclusive_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt
            stream.seek(0, os.SEEK_END)
            if not stream.tell():
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise RuntimeError(f"Recovery lock is held: {path}") from error
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise RuntimeError(f"Recovery lock is held: {path}") from error
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def validate_result(result, sample_id, cases, require_diagnostics):
    if result.get("error") is not None or result.get("sample_id") != sample_id:
        raise ValueError("Simulation did not complete successfully")
    rows = result.get("process_rows")
    if not isinstance(rows, list):
        raise ValueError("Missing process KPI rows")
    if any(not isinstance(row, dict) or row.get("sample_id") != sample_id or
           not isinstance(row.get("metric"), str) for row in rows):
        raise ValueError("Invalid process KPI row identifiers")
    if len({row["metric"] for row in rows}) != len(rows):
        raise ValueError("Duplicate process KPI metrics")
    for metric in ("cycle_time", "processing_time", "waiting_time"):
        matching = [row for row in rows if row.get("metric") == metric]
        if len(matching) != 1 or matching[0].get("sample_id") != sample_id:
            raise ValueError(f"Missing or duplicate {metric} KPI")
        row = matching[0]
        if row.get("count") != cases:
            raise ValueError(f"Incomplete {metric} case count")
        for field in ("min", "max", "avg", "total"):
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
                raise ValueError(f"Invalid {metric} {field}")
    if require_diagnostics:
        summary = result.get("completion_summary")
        if not isinstance(summary, dict) or summary.get("schema_version") != 1 or summary.get("requested_cases") != cases:
            raise ValueError("Missing or incompatible completion diagnostics")
        if summary.get("generated_cases") != cases:
            raise ValueError("Incomplete generated case count")
        reached = summary.get("cases_reaching_end")
        not_reached = summary.get("cases_not_reaching_end")
        if (isinstance(reached, bool) or not isinstance(reached, int) or reached < 0 or
                isinstance(not_reached, bool) or not isinstance(not_reached, int) or not_reached < 0 or
                reached + not_reached != cases):
            raise ValueError("Inconsistent end-event counts")
        kpi_counts = summary.get("kpi_case_counts")
        if not isinstance(kpi_counts, dict) or any(kpi_counts.get(metric) != cases
               for metric in ("cycle_time", "processing_time", "waiting_time")):
            raise ValueError("Inconsistent diagnostic KPI case counts")
        end_counts = summary.get("end_event_executions")
        if not isinstance(end_counts, dict) or not end_counts or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in end_counts.values()
        ):
            raise ValueError("Missing or invalid end-event execution counts")
        if sum(end_counts.values()) < reached:
            raise ValueError("End-event executions cannot cover the reported reached cases")
        for key in ("warnings", "loop_warnings", "execution_issues"):
            if not isinstance(summary.get(key), list) or not all(isinstance(value, str) for value in summary[key]):
                raise ValueError(f"Missing or invalid diagnostic {key}")
        if summary.get("parallel_branch_completion_verified") is not False or summary.get("residual_tokens_available") is not False:
            raise ValueError("Invalid parallel completion limitation")
        zero_kpis = summary.get("zero_kpis")
        if not isinstance(zero_kpis, dict):
            raise ValueError("Missing zero-count diagnostics")
        for metric in ("cycle_time", "processing_time", "waiting_time"):
            zero = zero_kpis.get(metric)
            if not isinstance(zero, dict) or any(
                isinstance(zero.get(key), bool) or not isinstance(zero.get(key), int) or zero[key] < 0
                for key in ("total", "reached_end", "not_reached_end", "not_represented")
            ):
                raise ValueError(f"Missing or invalid {metric} zero-count diagnostics")
            if (zero["total"] != zero["reached_end"] + zero["not_reached_end"] or
                    zero["reached_end"] > reached or zero["not_reached_end"] > not_reached or
                    zero["total"] + zero["not_represented"] > cases):
                raise ValueError(f"Inconsistent {metric} zero-count diagnostics")


def read_record(path, identity):
    path = Path(path)
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError("Invalid recovery record")
    if record.get("schema_version") != 1 or record.get("status") != "completed":
        raise ValueError("Incomplete recovery record")
    payload = record.get("payload")
    if not isinstance(payload, dict):
        raise ValueError("Invalid recovery payload")
    if record.get("sha256") != digest(payload):
        raise ValueError("Recovery record integrity check failed")
    if payload["identity"] != identity:
        raise ValueError("Recovery record inputs are incompatible")
    if not isinstance(payload.get("runtime_seconds"), (int, float)) or not math.isfinite(payload["runtime_seconds"]) or payload["runtime_seconds"] < 0:
        raise ValueError("Invalid simulation runtime")
    if not isinstance(payload.get("result"), dict):
        raise ValueError("Invalid recovery result")
    validate_result(payload["result"], identity["sample_id"], identity["requested_cases"],
                    identity["completion_diagnostics"])
    return payload


def sample_identity(context, sample_id, configuration_hash, replication, simulation_seed,
                    cases, starting_at, completion_diagnostics):
    return {
        **context["identity"], "sample_id": sample_id,
        "configuration_sha256": configuration_hash, "replication": replication,
        "simulation_seed": simulation_seed, "requested_cases": cases,
        "starting_at": starting_at, "completion_diagnostics": completion_diagnostics,
    }


def execute_or_reuse(path, identity, execute):
    """Run one simulation or reuse an intact, exactly compatible record."""
    path = Path(path)
    with exclusive_lock(path.with_suffix(".lock")):
        return _execute_locked(path, identity, execute)


def _execute_locked(path, identity, execute):
    invalidated = None
    if path.exists():
        try:
            payload = read_record(path, identity)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as error:
            invalidated = f"{type(error).__name__}: {error}"
            quarantine = path.parent / "invalid" / (path.name + "." + uuid.uuid4().hex)
            quarantine.parent.mkdir(parents=True, exist_ok=True)
            os.replace(path, quarantine)
            atomic_json(quarantine.with_name(quarantine.name + ".reason.json"),
                        {"reason": invalidated, "original_path": str(path)})
        else:
            return payload["result"], "reused", None
    started = time.perf_counter()
    result = execute()
    elapsed = time.perf_counter() - started
    if result.get("error"):
        return result, "failed", invalidated
    validate_result(result, identity["sample_id"], identity["requested_cases"],
                    identity["completion_diagnostics"])
    persisted = {
        "sample_id": result["sample_id"], "error": None, "traceback": None,
        "process_rows": result["process_rows"], "task_rows": [], "resource_rows": [],
        "case_rows": [], "completion_summary": result.get("completion_summary"),
    }
    payload = {"identity": identity, "result": persisted, "runtime_seconds": elapsed}
    atomic_json(path, {"schema_version": 1, "status": "completed", "payload": payload,
                       "sha256": digest(payload)})
    return persisted, "executed", invalidated
