import sys
import os
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from joblib import Parallel, delayed
import pandas as pd
from pix_framework.discovery.resource_calendar_and_performance.crisp.resource_calendar import Interval
from prosimos.control_flow_manager import BPMN
import prosimos.simulation_stats_calculator as stats

from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator
from src.simulation_pipeline.simulation.prosimos_stats_compat import (
    install_interval_union_compatibility,
    sum_interval_union,
)


def _check_worker_guard(simulator):
    with patch.object(stats, "sum_interval_union", return_value=-1):
        with patch(
            "src.simulation_pipeline.simulation.prosimos_simulator._prosimos_run",
            side_effect=RuntimeError("test sentinel"),
        ):
            simulator.simulate("unused.bpmn", "unused.json", 1, "2023-01-01T00:00:00Z")
        installed = stats.sum_interval_union is sum_interval_union
        time.sleep(0.1)
        return os.getpid(), installed


class ProsimosIntervalUnionTests(unittest.TestCase):
    def setUp(self):
        self.base = datetime(2023, 1, 1, tzinfo=timezone.utc)

    def intervals(self, pairs):
        return [
            Interval(self.base + timedelta(seconds=start), self.base + timedelta(seconds=end))
            for start, end in pairs
        ]

    def test_overlapping_nested_adjacent_and_zero_duration(self):
        examples = (
            ([], 0),
            ([(0, 10), (5, 15)], 15),
            ([(3, 4), (0, 10), (1, 2)], 10),
            ([(0, 5), (5, 10)], 10),
            ([(0, 0), (1, 1), (2, 4)], 2),
            ([(0, 2), (4, 6), (5, 9)], 7),
            ([(0, 10), (0, 10), (10, 10)], 10),
            ([(0, 10), (1, 1), (2, 3), (10, 15)], 15),
            ([(0, 0.1), (0.1, 0.2), (1, 1.3)], 0.5),
        )
        self.assertEqual(sum_interval_union(None), 0)
        for intervals, expected in examples:
            with self.subTest(intervals=intervals):
                self.assertEqual(sum_interval_union(self.intervals(intervals)), expected)

    def test_reversed_interval_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "ends before"):
            sum_interval_union(self.intervals([(2, 1)]))

    def test_microsecond_reversal_is_zero_length(self):
        self.assertEqual(sum_interval_union(self.intervals([(1, 0.999999)])), 0)

    def test_process_kpis_use_correct_union_without_changing_trace(self):
        class WorkCalendar:
            def remove_idle_times(self, start, end, output):
                output.append(Interval(start, end))

        setup = SimpleNamespace(
            calendars_map={"calendar": WorkCalendar()},
            resources_map={"resource": SimpleNamespace(calendar_id="calendar")},
        )
        intervals = self.intervals([(0, 10), (1, 2), (3, 4)])
        events = [
            SimpleNamespace(
                type=BPMN.TASK,
                resource_id="resource",
                enabled_datetime=interval.start,
                started_datetime=interval.start,
                completed_datetime=interval.end,
            )
            for interval in intervals
        ]
        trace = SimpleNamespace(
            started_at=self.base,
            completed_at=self.base + timedelta(seconds=10),
            event_list=events,
        )
        kpis = stats.KPIMap()
        log_info = stats.LogInfo(setup)
        with patch.object(stats, "sum_interval_union", sum_interval_union):
            log_info.compute_execution_times(trace, kpis)
        self.assertEqual(kpis.processing_time.avg, 10)
        self.assertEqual(kpis.idle_processing_time.avg, 10)
        self.assertEqual(kpis.cycle_time.avg, 10)
        self.assertEqual([(event.started_datetime, event.completed_datetime) for event in events],
                         [(interval.start, interval.end) for interval in intervals])

    def test_simulator_installs_guard_before_calling_prosimos(self):
        simulator = ProsimosSimulator()
        with patch.object(stats, "sum_interval_union", return_value=-1):
            with patch(
                "src.simulation_pipeline.simulation.prosimos_simulator._prosimos_run",
                side_effect=RuntimeError("test sentinel"),
            ) as run:
                simulator.simulate("unused.bpmn", "unused.json", 1, "2023-01-01T00:00:00Z")
            run.assert_called_once()
            self.assertIs(stats.sum_interval_union, sum_interval_union)

    def test_installation_is_idempotent(self):
        install_interval_union_compatibility()
        install_interval_union_compatibility()
        self.assertIs(stats.sum_interval_union, sum_interval_union)

    def test_guard_is_installed_in_worker_without_starting_simulation(self):
        results = Parallel(n_jobs=2, backend="loky", batch_size=1)(
            delayed(_check_worker_guard)(ProsimosSimulator()) for _ in range(2)
        )
        self.assertEqual(len({pid for pid, _ in results}), 2)
        self.assertTrue(all(pid != os.getpid() and installed for pid, installed in results))

if __name__ == "__main__":
    unittest.main()
