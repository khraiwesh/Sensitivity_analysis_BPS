import numpy as np
import pandas as pd
from scipy.stats import gamma
from typing import Tuple, List, Sequence
from collections import defaultdict

def convert_gateways(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    gateways: pd.DataFrame,
) -> pd.DataFrame:
    """
    Expandable wrapper for gateway-related transformations.

    Currently:
        - Calls uniforms_to_dirichlet_gamma_gateways() only.

    Later phases:
        - Add Dirichlet normalization
        - Add grouping-by-gateway
        - Add any domain-specific post-processing

    Returns
    -------
    gw_samples_inverse : np.ndarray
    gw_names : list[str]
    """
    
    # ---- Step 1: Inverse-CDF Gamma transform -----------------------
    gw_samples_inverse, gw_names = uniforms_to_dirichlet_gamma_gateways(
        samples=samples,
        merged_parameters=merged_parameters,
        gateways=gateways,
    )

    # ---- Step 2: Normalize Gamma values so that each branch will sum up to 1.
    gw_probabilities = normalize_within_gateways(
        gw_samples_inverse=gw_samples_inverse,
        gw_names=gw_names,
        gateways=gateways,
    )

    # ---- Step 3: build long-format DataFrame for downstream analysis/export.
    gateways_converted = build_gateways_converted_df(
        gateways=gateways,
        gw_probabilities=gw_probabilities
    )

    return gateways_converted


def uniforms_to_dirichlet_gamma_gateways(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    gateways: pd.DataFrame,
    *,
    c: float = 20.0,
    eps_alpha: float = 1e-12,
    validate: bool = True,
) -> Tuple[np.ndarray, List[str]]:
    """
    Convert uniform samples samples[:, gateway_columns] into Gamma-distributed
    samples using Gateway base probabilities from gateways.

    Parameters
    ----------
    samples : np.ndarray
        Full SALib sample matrix (rows = samples, cols = parameters).
    merged_parameters : pd.DataFrame
        Parameter table containing 'name' and 'type'; used to identify gateway columns.
    gateways : pd.DataFrame
        Gateway parameter table containing:
            - name : str
            - value : float   (base probability)
    c : float, optional
        Concentration multiplier for alpha = c * base_prob (default 20.0).
    eps_alpha : float, optional
        Minimum allowed shape parameter (default 1e-12).
    validate : bool, optional
        If True, automatically clips U values to (0,1) if out of bounds.

    Returns
    -------
    gw_samples_inverse : np.ndarray
        Gamma-transformed samples, shape = (n_samples, n_gateway_parameters).
    gw_names : List[str]
        Gateway names corresponding to the columns of gw_samples_inverse.

    Raises
    ------
    KeyError
        If a gateway in merged_parameters lacks a matching base probability.
    """

    # -------------------------------------------
    # 1. Select gateway parameters
    # -------------------------------------------
    is_gw = (merged_parameters["type"].astype(str) == "gateway").to_numpy()
    gw_col_idx = np.flatnonzero(is_gw)

    gw_names = merged_parameters.loc[gw_col_idx, "name"].astype(str).tolist()

    # Extract only the gateway columns
    gw_samples = samples[:, gw_col_idx]

    # -------------------------------------------
    # 2. Validate U in (0,1)
    # -------------------------------------------
    if validate and (np.any(gw_samples <= 0.0) or np.any(gw_samples >= 1.0)):
        eps = np.finfo(float).eps
        gw_samples = np.clip(gw_samples, eps, 1.0 - eps)

    # -------------------------------------------
    # 3. Align base probabilities
    # -------------------------------------------
    base_series = gateways.set_index("name")["value"].astype(float)
    base_aligned = base_series.reindex(gw_names)

    # Check for missing base prob entries
    if base_aligned.isna().any():
        missing = base_aligned[base_aligned.isna()].index.tolist()
        raise KeyError(f"Missing base values for gateway names: {missing}")

    base_probs = base_aligned.to_numpy(float)

    # -------------------------------------------
    # 4. Compute alpha (shape parameter)
    # -------------------------------------------
    alphas = np.maximum(base_probs * c, eps_alpha)

    # -------------------------------------------
    # 5. Gamma inverse CDF for each uniform sample
    # -------------------------------------------
    gw_samples_inverse = gamma.ppf(gw_samples, a=alphas, scale=1.0)

    # Replace inf/NaN with small positive value
    gw_samples_inverse = np.where(np.isfinite(gw_samples_inverse), gw_samples_inverse, eps_alpha)

    return gw_samples_inverse, gw_names


