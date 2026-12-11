"""
Prosimos simulator adapter.

Wraps the Prosimos library to conform to the BaseSimulator interface.
"""

from prosimos.simulation_engine import run_simulation as _prosimos_run
from src.simulation_pipeline.simulation.base_simulator import BaseSimulator, kpi_to_dict
from src.simulation_pipeline.simulation.prosimos_calendar_compat import (
    install_zero_duration_calendar_compatibility,
)
from src.simulation_pipeline.simulation.prosimos_stats_compat import (
    install_interval_union_compatibility,
)
from typing import Dict, Any, List
import random
import hashlib
import json
import math
import tempfile
import traceback
from pathlib import Path
import numpy as np
import pandas as pd


_CASE_KPI_FIELDS = (
    "cycle_time",
    "processing_time",
    "waiting_time",
    "idle_cycle_time",
    "idle_processing_time",
    "idle_time",
)


def _parallel_join_diagnostics(graph, executions, reached_by_end):
    from prosimos.control_flow_manager import BPMN

    elements = getattr(graph, "element_info", {})
    parallel_splits = [
        element_id
        for element_id, element in elements.items()
        if element.type == BPMN.PARALLEL_GATEWAY
        and len(getattr(element, "outgoing_flows", ())) > 1
    ]
    parallel_joins = [
        element_id
        for element_id, element in elements.items()
        if element.type == BPMN.PARALLEL_GATEWAY
        and len(getattr(element, "incoming_flows", ())) > 1
    ]
    result = {
        "schema_version": 1,
        "status": "not_applicable",
        "parallel_split_ids": sorted(parallel_splits),
        "parallel_join_ids": sorted(parallel_joins),
        "checked_cases": 0,
        "failed_cases": [],
        "checked_end_events": [],
        "residual_tokens_checked": False,
    }
    if not parallel_splits and not parallel_joins:
        return result

    flow_arcs = getattr(graph, "flow_arcs", None)
    start_id = getattr(graph, "starting_event", None)
    execution_data = getattr(executions, "data", None)
    if not isinstance(flow_arcs, dict) or start_id not in elements or not isinstance(
        execution_data, dict
    ):
        result["status"] = "unsupported"
        return result

    adjacency = {element_id: [] for element_id in elements}
    for flow_id, endpoints in flow_arcs.items():
        if not isinstance(endpoints, (list, tuple)) or len(endpoints) != 2:
            result["status"] = "unsupported"
            return result
        source_id, target_id = endpoints
        if source_id not in adjacency or target_id not in adjacency:
            result["status"] = "unsupported"
            return result
        adjacency[source_id].append((flow_id, target_id))

    reachable = {start_id}
    queue = [start_id]
    while queue:
        current = queue.pop()
        for _, target_id in adjacency[current]:
            if target_id not in reachable:
                reachable.add(target_id)
                queue.append(target_id)

    dominators = {start_id: {start_id}}
    for element_id in elements:
        if element_id != start_id and element_id in reachable:
            dominators[element_id] = set(reachable)
    changed = True
    while changed:
        changed = False
        for element_id in elements:
            if element_id == start_id or element_id not in reachable:
                continue
            predecessors = [
                source_id
                for source_id, outgoing in adjacency.items()
                if any(target_id == element_id for _, target_id in outgoing)
                and source_id in reachable
            ]
            if not predecessors:
                result["status"] = "unsupported"
                return result
            updated = {element_id}.union(
                set.intersection(*(dominators[source_id] for source_id in predecessors))
            )
            if updated != dominators[element_id]:
                dominators[element_id] = updated
                changed = True

    def reaches(source_id, target_id):
        visited = {source_id}
        pending = [source_id]
        while pending:
            current = pending.pop()
            if current == target_id:
                return True
            for _, next_id in adjacency[current]:
                if next_id not in visited:
                    visited.add(next_id)
                    pending.append(next_id)
        return False

    required_by_end = {}
    for end_id, case_ids in reached_by_end.items():
        if not case_ids:
            continue
        if end_id not in reachable:
            result["status"] = "unsupported"
            return result
        required_joins = sorted(
            join_id
            for join_id in parallel_joins
            if join_id in dominators[end_id]
        )
        if not required_joins and any(
            split_id in dominators[end_id] for split_id in parallel_splits
        ):
            result["status"] = "unsupported"
            return result
        required_splits = set()
        for join_id in required_joins:
            for split_id in parallel_splits:
                if split_id not in dominators[join_id]:
                    continue
                outgoing = getattr(elements[split_id], "outgoing_flows", ())
                if not outgoing or any(
                    flow_id not in flow_arcs
                    or not reaches(flow_arcs[flow_id][1], join_id)
                    for flow_id in outgoing
                ):
                    result["status"] = "unsupported"
                    return result
                required_splits.add(split_id)
        possible_joins = {
            join_id for join_id in parallel_joins if reaches(join_id, end_id)
        }
        possible_splits = {
            split_id for split_id in parallel_splits if reaches(split_id, end_id)
        }
        if possible_joins != set(required_joins) or possible_splits != required_splits:
            result["status"] = "unsupported"
            return result
        required_by_end[end_id] = (set(case_ids), required_joins, sorted(required_splits))

    if not required_by_end:
        result["status"] = "incomplete"
        return result
    if not any(joins or splits for _, joins, splits in required_by_end.values()):
        result["status"] = "unsupported"
        return result

    failures = []
    checked_cases = set()
    for end_id, (case_ids, required_joins, required_splits) in required_by_end.items():
        result["checked_end_events"].append(end_id)
        for case_id in sorted(case_ids):
            checked_cases.add(case_id)
            for element_id in required_joins:
                if executions.get_element_executions(case_id, element_id) < 1:
                    failures.append(
                        {"case_id": case_id, "end_event_id": end_id,
                         "missing_join_id": element_id}
                    )
            for split_id in required_splits:
                case_data = (
                    execution_data.get(split_id, {})
                    .get("case_executions", {})
                    .get(case_id, {})
                )
                if case_data.get("executions", 0) < 1:
                    failures.append(
                        {"case_id": case_id, "end_event_id": end_id,
                         "missing_split_id": split_id}
                    )
                    continue
                for flow_id in elements[split_id].outgoing_flows:
                    arc_data = case_data.get("arcs", {}).get(flow_id, {})
                    if arc_data.get("executions", 0) < 1:
                        failures.append(
                            {"case_id": case_id, "end_event_id": end_id,
                             "split_id": split_id, "missing_flow_id": flow_id}
                        )

    result["checked_cases"] = len(checked_cases)
    result["failed_cases"] = failures
    result["status"] = "incomplete" if failures else "verified"
    return result


