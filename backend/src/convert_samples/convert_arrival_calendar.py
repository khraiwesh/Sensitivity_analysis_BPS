import numpy as np
import pandas as pd
from decimal import Decimal, ROUND_HALF_UP
from typing import Tuple, Sequence

def convert_arrival_calendar(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    arrival_calendar: pd.DataFrame,
) -> pd.DataFrame:
    """
    Convert arrival calendar parameters from uniform samples into
    integer working-hour values and corresponding slot allocations,
    and return them in long-format.

    Parameters
    ----------
    samples : ndarray
        Global Sobol/Morris sample matrix (M x D).
    merged_parameters : DataFrame
        Full parameter table (df_parameters) with at least ['name', 'type'].
    arrival_calendar : DataFrame
        Arrival calendar table (df_arrival_calendar) with at least
        ['name', 'peel_order', 'working_hours'].
    validate : bool, optional
        If True, clips uniforms into (0, 1) where needed.

    Returns
    -------
    DataFrame
        Long-format table with columns:
        ['name', 'sample', 'value', 'slots'],
        where 'value' is the working hours and 'slots' are the selected
        time slots according to peel_order.
    """

    # ---- Step 1: map uniform samples to number of hours
    ac_samples_inverse, ac_names = uniforms_to_hours_arrival_calendar(
        samples=samples,
        merged_parameters=merged_parameters,
        arrival_calendar=arrival_calendar,
    )

    # ---- Step 2: build long-format DataFrame for downstream analysis/export.
    arrival_calendar_converted = build_arrival_calendar_converted_df(
        ac_samples_inverse=ac_samples_inverse,
        ac_names=ac_names,
        arrival_calendar=arrival_calendar,
    )

    return arrival_calendar_converted


def _round_half_up(x: np.ndarray) -> np.ndarray:
    """
    Vectorized 'round half up' to nearest integer.
    """
    vfunc = np.vectorize(
        lambda v: int(Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    )
    return vfunc(x)


def uniforms_to_hours_arrival_calendar(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    arrival_calendar: pd.DataFrame,
    validate: bool = True,
) -> Tuple[np.ndarray, Sequence[str]]:
    """
    Convert uniform samples for arrival calendars into scaled working-hour values.

    For each arrival_calendar parameter:
      - Extract uniform samples from samples.
      - Optionally clip into (0,1) for numerical safety.
      - Rescale per-parameter uniforms into percentages in [5%, 100%].
      - Multiply by base working hours from arrival_calendar['working_hours'].
      - Round results with half-up rounding to integer hours.

    Parameters
    ----------
    samples : ndarray
        Global sample matrix (M x D).
    merged_parameters : DataFrame
        Parameter table with at least ['name', 'type'].
    arrival_calendar : DataFrame
        Arrival calendar table with at least:
        ['name', 'slots', 'working_hours'].
    validate : bool, optional
        If True, clip ac_samples into (0,1) if needed.

    Variables 
    -----------
    ac_pct : ndarray
        (M x D_ac) percentages in [0.05, 1.0].
    ac_samples : ndarray
        (M x D_ac) raw arrival uniforms.

    Returns
    -------
    ac_names : list of str
        Names aligned with arrival-calendar columns.
    ac_samples_inverse : ndarray
        (M x D_ac) integer working hours after scaling and rounding.
    """

    # Pick arrival_calendar columns
    is_ac = (merged_parameters["type"].astype(str) == "arrival_calendar").to_numpy()
    ac_col_idx = np.flatnonzero(is_ac)
    ac_names = merged_parameters.loc[ac_col_idx, "name"].astype(str).tolist()

    # Slice uniforms
    ac_samples = samples[:, ac_col_idx]

    # Optional safety: clip into (0,1)
    if validate and not (np.all(ac_samples > 0.0) and np.all(ac_samples < 1.0)):
        eps = np.finfo(float).eps
        ac_samples = np.clip(ac_samples, eps, 1.0 - eps)

    # Lookup base working_hours per arrival calendar name
    lut = arrival_calendar.set_index("name")["working_hours"]
    base_hours = np.array(
        [lut.loc[n] if n in lut.index else 0 for n in ac_names],
        dtype=float,
    )

    # Column-wise min/max to map into [0.05, 1.0]
    umin = ac_samples.min(axis=0, keepdims=True)
    umax = ac_samples.max(axis=0, keepdims=True)
    denom = np.where(umax > umin, umax - umin, 1.0)          # avoid div0
    ac_pct = 0.05 + 0.95 * (ac_samples - umin) / denom             # (M x D_ac)
    ac_pct = np.where((umax > umin), ac_pct, 1.0)            # if flat column -> 100%

    # scale by base ac_hours and round; enforce minimum 1
    ac_hours = ac_pct * base_hours[np.newaxis, :]               # (M x D_ac)
    ac_samples_inverse = _round_half_up(ac_hours).astype(int)
    ac_samples_inverse = np.maximum(ac_samples_inverse, 1)

    return ac_samples_inverse, ac_names


def build_arrival_calendar_converted_df(
    ac_samples_inverse: np.ndarray,
    ac_names: Sequence[str],
    arrival_calendar: pd.DataFrame,
) -> pd.DataFrame:
    """
    Build a long-format DataFrame for arrival calendars.

    Parameters
    ----------
    ac_samples_inverse : ndarray
        Array of shape (n_samples, n_calendars) with integer working hours
        per sample and arrival calendar.
    ac_names : sequence of str
        Arrival calendar names aligned with the columns of ac_samples_inverse.
    arrival_calendar : DataFrame
        Original arrival calendar table with at least:
        ['name', 'peel_order', 'working_hours'].

    Returns
    -------
    DataFrame
        Long-form DataFrame with columns:
        ['name', 'sample', 'value', 'slots'].
    """
    n_samples, n_cals = ac_samples_inverse.shape
    ac_names = np.asarray(ac_names)
    if ac_names.size != n_cals:
        raise ValueError("ac_samples_inverse columns do not match ac_names length.")

    # Base long-form table: one row per (sample, calendar)
    arrival_calendar_converted = pd.DataFrame(
        {
            "name": np.tile(ac_names, n_samples),
            "sample": np.repeat(np.arange(n_samples), n_cals),
            "value": ac_samples_inverse.ravel().astype(int),
        }
    )[["name", "sample", "value"]]

    # Lookups from original arrival_calendar
    ac_peel_lut = (
        arrival_calendar
        .set_index("name")[["peel_order", "working_hours"]]
        .to_dict(orient="index")
    )

    # Prepare slots column
    arrival_calendar_converted["slots"] = [[] for _ in range(len(arrival_calendar_converted))]

    for i, row in arrival_calendar_converted.iterrows():
        name = row["name"]
        target_hours = int(row["value"])

        info = ac_peel_lut.get(name, {"peel_order": [], "working_hours": 0})
        peel_order = list(map(int, info.get("peel_order", []) or []))

        if target_hours <= 0 or not peel_order:
            chosen = []
        else:
            # take the last `target_hours` items
            chosen = peel_order[-target_hours:]

        # Note: current implementation sorts the chosen slots
        arrival_calendar_converted.at[i, "slots"] = sorted(chosen)

    return arrival_calendar_converted
