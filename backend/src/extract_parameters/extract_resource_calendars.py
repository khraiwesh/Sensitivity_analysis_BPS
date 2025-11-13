from typing import Dict, Any, List
import pandas as pd


DAY_ORDER = ["MONDAY", "TUESDAY", "WEDNESDAY",
             "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def extract_resource_calendars(
    data: Dict[str, Any],
    df_base_calendar: pd.DataFrame,
) -> pd.DataFrame | None:
    """
    Extract resource calendar assignments and expand them to slot IDs.

    Expected structure
    ------------------
    data["resource_profiles"] = [
        {
            "resource_list": [
                {"id": str, "calendar": str},
                ...
            ],
            ...
        },
        ...
    ]

    data["resource_calendars"] = [
        {
            "name": str,
            "time_periods": [
                {
                    "from": "MONDAY",
                    "to": "MONDAY",
                    "beginTime": "09:00:00",
                    "endTime": "17:00:00",
                },
                ...
            ]
        },
        ...
    ]

    Returns
    -------
    pd.DataFrame or None
        Columns:
        ["name", "type", "resource_id", "assigned_calendar",
         "slots", "working_hours"]
    """

    rows: List[Dict[str, Any]] = []
    resource_counter = 1

    # --- Build base table of resources -> assigned calendar name ---
    for profile in data.get("resource_profiles", []):
        for resource in profile.get("resource_list", []):
            rows.append({
                "name": f"rc_{resource_counter}",  # rc_1, rc_2, ...
                "type": "resource_calendar",
                "resource_id": resource.get("id"),
                "assigned_calendar": resource.get("calendar"),
            })
            resource_counter += 1

    df = pd.DataFrame(rows)

    if df.empty:
        return df

    # --- Build calendar_name -> slot_ids map from df_base_calendar ---
    calendar_slots_map: Dict[str, List[int]] = {}

    for cal in data.get("resource_calendars", []):
        slots: List[int] = []

        for p in cal.get("time_periods", []):
            frm = p["from"]
            to = p.get("to", frm)

            i0, i1 = DAY_ORDER.index(frm), DAY_ORDER.index(to)
            days = DAY_ORDER[i0:i1 + 1] if i0 <= i1 else DAY_ORDER[i0:] + DAY_ORDER[:i1 + 1]

            for d in days:
                mask = (
                    (df_base_calendar["day"].eq(d)) &
                    (df_base_calendar["beginTime"].ge(p["beginTime"])) &
                    (df_base_calendar["endTime"].le(p["endTime"]))
                )
                slots.extend(df_base_calendar.loc[mask, "slot_id"].tolist())

        calendar_slots_map[cal["name"]] = sorted(set(slots))

    # Map slot lists + compute working hours
    df["slots"] = df["assigned_calendar"].map(
        lambda n: calendar_slots_map.get(n, [])
    )
    df["working_hours"] = df["slots"].str.len()

    return df