def _completion_summary(log_info, process_kpi, requested_cases, warnings):
    from prosimos.control_flow_manager import BPMN
    from prosimos.simulation_stats_calculator import KPIMap

    graph = log_info.sim_setup.bpmn_graph
    executions = graph.simulation_execution_stats
    traces = log_info.trace_list
    ids = [trace.p_case for trace in traces]
    if len(set(ids)) != len(ids):
        raise ValueError("Completion diagnostics encountered duplicate case IDs.")
    end_ids = [element_id for element_id, element in graph.element_info.items()
               if element.type == BPMN.END_EVENT]
    if not end_ids:
        raise ValueError("Completion diagnostics could not identify a BPMN end event.")
    reached = set()
    end_counts = {}
    reached_by_end = {}
    for element_id in end_ids:
        counts = {case_id: executions.get_element_executions(case_id, element_id)
                  for case_id in ids}
        end_counts[element_id] = sum(counts.values())
        reached_by_end[element_id] = {
            case_id for case_id, count in counts.items() if count > 0
        }
        reached.update(reached_by_end[element_id])
    zeros = {field: {"total": 0, "reached_end": 0, "not_reached_end": 0,
                     "not_represented": 0} for field in _CASE_KPI_FIELDS[:3]}
    model_type = getattr(log_info.sim_setup, "model_type", "CRISP")
    for trace in traces:
        kpi = KPIMap()
        log_info.compute_execution_times(trace, kpi, model_type)
        for field, counts in zeros.items():
            metric = getattr(kpi, field)
            if metric.count != 1 or not math.isfinite(float(metric.avg)):
                counts["not_represented"] += 1
            elif metric.avg == 0:
                counts["total"] += 1
                counts["reached_end" if trace.p_case in reached else "not_reached_end"] += 1
    return {
        "schema_version": 1,
        "requested_cases": int(requested_cases),
        "generated_cases": len(ids),
        "kpi_case_counts": {field: int(getattr(process_kpi, field).count)
                            for field in _CASE_KPI_FIELDS[:3]},
        "cases_reaching_end": len(reached),
        "cases_not_reaching_end": len(ids) - len(reached),
        "end_event_executions": end_counts,
        "zero_kpis": zeros,
        "warnings": list(warnings),
        "execution_issues": executions.find_issues(),
        "loop_warnings": [warning for warning in warnings if "loop" in warning.lower()],
        "parallel_branch_completion_verified": False,
        "parallel_join_diagnostics": _parallel_join_diagnostics(
            graph, executions, reached_by_end
        ),
        "residual_tokens_available": False,
    }


