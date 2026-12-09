import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from prosimos.simulation_stats_calculator import KPIMap
from src.simulation_pipeline.simulation.prosimos_simulator import (
    _collect_diagnostics,
    _write_diagnostics,
)


_METRICS = (
    "cycle_time",
    "processing_time",
    "waiting_time",
    "idle_cycle_time",
    "idle_processing_time",
    "idle_time",
)


class _EventType(Enum):
    TASK = "TASK"


class _FakeLogInfo:
    def __init__(self, traces, values_by_case):
        self.trace_list = traces
        self.sim_setup = SimpleNamespace(
            model_type="CRISP",
            resources_map={"resource-1": SimpleNamespace(calendar_id="calendar-1")},
        )
        self.values_by_case = values_by_case

    def compute_execution_times(self, trace, kpi_map, model_type):
        for metric, value in self.values_by_case[trace.p_case].items():
            getattr(kpi_map, metric).add_value(value)


def _make_trace(case_id):
    start = datetime(2023, 1, 1, tzinfo=timezone.utc) + timedelta(days=case_id)
    event = SimpleNamespace(
        type=_EventType.TASK,
        task_id="task-1",
        resource_id="resource-1",
        enabled_at=0.0,
        started_at=1.0,
        completed_at=4.0,
        enabled_datetime=start,
        started_datetime=start + timedelta(seconds=1),
        completed_datetime=start + timedelta(seconds=4),
        ideal_duration=3.0,
        real_duration=3.0,
        worked_intervals=[],
    )
    return SimpleNamespace(
        p_case=case_id,
        started_at=start,
        completed_at=start + timedelta(seconds=4),
        event_list=[event],
    )


def _make_process_kpis(values_by_case):
    result = KPIMap()
    for values in values_by_case.values():
        for metric, value in values.items():
            getattr(result, metric).add_value(value)
    return result


class ProsimosDiagnosticsTests(unittest.TestCase):
    def test_per_case_kpis_and_events_are_persisted_with_integrity_metadata(self):
        values_by_case = {
            0: {metric: float(index + 1) for index, metric in enumerate(_METRICS)},
            1: {metric: float(index + 2) for index, metric in enumerate(_METRICS)},
        }
        log_info = _FakeLogInfo(
            [_make_trace(0), _make_trace(1)],
            values_by_case,
        )

        cases, events, errors = _collect_diagnostics(
            log_info=log_info,
            process_kpi=_make_process_kpis(values_by_case),
            total_cases=2,
            sample_id=17,
            simulation_seed=101,
        )

        self.assertEqual(errors, [])
        self.assertEqual(len(cases), 2)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_type"], "TASK")
        self.assertEqual(events[0]["calendar_id"], "calendar-1")
        self.assertEqual(events[0]["started_at_seconds"], 1.0)
        self.assertEqual(cases[0]["processing_time_s"], 2.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            files = _write_diagnostics(temp_dir, cases, events)
            self.assertEqual(files["cases.parquet"]["rows"], 2)
            self.assertEqual(files["events.parquet"]["rows"], 2)
            self.assertTrue(files["cases.parquet"]["sha256"])
            self.assertTrue((Path(temp_dir) / "events.parquet").is_file())

    def test_missing_case_kpi_is_reported_instead_of_silently_dropped(self):
        values_by_case = {
            0: {metric: 1.0 for metric in _METRICS},
        }
        log_info = _FakeLogInfo([_make_trace(0)], values_by_case)
        process_kpis = _make_process_kpis(values_by_case)
        process_kpis.processing_time.add_value(2.0)

        cases, _, errors = _collect_diagnostics(
            log_info=log_info,
            process_kpi=process_kpis,
            total_cases=1,
            sample_id=1,
            simulation_seed=100,
        )

        self.assertEqual(len(cases), 1)
        self.assertTrue(any("Process processing_time count" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
