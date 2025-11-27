from typing import List, Dict
import pandas as pd


def build_base_calendar() -> pd.DataFrame:
    """
    Build a base calendar covering Monday–Sunday, 00:00–24:00 in 1-hour slots.
    For the final slot (23:00), endTime becomes "23:59:59.999000".

    Returns
    -------
    pd.DataFrame
        Columns: ["slot_id", "day", "beginTime", "endTime"]
    """
    day_order: List[str] = [
        "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY",
        "FRIDAY", "SATURDAY", "SUNDAY"
    ]

    base_calendar: List[Dict] = []
    slot_id = 1

    for day in day_order:
        for hour in range(0, 24):  # 00:00 to 23:00
            begin_time = f"{hour:02}:00:00"

            if hour == 23:
                end_time = "23:59:59.999000"
            else:
                end_time = f"{hour + 1:02}:00:00"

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
    Given a base calendar, add neighboring slot IDs within the same day.

    Adds a column:
        - "neighboring_slots": list[int] of previous/next slot_id in that day.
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


def build_calendar_with_neighbors() -> pd.DataFrame:
    """
    Build the base calendar (Mon–Sun, 06:00–22:00) and add neighboring slots.

    Returns
    -------
    pd.DataFrame
        Columns: ["slot_id", "day", "beginTime", "endTime", "neighboring_slots"]
    """
    df_base = build_base_calendar()
    df_full = add_neighboring_slots(df_base)
    df_full = df_full.sort_values("slot_id").reset_index(drop=True)
    return df_full
