"""Compatibility guard for Prosimos calendar-statistics iteration."""

from datetime import datetime, timedelta
from functools import wraps

from pix_framework.discovery.resource_calendar_and_performance.crisp.resource_calendar import (
    Interval,
    RCalendar,
)


def install_zero_duration_calendar_compatibility() -> None:
    """Intersect task execution intervals with the resource's work calendar.

    The installed calendar iterator can duplicate a day's first shift and
    incorrectly include off-shift time. Patch statistics without changing
    the installed package or the simulator's event scheduling.
    """
    current_method = RCalendar.remove_idle_times
    if getattr(current_method, "_bps_calendar_intersection_compatible", False):
        return

    @wraps(current_method)
    def remove_idle_times(self, from_date, to_date, out_intervals):
        if to_date < from_date:
            raise ValueError("Calendar interval ends before it starts.")
        if from_date == to_date:
            return
        day = from_date.date()
        last_day = to_date.date()
        while day <= last_day:
            for interval in self.work_intervals[day.weekday()]:
                interval_start = datetime.combine(
                    day,
                    interval.start.time(),
                    tzinfo=from_date.tzinfo,
                )
                interval_end = datetime.combine(
                    day,
                    interval.end.time(),
                    tzinfo=from_date.tzinfo,
                )
                start = max(from_date, interval_start)
                end = min(to_date, interval_end)
                if start < end:
                    out_intervals.append(Interval(start, end))
            day += timedelta(days=1)

    remove_idle_times._bps_zero_duration_compatible = True
    remove_idle_times._bps_calendar_intersection_compatible = True
    RCalendar.remove_idle_times = remove_idle_times
