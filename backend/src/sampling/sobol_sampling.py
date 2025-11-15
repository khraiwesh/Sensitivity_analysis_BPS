import pandas as pd
from typing import Tuple, Dict, Any
from SALib.sample import sobol
import numpy as np

def sobol_sampling(
    merged_parameters: pd.DataFrame,
    *,
    n_samples: int = 128,
    calc_second_order: bool = False,
    seed: int | None = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Generate Sobol samples while preserving gateway-based grouping.

    Parameters
    ----------
    merged_parameters : pd.DataFrame
        Must contain columns ["name", "groups"].
    n_samples : int
        Base SALib sample size (N). Total samples depend on SALib expansion.
    calc_second_order : bool
        Whether to compute second-order Sobol indices.
    seed : int | None
        Seed for reproducible sampling.

    Returns
    -------
    samples : np.ndarray
        Sobol samples in [0,1], shape (M, D).
    problem : dict
        SALib-style problem dictionary.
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
