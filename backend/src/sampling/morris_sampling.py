import pandas as pd
import numpy as np
from typing import Tuple, Dict, Any
from SALib.sample import morris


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
    Generate Morris sampling trajectories for all parameters while preserving
    gateway-based grouping. Ungrouped parameters receive unique singleton IDs.

    Parameters
    ----------
    merged_parameters : pd.DataFrame
        Must contain columns ["name", "groups"].
    n_trajectories : int
        Base number of Morris trajectories (N in SALib).
    num_levels : int
        Grid levels (must be even, e.g. 4, 6, 8).
    optimal_trajectories : int | None
        If given, SALib will select this many "optimal" trajectories.
    local_optimization : bool
        Whether to use SALib's local optimization.
    seed : int | None
        Random seed for reproducibility.

    Returns
    -------
    samples : np.ndarray
        Sample matrix shaped per SALib:
        ((G or D) + 1) * T rows by D columns,
        where D = #parameters, G = #groups (if used),
        T = N or optimal_trajectories.
    problem : dict
        SALib problem dict, with bounds in [0.05, 0.95] and groups preserved.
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
