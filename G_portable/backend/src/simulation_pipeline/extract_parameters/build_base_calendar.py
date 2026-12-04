from decimal import Decimal, InvalidOperation
import math
from typing import Any, Dict, List
import pandas as pd


def _boundary_minute(value: str, *, is_end: bool = False) -> int:
    if not isinstance(value, str):
        raise ValueError(f"Calendar boundary must be a string, got {value!r}.")

    if is_end and value.startswith("23:59:59.999"):
        return 24 * 60

    parts = value.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"Invalid calendar boundary: {value!r}.")

    try:
        hour, minute = int(parts[0]), int(parts[1])
        second = Decimal(parts[2]) if len(parts) == 3 else Decimal(0)
    except (ValueError, InvalidOperation) as exc:
        raise ValueError(f"Invalid calendar boundary: {value!r}.") from exc

    if is_end and hour == 24 and minute == 0 and second == 0:
        return 24 * 60
    if not 0 <= hour < 24 or not 0 <= minute < 60 or second != 0:
        raise ValueError(
            f"Calendar boundary {value!r} is not aligned to a whole minute."
        )
    return hour * 60 + minute


def infer_calendar_resolution_minutes(config: Dict[str, Any]) -> int:
    """Infer a model-specific slot size from source calendar boundaries."""
    boundaries = [60]
    periods = list(config.get("arrival_time_calendar", []))
    for calendar in config.get("resource_calendars", []):
        periods.extend(calendar.get("time_periods", []))

    for period in periods:
        boundaries.append(_boundary_minute(period["beginTime"]))
        boundaries.append(_boundary_minute(period["endTime"], is_end=True))

    resolution = math.gcd(*boundaries)
    if resolution <= 0 or (24 * 60) % resolution:
        raise ValueError(
            f"Inferred calendar resolution {resolution} minutes does not divide a day."
        )
    return resolution


def build_base_calendar(slot_duration_minutes: int = 60) -> pd.DataFrame:
    """
    Construct a weekly base calendar using equal-sized minute slots.

    The calendar covers Monday through Sunday. By default, it retains the
    historical 1-hour resolution. The final slot of each day ends at the
    Prosimos-compatible ``23:59:59.999000`` boundary.

    For each day, slots are created:
      - slot_id is a running integer starting at 1.
      - beginTime and endTime are aligned to ``slot_duration_minutes``.

    Returns
    -------
    pd.DataFrame
        DataFrame with one row per slot and columns:
        ['slot_id', 'day', 'beginTime', 'endTime'].
    """
    if (
        isinstance(slot_duration_minutes, bool)
        or not isinstance(slot_duration_minutes, int)
        or slot_duration_minutes <= 0
        or (24 * 60) % slot_duration_minutes
    ):
        raise ValueError("slot_duration_minutes must be a positive divisor of 1440.")

    day_order: List[str] = [
        "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY",
        "FRIDAY", "SATURDAY", "SUNDAY"
    ]

    base_calendar: List[Dict] = []
    slot_id = 1

    for day in day_order:
        for start_minute in range(0, 24 * 60, slot_duration_minutes):
            end_minute = start_minute + slot_duration_minutes
            begin_hour, begin_remainder = divmod(start_minute, 60)
            begin_time = f"{begin_hour:02}:{begin_remainder:02}:00"

            if end_minute == 24 * 60:
                end_time = "23:59:59.999000"
            else:
                end_hour, end_remainder = divmod(end_minute, 60)
                end_time = f"{end_hour:02}:{end_remainder:02}:00"

            base_calendar.append({
                "slot_id": slot_id,
                "day": day,
                "beginTime": begin_time,
                "endTime": end_time,
            })
            slot_id += 1

    df = pd.DataFrame(base_calendar)
    return df


def add_neighboring_slots(df_base_calendar: pd.DataFrame) -> pd.DataFrame:
    """
    Annotate a base calendar with neighboring slot IDs within the same day.

    For each row (slot) in the input calendar, this function computes the
    previous and next slot in the same day and stores them as a list of
    integers in a new column 'neighboring_slots'. The first slot of the
    day has only a next neighbor; the last slot has only a previous one.

    Parameters
    ----------
    df_base_calendar : pd.DataFrame
        Base calendar DataFrame with at least:
        ['slot_id', 'day', 'beginTime', 'endTime'].

    Returns
    -------
    pd.DataFrame
        A copy of the input DataFrame, sorted by ['day', 'slot_id'], with
        an additional column:
          - 'neighboring_slots' : list[int] of neighboring slot_ids in
            the same day.
    """
    # Ensure consistent ordering within each day
    df = df_base_calendar.sort_values(["day", "slot_id"]).reset_index(drop=True)

    # Compute prev/next slot_id within the same day
    g = df.groupby("day", sort=False)
    df["prev_slot"] = g["slot_id"].shift(1)
    df["next_slot"] = g["slot_id"].shift(-1)

    # Build list of neighbors (drop NaNs, cast to int)
    df["neighboring_slots"] = df[["prev_slot", "next_slot"]].apply(
        lambda s: [int(x) for x in s if pd.notna(x)],
        axis=1,
    )

    # Drop helper cols
    df = df.drop(columns=["prev_slot", "next_slot"])

    return df


def build_calendar_with_neighbors(
    slot_duration_minutes: int = 60,
) -> pd.DataFrame:
    """
    Build a full weekly base calendar and annotate neighboring slots.

    Internally:
      1. Calls `build_base_calendar` to create a 7-day calendar
         (Monday–Sunday) using the requested slot duration.
      2. Calls `add_neighboring_slots` to add a 'neighboring_slots'
         list column.
      3. Sorts the final result by 'slot_id'.

    Returns
    -------
    pd.DataFrame
        Calendar DataFrame with columns:
        ['slot_id', 'day', 'beginTime', 'endTime', 'neighboring_slots'].
    """
    df_base = build_base_calendar(slot_duration_minutes)
    df_full = add_neighboring_slots(df_base)
    df_full = df_full.sort_values("slot_id").reset_index(drop=True)
    return df_full
