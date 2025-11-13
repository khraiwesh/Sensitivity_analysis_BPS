from typing import Dict, Any, List, Set
import pandas as pd
from .extract_arrival_calendar import _peel_categories_24, build_neighbor_map


DAY_ORDER = ["MONDAY", "TUESDAY", "WEDNESDAY",
             "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def extract_resource_calendars(
    data: Dict[str, Any],
    arrival_calendar: pd.DataFrame,
    base_calendar: pd.DataFrame,
    seed: int | None = None,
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

    # --- Build calendar_name -> slot_ids map from base_calendar ---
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
                    (base_calendar["day"].eq(d)) &
                    (base_calendar["beginTime"].ge(p["beginTime"])) &
                    (base_calendar["endTime"].le(p["endTime"]))
                )
                slots.extend(base_calendar.loc[mask, "slot_id"].tolist())

        calendar_slots_map[cal["name"]] = sorted(set(slots))

    # Map slot lists + compute working hours
    df["slots"] = df["assigned_calendar"].map(
        lambda n: calendar_slots_map.get(n, [])
    )
    df["working_hours"] = df["slots"].str.len()

    df = compute_peel_order_resource_calendars(
            resource_calendars=df,
            arrival_calendar=arrival_calendar,
            base_calendar=base_calendar,
            seed=seed,
        )

    return df


def _concat_groups(groups: List[List[int]]) -> List[int]:
    """
    Flatten a list of lists into a single list.
    Example: [[1,2], [3], []] -> [1,2,3]
    """
    out: List[int] = []
    for g in groups:
        out.extend(g)
    return out

def make_resource_peel_order(
    slots_row: List[int],
    arrival_slots: Set[int],
    arrival_peel_order: List[int],
    arrival_peel_set: Set[int],
    nbr_map: Dict[int, Set[int]],
    seed: int | None = None,
) -> List[int]:
    """
    # Builds the final peel order for each resource calendar by:
    # (1) splitting its slots into non-overlapping vs overlapping with arrival slots,
    # (2) applying 24-step peeling to non-overlapping slots,
    # (3) preserving the exact arrival peel order for overlapping slots,
    # (4) appending any overlap nodes missing from the arrival order.
    # The final sequence is: non-overlap (Z1–C12) → overlap (arrival order).

    Parameters
    ----------
    slots_row : List[int]
        Slot ids assigned to this resource.
    arrival_slots : Set[int]
        All slots from the arrival calendar.
    arrival_peel_order : List[int]
        Full peel order of the arrival calendar (Z1,C1,...Z12,C12).
    arrival_peel_set : Set[int]
        Fast lookup version of peel order.
    seed : int | None
        Optional deterministic randomness.

    Returns
    -------
    List[int]
        Final peel order for this resource's slots.
    """

    # Convert input safely
    s = set(int(x) for x in (slots_row or []))

    # ------------------------------------------------
    # 1) SPLIT SLOTS INTO: non-overlap, overlap
    # ------------------------------------------------
    non_overlap = sorted(s - arrival_slots)
    overlap = s & arrival_slots

    # ------------------------------------------------
    # 2) NON-OVERLAP: apply full 24-step peeling
    # ------------------------------------------------
    cats_non = _peel_categories_24(non_overlap, nbr_map, seed=seed)
    non_overlap_order = _concat_groups(cats_non)

    # ------------------------------------------------
    # 3) OVERLAP: follow arrival's peel order
    # ------------------------------------------------
    overlap_order = [x for x in arrival_peel_order if x in overlap]

    # Add any overlapping nodes that were never peeled in arrival calendar
    # (typically 2-core nodes)
    missing_overlap = [x for x in overlap if x not in arrival_peel_set]
    if missing_overlap:
        overlap_order.extend(sorted(missing_overlap))

    # ------------------------------------------------
    # 4) STITCH FINAL ORDER
    # ------------------------------------------------
    return non_overlap_order + overlap_order


def compute_peel_order_resource_calendars(
    resource_calendars: pd.DataFrame,
    arrival_calendar: pd.DataFrame,
    base_calendar: pd.DataFrame,
    seed: int | None = None,
) -> pd.DataFrame:
    """
    Compute peel_order for all resource calendars by merging:
    - independent 24-check peeling for NON-overlapping slots
    - arrival-calendar peel order for overlapping slots

    Adds a new column 'peel_order' to resource_calendars.

    Parameters
    ----------
    resource_calendars : pd.DataFrame
        Must contain column 'slots' (list of slot_ids).
    arrival_calendar : pd.DataFrame
        Must contain columns: ['slots', 'peel_order'] (arrival calendar).
    base_calendar : pd.DataFrame
        Must contain 'slot_id' and 'neighboring_slots'.
    seed : int | None
        Optional deterministic peels.

    Returns
    -------
    pd.DataFrame
        resource_calendars with a new column 'peel_order'.
    """

    # --- Build neighbor map ---
    nbr_map = build_neighbor_map(base_calendar)

    # --- Extract arrival calendar information ---
    arrival_slots = set(int(x) for x in arrival_calendar.iloc[0]["slots"])
    arrival_peel_order = list(arrival_calendar.iloc[0]["peel_order"])
    arrival_peel_set = set(arrival_peel_order)

    # --- Copy to avoid mutating user dataframe ---
    df = resource_calendars.copy()

    # --- Compute peel order row-by-row ---
    df["peel_order"] = df["slots"].apply(
        lambda sl: make_resource_peel_order(
            slots_row=sl,
            arrival_slots=arrival_slots,
            arrival_peel_order=arrival_peel_order,
            arrival_peel_set=arrival_peel_set,
            nbr_map=nbr_map,
            seed=seed,
        )
    )

    return df
