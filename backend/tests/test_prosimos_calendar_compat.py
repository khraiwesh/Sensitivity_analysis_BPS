import os
import sys
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from joblib import Parallel, delayed
from pix_framework.discovery.resource_calendar_and_performance.crisp.resource_calendar import (
    RCalendar,
)
from prosimos.control_flow_manager import BPMN
from prosimos.simulation_stats_calculator import KPIMap, LogInfo

from src.simulation_pipeline.simulation.prosimos_calendar_compat import (
    install_zero_duration_calendar_compatibility,
)
from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator


def _check_calendar_guard_in_worker(simulator):
    with patch(
        "src.simulation_pipeline.simulation.prosimos_simulator._prosimos_run",
        side_effect=RuntimeError("test sentinel"),
    ):
        result = simulator.simulate(
            bpmn_path="missing.bpmn",
            json_path="missing.json",
            total_cases=1,
            starting_at="2023-01-01T00:00:00+02:00",
        )

    calendar = RCalendar("weekdays-only")
    calendar.add_calendar_item("FRIDAY", "FRIDAY", "00:00:00", "01:00:00")
    from_date = datetime(
        2023,
        3,
        30,
        23,
        59,
        59,
        999999,
        tzinfo=timezone(timedelta(hours=2)),
    )
    to_date = datetime(
        2023,
        3,
        31,
        0,
        0,
        33,
        76234,
        tzinfo=timezone(timedelta(hours=2)),
    )
    intervals = []
    calendar.remove_idle_times(from_date, to_date, intervals)
    time.sleep(0.1)

    return (
        os.getpid(),
        bool(getattr(RCalendar.remove_idle_times, "_bps_zero_duration_compatible", False)),
        [(interval.start, interval.end) for interval in intervals],
        result["error"],
    )


