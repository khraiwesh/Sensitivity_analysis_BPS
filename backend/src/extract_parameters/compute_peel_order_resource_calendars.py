import pandas as pd
from typing import List, Set, Dict
from .compute_peel_order_arrival_calendar import _peel_categories_24, build_neighbor_map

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

