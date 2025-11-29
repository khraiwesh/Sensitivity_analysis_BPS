from typing import Tuple, Dict, Any
from SALib.sample import sobol
import pandas as pd
import numpy as np


def sobol_sampling(
    merged_parameters: pd.DataFrame,
    *,
    n_samples: int = 128,
    calc_second_order: bool = False,
    seed: int | None = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Build a SALib Sobol problem (with groups) and generate a Sobol
    sampling matrix for all active parameters.

    Behaviour
    ---------
    - Uses `merged_parameters["name"]` as parameter names.
    - Uses `merged_parameters["groups"]` as group labels:
        * non-NaN entries are taken as group IDs,
        * NaN entries are replaced by unique singleton IDs of the form
          "__singleton__:<param_name>" so that ungrouped parameters
          remain independent.
    - All parameters share the same bounds [0.05, 0.95].
    - Calls `SALib.sample.sobol.sample(...)` with the given options.

    Parameters
    ----------
    merged_parameters : pd.DataFrame
        Parameter index table with at least the columns:
          - "name"   : parameter identifiers (str)
          - "groups" : group labels or NaN for ungrouped parameters.
    n_samples : int, default 128
        Base Sobol sample size N. The actual number of generated rows
        follows SALib's Sobol design (e.g. (2 + calc_second_order) * N * D).
    calc_second_order : bool, default False
        If True, Sobol sampling includes the extra blocks needed to
        compute second-order Sobol indices.
    seed : int or None, default None
        Random seed passed to SALib for reproducible sampling.

    Returns
    -------
    samples : np.ndarray
        Sobol sample matrix in [0, 1], shape (M, D), where D is the number
        of parameters and M is determined by SALib from N, D and
        `calc_second_order`.
    problem : dict[str, Any]
        SALib problem dictionary with keys:
          - "num_vars" : int, number of parameters D
          - "names"    : list[str], parameter names
          - "bounds"   : list[list[float]], [0.05, 0.95] for each parameter
          - "groups"   : list[str], group ID for each parameter
    """

    # Extract parameter names
    names = merged_parameters["name"].astype(str).tolist()
    D = len(names)

    # Build SALib groups
    gcol = merged_parameters["groups"].tolist()
    groups = [
        (g if pd.notna(g) else f"__singleton__:{n}")
        for g, n in zip(gcol, names)
    ]

    # SALib problem definition
    problem = {
        "num_vars": D,
        "names": names,
        "bounds": [[0.05, 0.95]] * D,    # uniform bounds
        "groups": groups,
    }

    # Generate Sobol samples
    samples = sobol.sample(
        problem,
        N=n_samples,
        calc_second_order=calc_second_order,
        seed=seed,
    )

    return samples, problem