class ProsimosCalendarCompatibilityTests(unittest.TestCase):
    def setUp(self):
        install_zero_duration_calendar_compatibility()

    def test_zero_duration_event_on_nonworking_day_returns_no_intervals(self):
        calendar = RCalendar("weekdays-only")
        calendar.default_date = date(2023, 3, 27)
        timestamp = datetime(
            2023,
            3,
            30,
            23,
            59,
            59,
            999999,
            tzinfo=timezone(timedelta(hours=2)),
        )
        intervals = []

        calendar.remove_idle_times(timestamp, timestamp, intervals)

        self.assertEqual(intervals, [])

    def test_nonzero_interval_starting_on_nonworking_day_uses_next_work_period(self):
        calendar = RCalendar("weekdays-only")
        calendar.add_calendar_item("FRIDAY", "FRIDAY", "00:00:00", "01:00:00")
        from_date = datetime(
            2023,
            3,
            30,
            23,
            59,
            59,
            999999,
            tzinfo=timezone(timedelta(hours=2)),
        )
        to_date = datetime(
            2023,
            3,
            31,
            0,
            0,
            33,
            76234,
            tzinfo=timezone(timedelta(hours=2)),
        )
        intervals = []

        calendar.remove_idle_times(from_date, to_date, intervals)

        self.assertEqual(len(intervals), 1)
        self.assertEqual(intervals[0].start, datetime(2023, 3, 31, 0, 0, tzinfo=from_date.tzinfo))
        self.assertEqual(intervals[0].end, to_date)

    def test_interval_after_last_shift_skips_negative_calendar_interval(self):
        calendar = RCalendar("overnight-task")
        calendar.add_calendar_item("TUESDAY", "TUESDAY", "08:00:00", "12:00:00")
        calendar.add_calendar_item("WEDNESDAY", "WEDNESDAY", "00:00:00", "01:00:00")
        from_date = datetime(
            2023,
            2,
            28,
            23,
            59,
            59,
            999999,
            tzinfo=timezone(timedelta(hours=2)),
        )
        to_date = datetime(
            2023,
            3,
            1,
            0,
            0,
            19,
            43480,
            tzinfo=from_date.tzinfo,
        )
        intervals = []

        calendar.remove_idle_times(from_date, to_date, intervals)

        self.assertEqual(len(intervals), 1)
        self.assertEqual(
            intervals[0].start,
            datetime(2023, 3, 1, 0, 0, tzinfo=from_date.tzinfo),
        )
        self.assertEqual(intervals[0].end, to_date)
        self.assertGreaterEqual(intervals[0].duration, 0)

    def test_interval_before_first_shift_starts_at_work_period(self):
        calendar = RCalendar("early-task")
        calendar.add_calendar_item("TUESDAY", "TUESDAY", "08:00:00", "12:00:00")
        from_date = datetime(
            2023,
            2,
            28,
            7,
            30,
            tzinfo=timezone(timedelta(hours=2)),
        )
        to_date = datetime(2023, 2, 28, 8, 30, tzinfo=from_date.tzinfo)
        intervals = []

        calendar.remove_idle_times(from_date, to_date, intervals)

        self.assertEqual(len(intervals), 1)
        self.assertEqual(
            intervals[0].start,
            datetime(2023, 2, 28, 8, 0, tzinfo=from_date.tzinfo),
        )
        self.assertEqual(intervals[0].end, to_date)

    def test_interval_between_shifts_starts_at_next_work_period(self):
        calendar = RCalendar("split-shift-task")
        calendar.add_calendar_item("TUESDAY", "TUESDAY", "08:00:00", "12:00:00")
        calendar.add_calendar_item("TUESDAY", "TUESDAY", "13:00:00", "17:00:00")
        from_date = datetime(
            2023,
            2,
            28,
            12,
            30,
            tzinfo=timezone(timedelta(hours=2)),
        )
        to_date = datetime(2023, 2, 28, 13, 30, tzinfo=from_date.tzinfo)
        intervals = []

        calendar.remove_idle_times(from_date, to_date, intervals)

        self.assertEqual(len(intervals), 1)
        self.assertEqual(
            intervals[0].start,
            datetime(2023, 2, 28, 13, 0, tzinfo=from_date.tzinfo),
        )
        self.assertEqual(intervals[0].end, to_date)

    def test_first_shift_is_not_duplicated_into_off_shift_time(self):
        calendar = RCalendar("first-shift")
        calendar.add_calendar_item("MONDAY", "MONDAY", "09:00:00", "10:00:00")
        start = datetime(2023, 1, 2, 9, 30, tzinfo=timezone.utc)
        end = datetime(2023, 1, 2, 12, 0, tzinfo=timezone.utc)
        intervals = []

        calendar.remove_idle_times(start, end, intervals)

        self.assertEqual([(i.start, i.end) for i in intervals],
                         [(start, datetime(2023, 1, 2, 10, tzinfo=timezone.utc))])

    def test_multiple_shifts_and_later_days_are_clipped_to_schedule(self):
        calendar = RCalendar("split-week")
        calendar.add_calendar_item("MONDAY", "MONDAY", "09:00:00", "10:00:00")
        calendar.add_calendar_item("MONDAY", "MONDAY", "13:00:00", "14:00:00")
        calendar.add_calendar_item("TUESDAY", "TUESDAY", "09:00:00", "10:00:00")
        start = datetime(2023, 1, 2, 9, 30, 0, 1, tzinfo=timezone.utc)
        end = datetime(2023, 1, 3, 9, 30, 0, 2, tzinfo=timezone.utc)
        intervals = []

        calendar.remove_idle_times(start, end, intervals)

        self.assertEqual(
            [(i.start, i.end) for i in intervals],
            [(start, datetime(2023, 1, 2, 10, tzinfo=timezone.utc)),
             (datetime(2023, 1, 2, 13, tzinfo=timezone.utc),
              datetime(2023, 1, 2, 14, tzinfo=timezone.utc)),
             (datetime(2023, 1, 3, 9, tzinfo=timezone.utc), end)],
        )

    def test_reversed_event_interval_is_rejected(self):
        calendar = RCalendar("invalid")
        start = datetime(2023, 1, 2, 10, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, "ends before"):
            calendar.remove_idle_times(start, start - timedelta(seconds=1), [])

    def test_intersection_guard_is_idempotent(self):
        current = RCalendar.remove_idle_times
        install_zero_duration_calendar_compatibility()
        self.assertIs(RCalendar.remove_idle_times, current)

    def test_corrected_shift_is_used_in_prosimos_process_kpis(self):
        calendar = RCalendar("first-shift")
        calendar.add_calendar_item("MONDAY", "MONDAY", "09:00:00", "10:00:00")
        start = datetime(2023, 1, 2, 9, 30, tzinfo=timezone.utc)
        end = datetime(2023, 1, 2, 12, 0, tzinfo=timezone.utc)
        event = SimpleNamespace(type=BPMN.TASK, resource_id="resource",
                                enabled_datetime=start, started_datetime=start,
                                completed_datetime=end)
        trace = SimpleNamespace(started_at=start, completed_at=end, event_list=[event])
        setup = SimpleNamespace(calendars_map={"calendar": calendar},
                                resources_map={"resource": SimpleNamespace(calendar_id="calendar")})
        kpis = KPIMap()

        LogInfo(setup).compute_execution_times(trace, kpis)

        self.assertEqual(kpis.processing_time.avg, 1800)
        self.assertEqual(kpis.cycle_time.avg, 1800)
        self.assertEqual(kpis.waiting_time.avg, 0)

    def test_guard_is_installed_in_loky_workers_before_simulation(self):
        simulator = ProsimosSimulator()
        results = Parallel(
            n_jobs=2,
            backend="loky",
            batch_size=1,
        )(
            delayed(_check_calendar_guard_in_worker)(simulator)
            for _ in range(2)
        )

        # Worker reuse is timing-dependent: one loky worker may finish both tasks.
        # Require only that every task ran outside the parent process (checked below).
        expected_start = datetime(2023, 3, 31, 0, 0, tzinfo=timezone(timedelta(hours=2)))
        expected_end = datetime(2023, 3, 31, 0, 0, 33, 76234, tzinfo=expected_start.tzinfo)
        for pid, guard_installed, intervals, error in results:
            self.assertNotEqual(pid, os.getpid())
            self.assertTrue(guard_installed)
            self.assertEqual(intervals, [(expected_start, expected_end)])
            self.assertIsNotNone(error)


if __name__ == "__main__":
    unittest.main()
