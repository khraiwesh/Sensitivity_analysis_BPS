import numpy as np
import pandas as pd
from typing import Tuple, Sequence

def convert_resource_numbers(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
) -> pd.DataFrame:
    """
    Convert resource-number parameters from uniform samples into integer
    resource counts and return a long-format DataFrame with one row per
    (sample, parameter).

    Parameters
    ----------
    samples : ndarray
        Global Sobol/Morris sample matrix of shape (M, D).
    merged_parameters : DataFrame
        Full parameter table containing at least:
            ['name', 'type']
        Used to locate which columns correspond to 'resource_number'.

    Returns
    -------
    DataFrame
        Long-format table with columns:
            ['name', 'sample', 'value']
        containing the final integer resource counts per sample.
    """
    
    # ---- Step 1: convert uniform samples to integer resource counts
    rn_samples_inverse, rn_names = uniforms_to_resource_numbers(
        samples=samples,
        merged_parameters=merged_parameters,
    )

    # ---- Step 2: build long-format DataFrame for downstream analysis/export
    resource_numbers_converted = build_resource_numbers_converted_df(
        rn_samples_inverse=rn_samples_inverse,
        rn_names=rn_names
    )

    return resource_numbers_converted


def uniforms_to_resource_numbers(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    *,
    validate: bool = True,
    min_val: int = 1,
    max_val: int = 20,
) -> Tuple[np.ndarray, Sequence[str], np.ndarray, np.ndarray]:
    """
    Convert uniform samples for resource-number parameters into integer counts.

    Steps:
      1. Extract columns whose type == 'resource_number'.
      2. (Optional) Clip uniforms into (0,1).
      3. Column-wise normalize uniforms to [0,1].
      4. Linearly map normalized values to [min_val, max_val].
      5. Ceil-round to ensure whole units; clip to the allowed range.

    Parameters
    ----------
    samples : ndarray
        Global uniform sample matrix (M x D).
    merged_parameters : DataFrame
        Parameter table with ['name','type'] to locate resource_number columns.
    validate : bool, optional
        If True, clamp uniforms into (0,1).
    min_val : int, optional
        Minimum allowed resource count (default 1).
    max_val : int, optional
        Maximum allowed resource count (default 20).

    Variables
    -------
    rn_samples : ndarray
        (M x D_rn) raw sliced uniforms for resource numbers.
    rn_pct : ndarray
        (M x D_rn) normalized fractions in [0,1].

    Returns
    -------
    rn_names : list[str]
        Names aligned with the columns of rn_samples.
    rn_samples_inverse : ndarray
        (M x D_rn) integer resource counts after ceil-rounding.
    """

    # --- 1) find resource_number columns ---
    is_rn = (merged_parameters["type"].astype(str) == "resource_number").to_numpy()
    rn_col_idx = np.flatnonzero(is_rn)
    rn_names = merged_parameters.loc[rn_col_idx, "name"].astype(str).tolist()

    # --- 2) slice sample matrix ---
    rn_samples = samples[:, rn_col_idx]

    # --- 3) validate / clip to (0,1) ---
    if validate and not (np.all(rn_samples > 0.0) and np.all(rn_samples < 1.0)):
        eps = np.finfo(float).eps
        rn_samples = np.clip(rn_samples, eps, 1.0 - eps)

    # --- 4) normalize per column to [0,1] ---
    umin = rn_samples.min(axis=0, keepdims=True)
    umax = rn_samples.max(axis=0, keepdims=True)
    denom = np.where(umax > umin, umax - umin, 1.0)

    rn_pct = (rn_samples - umin) / denom
    rn_pct = np.where((umax > umin), rn_pct, 1.0)  # flat-column fallback

    # --- 5) map to resource counts & ceil round ---
    span = float(max_val - min_val)
    mapped = min_val + span * rn_pct        # float, in [min_val, max_val]
    rn_samples_inverse = np.ceil(mapped).astype(int)
    rn_samples_inverse = np.clip(rn_samples_inverse, min_val, max_val)

    return rn_samples_inverse, rn_names


def build_resource_numbers_converted_df(
    rn_samples_inverse: np.ndarray,
    rn_names: Sequence[str],
) -> pd.DataFrame:
    """
    Build a long-format DataFrame for resource-number parameters.

    Parameters
    ----------
    rn_samples_inverse : ndarray
        Integer resource counts of shape (n_samples, n_resource_numbers).
    rn_names : sequence of str
        Names aligned with the columns of rn_samples_inverse.

    Returns
    -------
    DataFrame
        Long-form table with columns:
        ['name', 'sample', 'value'].
    """

    n_samples, n_rn = rn_samples_inverse.shape
    rn_names = np.asarray(rn_names)

    if rn_names.size != n_rn:
        raise ValueError("rn_samples_inverse columns do not match rn_names length.")

    resource_numbers_converted = pd.DataFrame(
        {
            "name":   np.tile(rn_names, n_samples),
            "sample": np.repeat(np.arange(n_samples), n_rn),
            "value":  rn_samples_inverse.ravel().astype(int),
        }
    )

    return resource_numbers_converted