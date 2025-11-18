import numpy as np
import pandas as pd
from typing import List, Dict, Any
import copy

def slots_to_periods(
    slots: List[int],
    base_calendar: pd.DataFrame,
) -> List[Dict[str, str]]:
    """
    Convert a list of slot IDs into merged continuous daily time periods.

    Consecutive slots belonging to the same day are merged whenever the
    previous slot's endTime equals the next slot's beginTime.

    Parameters
    ----------
    slots : list[int]
        List of slot IDs indicating active time slots.
    base_calendar : DataFrame
        Base calendar table with columns:
            ['slot_id', 'day', 'beginTime', 'endTime']

    Returns
    -------
    list of dict
        Each element is:
        {
            "from": <day>,
            "to": <day>,
            "beginTime": "HH:MM:SS",
            "endTime":   "HH:MM:SS"
        }
        One dictionary per merged continuous block.
    """

    if not slots:
        return []

    # Extract relevant info in slot_id order
    base = base_calendar.set_index("slot_id")[["day", "beginTime", "endTime"]]
    rows = base.loc[sorted(set(slots))].reset_index()

    merged_periods = []

    # Group rows per day (do not sort days alphabetically)
    for day, g in rows.groupby("day", sort=False):
        g = g.sort_values("beginTime", kind="mergesort")

        begins = g["beginTime"].to_numpy()
        ends   = g["endTime"].to_numpy()

        # Determine where new segments begin
        prev_end = np.roll(ends, 1)
        starts_new = np.ones(len(g), dtype=bool)
        starts_new[1:] = prev_end[1:] != begins[1:]

        start_idx = np.flatnonzero(starts_new)
        end_idx   = np.r_[start_idx[1:] - 1, len(g) - 1]

        # Build merged blocks
        for s, e in zip(start_idx, end_idx):
            merged_periods.append(
                {
                    "from": day,
                    "to": day,
                    "beginTime": begins[s],
                    "endTime": ends[e],
                }
            )

    return merged_periods


