import pandas as pd
from typing import Dict, Any, List

def extract_arrival_calendar(
    data: Dict[str, Any],
    df_base_calendar: pd.DataFrame,
) -> pd.DataFrame | None:
    """
    Extract arrival-time calendar slots based on 'arrival_time_calendar'
    in the configuration JSON.

    Expected JSON structure:
    ------------------------
    data["arrival_time_calendar"] = [
        {
            "from": "MONDAY",
            "to": "FRIDAY",      # optional, defaults to 'from'
            "beginTime": "09:00:00",
            "endTime": "17:00:00"
        },
        ...
    ]

    Returns
    -------
    pd.DataFrame or None
        Columns: ["name", "type", "slots", "working_hours"]
    """

    DAY_ORDER = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY",
                 "FRIDAY", "SATURDAY", "SUNDAY"]

    def _days_between(frm: str, to: str) -> List[str]:
        """Return all days from frm → to inclusive."""
        i0, i1 = DAY_ORDER.index(frm), DAY_ORDER.index(to)
        return DAY_ORDER[i0:i1 + 1] if i0 <= i1 else DAY_ORDER[i0:] + DAY_ORDER[:i1 + 1]

    slots: List[int] = []

    for p in data.get("arrival_time_calendar", []):
        day_from = p["from"]
        day_to = p.get("to", day_from)

        for d in _days_between(day_from, day_to):
            mask = (
                (df_base_calendar["day"] == d) &
                (df_base_calendar["beginTime"] >= p["beginTime"]) &
                (df_base_calendar["endTime"] <= p["endTime"])
            )
            slots.extend(df_base_calendar.loc[mask, "slot_id"].tolist())

    # Unique + sorted slots
    slots = sorted(set(slots))

    df = pd.DataFrame([{
        "name": "ac_1",
        "type": "arrival_calendar",
        "slots": slots,
        "working_hours": len(slots),
    }])

    return df
