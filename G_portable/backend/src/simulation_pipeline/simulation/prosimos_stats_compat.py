"""Compatibility correction for Prosimos process KPI interval unions."""

from datetime import timedelta

import prosimos.simulation_stats_calculator as stats


def sum_interval_union(interval_list):
    """Return the duration of the union, with Prosimos' microsecond rounding."""
    if not interval_list:
        return 0

    intervals = []
    for interval in interval_list:
        start, end = interval.start, interval.end
        if end < start:
            if start - end > timedelta(microseconds=1):
                raise ValueError("An interval ends before it starts.")
            end = start
        intervals.append((start, end))

    intervals.sort(key=lambda interval: interval[0])
    start, end = intervals[0]
    total = 0.0
    for interval_start, interval_end in intervals[1:]:
        if interval_start < end:
            end = max(end, interval_end)
        else:
            total += (end - start).total_seconds()
            start, end = interval_start, interval_end
    total += (end - start).total_seconds()
    return round(total, 6)


def install_interval_union_compatibility() -> None:
    """Use the corrected union in Prosimos' process statistics module."""
    stats.sum_interval_union = sum_interval_union