def normalize_within_gateways(
    gw_samples_inverse: np.ndarray,
    gw_names: Sequence[str],
    gateways: pd.DataFrame,
    eps_sum: float = 1e-12
) -> np.ndarray:
    """
    Normalize Gamma-sampled gateway branch values so that, for every sample,
    each gateway's outgoing branches sum to 1.

    Columns belonging to the same gateway_id (from gateways) are grouped
    and normalized together. If a gateway's total weight is extremely small,
    the function falls back to a uniform distribution over its branches.

    Parameters
    ----------
    gw_samples_inverse : ndarray
        Gamma-sampled values (n_samples × n_gateway_parameters).
    gw_names : sequence of str
        Column names aligned with gw_samples_inverse.
    gateways : DataFrame
        Must contain 'name' and 'gateway_id'.
    eps_sum : float
        Threshold for detecting near-zero totals.

    Returns
    -------
    ndarray
        Normalized probabilities with the same shape as gw_samples_inverse.
    """

    # Map names -> gateway_id aligned to gw_names (not gateways order)
    name_to_gid = gateways.set_index("name")["gateway_id"]
    gids_aligned = name_to_gid.reindex(gw_names)

    if gids_aligned.isna().any():
        missing = gids_aligned[gids_aligned.isna()].index.tolist()
        raise KeyError(f"Missing gateway_id for names: {missing}")

    gids = gids_aligned.to_numpy(dtype=object)

    # Build column groups by gateway_id (preserve encounter order)
    groups = defaultdict(list)
    for j, gid in enumerate(gids):
        groups[gid].append(j)

    # Normalize per group, per sample
    gw_probabilities = np.empty_like(gw_samples_inverse, dtype=float)
    for gid, cols in groups.items():
        block = gw_samples_inverse[:, cols]              # (M, K_gw)
        sums = block.sum(axis=1, keepdims=True)          # (M, 1)
        safe = np.where(sums > eps_sum, sums, 1.0)
        normed = block / safe
        # Fallback to uniform if a row sum is ~0
        need_uniform = (sums <= eps_sum).ravel()
        if np.any(need_uniform):
            K = len(cols)
            normed[need_uniform, :] = 1.0 / K
        gw_probabilities[:, cols] = normed

    return gw_probabilities


def build_gateways_converted_df(
    gateways: pd.DataFrame,
    gw_probabilities: np.ndarray
) -> pd.DataFrame:
    """
    Construct a long-format DataFrame of gateway branch probabilities.

    Produces rows of:
        name, sample, probability

    Parameters
    ----------
    gateways : DataFrame
        Must contain a column 'name' with one row per gateway parameter
        (aligned with the columns of `gw_probabilities`).
    gw_probabilities : ndarray
        Array of shape (n_samples, n_gateway_parameters)
        containing normalized probabilities.

    Returns
    -------
    DataFrame
        Long-format table suitable for export or analysis.
    """
    n_samples, n_params = gw_probabilities.shape

    gateways_converted = pd.DataFrame({
        "name": np.tile(gateways["name"].to_numpy(), n_samples),
        "sample": np.repeat(np.arange(n_samples), n_params),
        "probability": gw_probabilities.ravel(),
    })

    return gateways_converted