def apply_sampled_values(
    data: dict,

    # Feature toggles (default: enabled)
    is_gateway: bool = True,
    is_tasks_resources: bool = True,
    is_arrival_calendar: bool = True,
    is_resource_calendars: bool = True,
    is_arrival_distribution: bool = True,
    is_resource_numbers: bool = True,

    # Input converted DataFrames (optional)
    gateways: pd.DataFrame | None = None,
    gateways_converted: pd.DataFrame | None = None,
    tasks_resources: pd.DataFrame | None = None,
    tasks_resources_converted: pd.DataFrame | None = None,
    base_calendar: pd.DataFrame | None = None,
    arrival_calendar_converted: pd.DataFrame | None = None,
    resource_calendars: pd.DataFrame | None = None,
    resource_calendars_converted: pd.DataFrame | None = None,
    arrival_distribution_converted: pd.DataFrame | None = None,
    resource_numbers: pd.DataFrame | None = None,
    resource_numbers_converted: pd.DataFrame | None = None,

    # Which sample index to apply
    sample: int = 0,
) -> Dict[str, Any]:
    """
    Integrate sampled parameter values from all final DataFrames into the
    base simulation JSON-like config `data`.

    For the selected `sample` index, this function:
      - updates gateway probabilities,
      - overwrites task–resource distributions as fixed values,
      - rebuilds arrival_time_calendar from sampled slots,
      - rebuilds resource_calendars per resource_id from sampled slots,
      - updates resource_profiles to point to the new calendars,
      - overwrites arrival_time_distribution with a fixed value,
      - updates resource numbers in resource_profiles.

    It returns a deep-copied, fully updated configuration dict.

    Notes
    -----
    This function relies on the global boolean flags:
      is_gateway, is_tasks_resources, is_arrival_calendar,
      is_resource_calendars, is_arrival_distribution, is_resource_numbers
    and on a helper `slots_to_periods(...)` for slot → period conversion.
    """

    # deepcopy is necessary to avoid mutating the original structure
    new_data = copy.deepcopy(data)

    # ---------- 1) Gateways ----------
    if is_gateway and gateways_converted is not None and not gateways_converted.empty:
        samp_gw = gateways_converted.loc[
            gateways_converted["sample"] == sample, ["name", "probability"]
        ]
        if not samp_gw.empty and gateways is not None and not gateways.empty:
            # Map 'name' -> probability, then align on gateways rows
            prob_map = samp_gw.set_index("name")["probability"]
            # Filter gateways to only names present in this sample for less work
            gpart = gateways.loc[
                gateways["name"].isin(prob_map.index),
                ["name", "gateway_id", "path_id"],
            ].copy()
            if not gpart.empty:
                gpart["probability"] = gpart["name"].map(prob_map).astype(float)
                # Build lookup (tuple->float) from arrays (faster than iterrows/itertuples)
                gids = gpart["gateway_id"].to_numpy()
                pids = gpart["path_id"].to_numpy()
                vals = gpart["probability"].to_numpy()
                gw_lookup = {(gids[i], pids[i]): vals[i] for i in range(len(gpart))}

                # Update JSON
                for gw in new_data.get("gateway_branching_probabilities", []):
                    gid = gw.get("gateway_id")
                    probs = gw.get("probabilities", ())
                    for p in probs:
                        k = (gid, p.get("path_id"))
                        v = gw_lookup.get(k)
                        if v is not None:
                            p["value"] = v


    # ---------- 2) Task–resources ----------
    if (
        is_tasks_resources
        and tasks_resources_converted is not None
        and not tasks_resources_converted.empty
    ):
        samp_tr = tasks_resources_converted.loc[
            tasks_resources_converted["sample"] == sample, ["name", "value"]
        ]
        if (
            not samp_tr.empty
            and tasks_resources is not None
            and not tasks_resources.empty
        ):
            val_map = samp_tr.set_index("name")["value"]
            # Filter only names we have for this sample
            tpart = tasks_resources.loc[
                tasks_resources["name"].isin(val_map.index),
                ["name", "task_id", "resource_id"],
            ].copy()
            if not tpart.empty:
                tpart["task_id"] = tpart["task_id"].astype(str)
                tpart["resource_id"] = tpart["resource_id"].astype(str)
                tpart["value"] = tpart["name"].map(val_map).astype(float)

                tids = tpart["task_id"].to_numpy()
                rids = tpart["resource_id"].to_numpy()
                vals = tpart["value"].to_numpy()
                tr_lookup = {(tids[i], rids[i]): vals[i] for i in range(len(tpart))}

                for tr in new_data.get("task_resource_distribution", []):
                    tid = str(tr.get("task_id"))
                    for res in tr.get("resources", ()):
                        rid = str(res.get("resource_id"))
                        v = tr_lookup.get((tid, rid))
                        if v is not None:
                            res["distribution_name"] = "fix"
                            res["distribution_params"] = [{"value": float(v)}]

    # ---------- 3) Arrival calendar (slots -> merged periods) ----------
    if (
        is_arrival_calendar
        and base_calendar is not None
        and not base_calendar.empty
        and arrival_calendar_converted is not None
        and not arrival_calendar_converted.empty
    ):
        samp_arr = arrival_calendar_converted.loc[
            arrival_calendar_converted["sample"] == sample
        ]
        if not samp_arr.empty and "slots" in samp_arr.columns:
            slots_series = samp_arr["slots"]
            slots_union = set()
            for s in slots_series:
                if isinstance(s, (list, tuple, set, np.ndarray)):
                    slots_union.update(map(int, s))
            periods = slots_to_periods(sorted(slots_union), base_calendar)
            new_data["arrival_time_calendar"] = periods

    # ---------- 4) Resource calendars (per resource_id, slots -> merged periods) ----------
    if (
        is_resource_calendars
        and resource_calendars is not None
        and not resource_calendars.empty
        and base_calendar is not None
        and not base_calendar.empty
        and resource_calendars_converted is not None
        and not resource_calendars_converted.empty
    ):
        samp_rc = resource_calendars_converted.loc[
            resource_calendars_converted["sample"] == sample, ["name", "slots"]
        ]
        if not samp_rc.empty:
            # Map name -> resource_id (faster than merge)
            name_to_res = resource_calendars.set_index("name")["resource_id"]
            rc = samp_rc.copy()
            rc["resource_id"] = rc["name"].map(name_to_res)
            rc = rc.dropna(subset=["resource_id"])

            # Union slots per resource_id
            slot_sets: Dict[str, set[int]] = {}
            for rid, s in zip(
                rc["resource_id"].astype(str).to_numpy(), rc["slots"].to_numpy()
            ):
                if isinstance(s, (list, tuple, set, np.ndarray)):
                    dset = slot_sets.get(rid)
                    if dset is None:
                        dset = set()
                        slot_sets[rid] = dset
                    dset.update(map(int, s))

            # Memoize identical slot-tuples to avoid recomputing periods
            periods_cache: Dict[tuple[int, ...], list[dict]] = {}
            resource_cals = []
            for rid, sset in slot_sets.items():
                slots_sorted = tuple(sorted(sset))
                periods = periods_cache.get(slots_sorted)
                if periods is None:
                    periods = slots_to_periods(list(slots_sorted), base_calendar)
                    periods_cache[slots_sorted] = periods
                cal_name = f"{rid}_profile_calendar"
                resource_cals.append(
                    {"id": cal_name, "name": cal_name, "time_periods": periods}
                )

            new_data["resource_calendars"] = resource_cals

    # ---------- 5) Resource profiles: set calendar = "<id>_profile_calendar" ----------
    if is_resource_calendars or is_resource_numbers:
        rprofiles = new_data.get("resource_profiles")
        if is_resource_calendars and isinstance(rprofiles, list):
            for prof in rprofiles:
                rlist = prof.get("resource_list", [])
                for res in rlist:
                    rid = str(res.get("id", "")).strip()
                    if rid:
                        res["calendar"] = f"{rid}_profile_calendar"

    # ---------- 6) Arrival distribution: set to FIX from sampled value ----------
    if (
        is_arrival_distribution
        and arrival_distribution_converted is not None
        and not arrival_distribution_converted.empty
    ):
        samp_ad_vals = arrival_distribution_converted.loc[
            arrival_distribution_converted["sample"] == sample, "value"
        ]
        if not samp_ad_vals.empty:
            v = float(samp_ad_vals.iloc[0])
            new_data["arrival_time_distribution"] = {
                "distribution_name": "fix",
                "distribution_params": [{"value": v}],
            }

    # ---------- 7) Resource numbers: update amounts in resource_profiles ----------
    if (
        is_resource_numbers
        and resource_numbers_converted is not None
        and not resource_numbers_converted.empty
        and resource_numbers is not None
        and not resource_numbers.empty
    ):
        rprofiles = new_data.get("resource_profiles")
        if isinstance(rprofiles, list):
            samp_rn = resource_numbers_converted.loc[
                resource_numbers_converted["sample"] == sample, ["name", "value"]
            ]
            if not samp_rn.empty:
                name_to_value = samp_rn.set_index("name")["value"]
                name_to_resid = resource_numbers.set_index("name")["resource_id"]

                # Build resource_id -> amount lookup
                common_names = name_to_value.index.intersection(name_to_resid.index)
                if len(common_names) > 0:
                    resid = name_to_resid.loc[common_names].astype(str).to_numpy()
                    vals = name_to_value.loc[common_names].to_numpy(dtype=float)
                    rn_lookup = {
                        resid[i]: int(round(vals[i])) for i in range(len(resid))
                    }

                    for prof in rprofiles:
                        rlist = prof.get("resource_list", [])
                        for res in rlist:
                            rid = str(res.get("id", "")).strip()
                            if rid in rn_lookup:
                                res["amount"] = rn_lookup[rid]
                        # Enforce id/name = "{resource_id}_profile" if exactly one resource present
                        if len(rlist) == 1:
                            rid_single = str(rlist[0].get("id", "")).strip()
                            if rid_single:
                                prof_id = f"{rid_single}_profile"
                                prof["id"] = prof_id
                                prof["name"] = prof_id

    return new_data
