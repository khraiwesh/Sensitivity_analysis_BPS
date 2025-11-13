import numpy as np
import pandas as pd
from typing import Dict, Set, List


# --------------------------------
# 1) Neighbor map: base_calendar -> {slot_id: set(neighbor_slots)}
# --------------------------------
def build_neighbor_map(base_calendar: pd.DataFrame) -> Dict[int, Set[int]]:
    """
    Build a neighbor map from the base calendar.

    Parameters
    ----------
    base_calendar : pd.DataFrame
        Must have columns: 'slot_id', 'neighboring_slots' (list-like).

    Returns
    -------
    dict[int, set[int]]
        Mapping slot_id -> set of neighboring slot_ids.
    """
    nbr_map: Dict[int, Set[int]] = {}
    for r in base_calendar.itertuples(index=False):
        sid = int(r.slot_id)
        nbrs = set(int(x) for x in getattr(r, "neighboring_slots", []) or [])
        nbr_map[sid] = nbrs
    return nbr_map


# --------------------------------
# 2) 24-check peeling logi
# --------------------------------
def _peel_categories_24(
    slots: List[int],
    nbr_map: Dict[int, Set[int]],
    seed: int | None = None,
) -> List[List[int]]:
    """
    Performs a 24-phase graph peeling process that iteratively removes
    all degree-0 nodes (Z₁–Z₁₂) and degree-1 nodes (C₁–C₁₂) from the subgraph
    induced by `slots` using the neighbor map `nbr_map`.

    Parameters
    ----------
    slots : list[int]
        Node IDs (slot_ids) included in the induced subgraph.
    nbr_map : dict[int, set[int]]
        Global neighbor map slot_id -> neighbors.
    seed : int | None
        If given, makes the shuffling of nodes reproducible.

    Returns
    -------
    list[list[int]]
        A list of 24 lists [Z1, C1, ..., Z12, C12] capturing which nodes
        were peeled at each stage. Node order within each group is randomized
        (if `seed` is set). Nodes remaining in the 2-core are not included.
    """
    rng = np.random.default_rng(seed)
    S = set(int(x) for x in (slots or []))
    if not S:
        return [[] for _ in range(2 * 12)]

    # Induced adjacency/degree over S
    adj = {v: (nbr_map.get(v, set()) & S) for v in S}
    deg = {v: len(adj[v]) for v in S}

    cats: List[List[int]] = [[] for _ in range(2 * 12)]

    for r in range(1, 12 + 1):
        z_idx = 2 * (r - 1)  # Z_r
        c_idx = z_idx + 1    # C_r

        # --- Z_r: sweep ALL current degree-0 nodes
        z_nodes = [v for v in S if deg[v] == 0]
        if z_nodes:
            rng.shuffle(z_nodes)
            cats[z_idx].extend(z_nodes)
            # removing deg-0 nodes does NOT change any neighbor's degree
            for v in z_nodes:
                S.discard(v)

        # --- C_r: sweep ALL current degree-1 nodes
        c_nodes = [v for v in S if deg[v] == 1]
        if c_nodes:
            rng.shuffle(c_nodes)
            cats[c_idx].extend(c_nodes)
            for v in c_nodes:
                S.discard(v)
                # unlink v from its neighbors still in S and decrement their degrees
                for u in list(adj[v]):
                    if u in S:
                        adj[u].discard(v)
                        deg[u] -= 1

        # Early stop if neither sweep removed anything
        if not z_nodes and not c_nodes:
            break

    return cats


# --------------------------------
# 3) Compute peeling order for a given slot set
# --------------------------------
def compute_peel_order_for_slots(
    slots: List[int],
    nbr_map: Dict[int, Set[int]],
    seed: int | None = None,
) -> List[int]:
    """
    Runs the 24-step peeling process (12 rounds of Zr–Cr) on the given subgraph
    and returns a single flattened list of nodes in the exact removal order:
    Z1, C1, Z2, C2, ..., Z12, C12.

    Nodes remaining in the 2-core are excluded.

    Parameters
    ----------
    slots : list[int]
        Slot IDs to include in the induced subgraph.
    nbr_map : dict[int, set[int]]
        Neighbor map slot_id -> neighbors.
    seed : int | None
        Random seed for reproducible order.

    Returns
    -------
    list[int]
        Flattened peel order of all peeled nodes.
    """
    cats = _peel_categories_24(slots, nbr_map, seed=seed)
    out: List[int] = []
    for group in cats:
        out.extend(group)
    return out


# --------------------------------
# 4) Arrival calendar integration
# --------------------------------
def compute_peel_order_arrival_calendar(
    base_calendar: pd.DataFrame,
    arrival_calendar: pd.DataFrame,
    seed: int | None = None,
) -> pd.DataFrame:
    """
    Build neighbor map from base_calendar and compute peel_order
    for each arrival calendar row in arrival_calendar (24-check logic).

    Adds a new column 'peel_order' to arrival_calendar and returns it.

    Assumptions
    -----------
    - base_calendar has at least: 'slot_id', 'neighboring_slots'.
    - arrival_calendar has a column 'slots' (list of slot_ids).
    - Only runs if is_arrival_calendar or is_resource_calendars is True.

    Parameters
    ----------
    base_calendar : pd.DataFrame
    arrival_calendar : pd.DataFrame
    seed : int | None

    Returns
    -------
    pd.DataFrame
        arrival_calendar with an added 'peel_order' column.
    """
    
    # 4) Build neighbor map once
    nbr_map = build_neighbor_map(base_calendar)

    # 5) Compute peel_order per arrival calendar row
    arrival_calendar = arrival_calendar.copy()
    arrival_calendar["peel_order"] = arrival_calendar["slots"].apply(
        lambda s: compute_peel_order_for_slots(s, nbr_map, seed=seed)
    )

    return arrival_calendar