def _isoformat(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _collect_diagnostics(
    *,
    log_info,
    process_kpi,
    total_cases: int,
    sample_id: int,
    simulation_seed: int | None,
):
    from prosimos.simulation_stats_calculator import KPIMap

    traces = getattr(log_info, "trace_list", [])
    validation_errors = []
    case_rows = []
    event_rows = []
    seen_case_ids = set()
    model_type = getattr(log_info.sim_setup, "model_type", "CRISP")

    if len(traces) != total_cases:
        validation_errors.append(
            f"Expected {total_cases} traces, received {len(traces)}."
        )

    for trace in traces:
        case_id = getattr(trace, "p_case", None)
        if case_id in seen_case_ids:
            validation_errors.append(f"Duplicate case ID {case_id!r}.")
        seen_case_ids.add(case_id)

        per_case_kpi = KPIMap()
        log_info.compute_execution_times(trace, per_case_kpi, model_type)
        row = {
            "sample_id": int(sample_id),
            "simulation_seed": simulation_seed,
            "case_id": case_id,
            "started_at": _isoformat(getattr(trace, "started_at", None)),
            "completed_at": _isoformat(getattr(trace, "completed_at", None)),
            "event_count": len(getattr(trace, "event_list", [])),
        }
        for field in _CASE_KPI_FIELDS:
            info = getattr(per_case_kpi, field)
            value = float(info.avg) if info.count == 1 else None
            row[f"{field}_s"] = value
            if info.count != 1:
                validation_errors.append(
                    f"Case {case_id!r} {field} count is {info.count}, expected 1."
                )
            elif not math.isfinite(value) or value < 0:
                validation_errors.append(
                    f"Case {case_id!r} {field} is not finite and nonnegative: {value!r}."
                )
        case_rows.append(row)

        for event_index, event in enumerate(getattr(trace, "event_list", [])):
            resource_id = getattr(event, "resource_id", None)
            resource = getattr(log_info.sim_setup, "resources_map", {}).get(
                resource_id
            )
            event_type = getattr(event, "type", None)
            if hasattr(event_type, "value"):
                event_type = event_type.value
            elif event_type is not None and not isinstance(
                event_type, (str, int, float, bool)
            ):
                event_type = str(event_type)
            worked_intervals = [
                {
                    "start": _isoformat(getattr(interval, "start", None)),
                    "end": _isoformat(getattr(interval, "end", None)),
                }
                for interval in getattr(event, "worked_intervals", [])
            ]
            event_rows.append(
                {
                    "sample_id": int(sample_id),
                    "simulation_seed": simulation_seed,
                    "case_id": case_id,
                    "event_index": event_index,
                    "event_type": event_type,
                    "task_id": getattr(event, "task_id", None),
                    "resource_id": resource_id,
                    "calendar_id": getattr(resource, "calendar_id", None),
                    "enabled_at_seconds": getattr(event, "enabled_at", None),
                    "started_at_seconds": getattr(event, "started_at", None),
                    "completed_at_seconds": getattr(event, "completed_at", None),
                    "enabled_at": _isoformat(
                        getattr(event, "enabled_datetime", None)
                    ),
                    "started_at": _isoformat(
                        getattr(event, "started_datetime", None)
                    ),
                    "completed_at": _isoformat(
                        getattr(event, "completed_datetime", None)
                    ),
                    "ideal_duration_seconds": getattr(event, "ideal_duration", None),
                    "real_duration_seconds": getattr(event, "real_duration", None),
                    "worked_intervals_json": json.dumps(
                        worked_intervals, ensure_ascii=False
                    ),
                }
            )

    if len(seen_case_ids) != total_cases:
        validation_errors.append(
            f"Expected {total_cases} unique case IDs, received {len(seen_case_ids)}."
        )

    for field in _CASE_KPI_FIELDS:
        values = [row[f"{field}_s"] for row in case_rows]
        if any(value is None for value in values):
            continue
        aggregate = getattr(process_kpi, field)
        if aggregate.count != total_cases:
            validation_errors.append(
                f"Process {field} count is {aggregate.count}, expected {total_cases}."
            )
            continue
        if not math.isclose(
            float(sum(values)),
            float(aggregate.total),
            rel_tol=1e-12,
            abs_tol=1e-7,
        ):
            validation_errors.append(
                f"Per-case {field} total {sum(values)!r} does not match "
                f"process total {aggregate.total!r}."
            )

    return case_rows, event_rows, validation_errors


def _write_diagnostics(diagnostics_dir: str | Path, case_rows, event_rows):
    diagnostics_path = Path(diagnostics_dir)
    diagnostics_path.mkdir(parents=True, exist_ok=True)
    payloads = {
        "cases.parquet": pd.DataFrame(case_rows),
        "events.parquet": pd.DataFrame(
            event_rows,
            columns=(
                "sample_id",
                "simulation_seed",
                "case_id",
                "event_index",
                "event_type",
                "task_id",
                "resource_id",
                "calendar_id",
                "enabled_at_seconds",
                "started_at_seconds",
                "completed_at_seconds",
                "enabled_at",
                "started_at",
                "completed_at",
                "ideal_duration_seconds",
                "real_duration_seconds",
                "worked_intervals_json",
            ),
        ),
    }
    files = {}
    for name, frame in payloads.items():
        output_path = diagnostics_path / name
        temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
        frame.to_parquet(temporary_path, index=False, compression="snappy")
        temporary_path.replace(output_path)
        files[name] = {
            "sha256": _sha256_file(output_path),
            "bytes": output_path.stat().st_size,
            "rows": len(frame),
        }
    return files


def _write_json_atomic(path: Path, payload: dict):
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


class ProsimosSimulator(BaseSimulator):
    """Adapter for Prosimos process simulator."""

    def __init__(self):
        """Initialize the Prosimos simulator."""
        self.validate()
        install_zero_duration_calendar_compatibility()
        install_interval_union_compatibility()

    def validate(self) -> bool:
        """Check that Prosimos is installed and importable."""
        try:
            import prosimos  # noqa: F401
            return True
        except ImportError:
            raise ImportError("Prosimos is not installed. Install with: pip install prosimos")

    @property
    def name(self) -> str:
        """Return simulator name."""
        return "Prosimos"

    def simulate(
        self,
        bpmn_path: str,
        json_path: str,
        total_cases: int,
        starting_at: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Run a Prosimos simulation and return structured KPI results.

        Parameters
        ----------
        bpmn_path : str
            Path to the BPMN model.
        json_path : str
            Path to the JSON configuration with sampled parameters.
        total_cases : int
            Number of cases to simulate.
        starting_at : str
            ISO timestamp for simulation start (e.g., "2023-01-01T00:00:00+02:00").
        **kwargs
            Additional arguments (unused for Prosimos).

        Returns
        -------
        Dict[str, Any]
            Dictionary with keys: "process_rows", "task_rows",
            "resource_rows", "case_rows", "error".
        """
        try:
            install_zero_duration_calendar_compatibility()
            install_interval_union_compatibility()

            simulation_seed = kwargs.get("seed")
            if simulation_seed is not None:
                if (
                    isinstance(simulation_seed, bool)
                    or not isinstance(simulation_seed, (int, np.integer))
                    or simulation_seed < 0
                    or simulation_seed > np.iinfo(np.uint32).max
                ):
                    raise ValueError(
                        "Prosimos simulation seed must be a nonnegative uint32."
                    )
                np.random.seed(int(simulation_seed))
                random.seed(int(simulation_seed))

            capture_completion = kwargs.get("capture_completion_summary", False)
            simulation_warnings = []
            if capture_completion:
                from prosimos.warning_logger import warning_logger
                warning_logger.clear_warnings()
            try:
                res = _prosimos_run(
                    bpmn_path=str(bpmn_path),
                    json_path=str(json_path),
                    total_cases=total_cases,
                    starting_at=starting_at,
                    stat_out_path=None,
                    log_out_path=None,
                )
            finally:
                if capture_completion:
                    simulation_warnings = warning_logger.get_all_warnings()
                    warning_logger.clear_warnings()

            # Validate return shape
            if not (
                isinstance(res, tuple)
                and len(res) == 2
                and isinstance(res[0], (list, tuple))
                and len(res[0]) >= 5
            ):
                raise RuntimeError(f"Unexpected return shape from Prosimos")

            process_kpi, task_kpi, resource_kpi, started, ended = res[0][:5]
            log_info = res[1]
            completion_summary = (
                _completion_summary(log_info, process_kpi, total_cases, simulation_warnings)
                if capture_completion else None
            )

            # Extract element info for task names
            bpmn_graph = getattr(getattr(log_info, "sim_setup", None), "bpmn_graph", None)
            element_info = getattr(bpmn_graph, "element_info", {}) if bpmn_graph else {}

            # -------- Process-level KPIs --------
            proc_rows = [
                {"metric": "cycle_time",           **kpi_to_dict(process_kpi.cycle_time)},
                {"metric": "processing_time",      **kpi_to_dict(process_kpi.processing_time)},
                {"metric": "waiting_time",         **kpi_to_dict(process_kpi.waiting_time)},
                {"metric": "idle_cycle_time",      **kpi_to_dict(process_kpi.idle_cycle_time)},
                {"metric": "idle_processing_time", **kpi_to_dict(process_kpi.idle_processing_time)},
                {"metric": "idle_time",            **kpi_to_dict(process_kpi.idle_time)},
            ]

            # -------- Task-level KPIs --------
            task_rows: List[Dict[str, Any]] = []
            for task_id, kmap in task_kpi.items():
                task_name = None
                if element_info and task_id in element_info:
                    try:
                        task_name = element_info[task_id].name
                    except Exception:
                        pass

                task_rows.append(
                    {
                        "task_id": task_id,
                        "task_name": task_name,
                        "count": getattr(getattr(kmap, "cycle_time", None), "count", None),
                        "duration_min":   getattr(getattr(kmap, "duration", None), "min", None),
                        "duration_max":   getattr(getattr(kmap, "duration", None), "max", None),
                        "duration_avg":   getattr(getattr(kmap, "duration", None), "avg", None),
                        "duration_total": getattr(getattr(kmap, "duration", None), "total", None),
                        "waiting_min":    getattr(getattr(kmap, "waiting_time", None), "min", None),
                        "waiting_max":    getattr(getattr(kmap, "waiting_time", None), "max", None),
                        "waiting_avg":    getattr(getattr(kmap, "waiting_time", None), "avg", None),
                        "waiting_total":  getattr(getattr(kmap, "waiting_time", None), "total", None),
                        "processing_min":   getattr(getattr(kmap, "processing_time", None), "min", None),
                        "processing_max":   getattr(getattr(kmap, "processing_time", None), "max", None),
                        "processing_avg":   getattr(getattr(kmap, "processing_time", None), "avg", None),
                        "processing_total": getattr(getattr(kmap, "processing_time", None), "total", None),
                        "cycle_min":      getattr(getattr(kmap, "cycle_time", None), "min", None),
                        "cycle_max":      getattr(getattr(kmap, "cycle_time", None), "max", None),
                        "cycle_avg":      getattr(getattr(kmap, "cycle_time", None), "avg", None),
                        "cycle_total":    getattr(getattr(kmap, "cycle_time", None), "total", None),
                        "idle_min":       getattr(getattr(kmap, "idle_time", None), "min", None),
                        "idle_max":       getattr(getattr(kmap, "idle_time", None), "max", None),
                        "idle_avg":       getattr(getattr(kmap, "idle_time", None), "avg", None),
                        "idle_total":     getattr(getattr(kmap, "idle_time", None), "total", None),
                        "idle_cycle_min":    getattr(getattr(kmap, "idle_cycle_time", None), "min", None),
                        "idle_cycle_max":    getattr(getattr(kmap, "idle_cycle_time", None), "max", None),
                        "idle_cycle_avg":    getattr(getattr(kmap, "idle_cycle_time", None), "avg", None),
                        "idle_cycle_total":  getattr(getattr(kmap, "idle_cycle_time", None), "total", None),
                        "idle_proc_min":     getattr(getattr(kmap, "idle_processing_time", None), "min", None),
                        "idle_proc_max":     getattr(getattr(kmap, "idle_processing_time", None), "max", None),
                        "idle_proc_avg":     getattr(getattr(kmap, "idle_processing_time", None), "avg", None),
                        "idle_proc_total":   getattr(getattr(kmap, "idle_processing_time", None), "total", None),
                        "cost_min":       getattr(getattr(kmap, "cost", None), "min", None),
                        "cost_max":       getattr(getattr(kmap, "cost", None), "max", None),
                        "cost_avg":       getattr(getattr(kmap, "cost", None), "avg", None),
                        "cost_total":     getattr(getattr(kmap, "cost", None), "total", None),
                    }
                )

            # -------- Resource-level KPIs --------
            resource_rows: List[Dict[str, Any]] = []
            for rid, rinfo in resource_kpi.items():
                resource_rows.append(
                    {
                        "resource_id": rid,
                        "resource_name": getattr(
                            getattr(rinfo, "r_profile", None), "resource_name", None
                        ),
                        "tasks_allocated": getattr(rinfo, "task_allocated", None),
                        "worked_time_s": getattr(rinfo, "worked_time", None),
                        "available_time_s": getattr(rinfo, "available_time", None),
                        "utilization": getattr(rinfo, "utilization", None),
                    }
                )

            # -------- Case-level data --------
            case_rows: List[Dict[str, Any]] = []
            for tr in getattr(log_info, "trace_list", []):
                try:
                    dur_s = (tr.completed_at - tr.started_at).total_seconds()
                except Exception:
                    dur_s = None
                case_rows.append(
                    {
                        "case_id": getattr(tr, "p_case", None),
                        "started_at": getattr(tr, "started_at", None),
                        "completed_at": getattr(tr, "completed_at", None),
                        "cycle_time_s": dur_s,
                    }
                )

            diagnostic_manifest = None
            diagnostic_validation_errors = []
            if kwargs.get("capture_diagnostics", False):
                diagnostics_dir = kwargs.get("diagnostics_dir")
                sample_id = kwargs.get("sample_id")
                configuration_sha256 = kwargs.get("configuration_sha256")
                if diagnostics_dir is None:
                    raise ValueError(
                        "diagnostics_dir is required when capture_diagnostics=True."
                    )
                if sample_id is None or configuration_sha256 is None:
                    raise ValueError(
                        "sample_id and configuration_sha256 are required for diagnostics."
                    )
                case_diagnostics, event_rows, diagnostic_validation_errors = (
                    _collect_diagnostics(
                        log_info=log_info,
                        process_kpi=process_kpi,
                        total_cases=total_cases,
                        sample_id=int(sample_id),
                        simulation_seed=simulation_seed,
                    )
                )
                diagnostic_files = _write_diagnostics(
                    diagnostics_dir,
                    case_diagnostics,
                    event_rows,
                )
                summary = {
                    "schema_version": 1,
                    "sample_id": int(sample_id),
                    "configuration_sha256": configuration_sha256,
                    "simulation_seed": simulation_seed,
                    "total_cases": int(total_cases),
                    "case_rows": len(case_diagnostics),
                    "event_rows": len(event_rows),
                    "validation_errors": diagnostic_validation_errors,
                    "files": diagnostic_files,
                }
                summary_path = Path(diagnostics_dir) / "diagnostics_summary.json"
                _write_json_atomic(summary_path, summary)
                diagnostic_manifest = {
                    "summary": summary,
                    "summary_sha256": _sha256_file(summary_path),
                    "summary_bytes": summary_path.stat().st_size,
                }

            return {
                "process_rows": proc_rows,
                "task_rows": task_rows,
                "resource_rows": resource_rows,
                "case_rows": case_rows,
                "error": None,
                "diagnostic_manifest": diagnostic_manifest,
                "diagnostic_validation_errors": diagnostic_validation_errors,
                "completion_summary": completion_summary,
            }

        except Exception as e:
            return {
                "process_rows": [],
                "task_rows": [],
                "resource_rows": [],
                "case_rows": [],
                "error": str(e),
                "traceback": traceback.format_exc(),
                "simulation_warnings": simulation_warnings if "simulation_warnings" in locals() else [],
            }
