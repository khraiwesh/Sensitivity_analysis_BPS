from typing import Tuple, Dict, Any
from SALib.sample import morris
import pandas as pd
import numpy as np


def morris_sampling(
    merged_parameters: pd.DataFrame,
    *,
    n_trajectories: int = 20,
    num_levels: int = 6,
    optimal_trajectories: int | None = None,
    local_optimization: bool = False,
    seed: int | None = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Build a SALib Morris problem definition (with groups) and draw a
    Morris sampling matrix for all active parameters.

    Behaviour
    ---------
    - Uses `merged_parameters["name"]` as parameter names.
    - Uses `merged_parameters["groups"]` as Morris groups:
        * non-NaN entries are used as group IDs directly,
        * NaN entries are replaced by unique singleton IDs of the form
          "__singleton__:<param_name>" so that ungrouped parameters remain
          independent.
    - All parameters share the same bounds [0.05, 0.95].
    - Calls `SALib.sample.morris.sample(...)` with the given options.

    Parameters
    ----------
    merged_parameters : pd.DataFrame
        Parameter index table with at least the columns:
          - "name"   : parameter identifiers (str)
          - "groups" : group labels or NaN for ungrouped parameters.
    n_trajectories : int, default 20
        Base number of Morris trajectories N to generate.
    num_levels : int, default 6
        Number of grid levels for each parameter (must be even, e.g. 4, 6, 8).
    optimal_trajectories : int or None, default None
        If not None, SALib selects this many trajectories from the generated
        set using its "optimal trajectories" heuristic.
    local_optimization : bool, default False
        If True, enables SALib's local optimization for the trajectory
        selection step.
    seed : int or None, default None
        Random seed passed to SALib for reproducibility.

    Returns
    -------
    samples : np.ndarray
        Morris sample matrix of shape:
          ((G or D) + 1) * T  by  D
        where:
          - D is the total number of parameters,
          - G is the number of distinct groups (if groups are used),
          - T is the effective number of trajectories
            (N or `optimal_trajectories` if provided).
    problem : dict
        SALib problem dictionary with keys:
          - "num_vars" : int, number of parameters D
          - "names"    : list[str], parameter names
          - "bounds"   : list[list[float]], [0.05, 0.95] for each parameter
          - "groups"   : list[str], group ID for each parameter
    """
    if num_levels % 2 != 0:
        raise ValueError("num_levels must be even (e.g., 4, 6, 8).")

    names = merged_parameters["name"].astype(str).tolist()
    # Preserve grouping; create singleton group IDs for NaN entries
    gcol = merged_parameters["groups"]
    groups = [
        (g if pd.notna(g) else f"__singleton__:{n}")
        for g, n in zip(gcol.tolist(), names)
    ]

    problem: Dict[str, Any] = {
        "num_vars": len(names),
        "names": names,
        "bounds": [[0.05, 0.95]] * len(names),
        "groups": groups,
    }

    samples = morris.sample(
        problem,
        N=n_trajectories,
        num_levels=num_levels,
        optimal_trajectories=optimal_trajectories,
        local_optimization=local_optimization,
        seed=seed,
    )

    return samples, problem
