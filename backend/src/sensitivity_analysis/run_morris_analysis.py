import numpy as np
import pandas as pd
from SALib.analyze import morris as morris_analyze


def run_morris_analysis(
    stat_type: str,
    df_output_metric: pd.DataFrame,
    problem: dict,
    samples: np.ndarray,
    conf_level: float,
    num_levels: int,
    seed: int,
    cases_list: list[int],
) -> pd.DataFrame:
    """
    Run Morris sensitivity analysis for a given KPI/statistic across multiple case sizes.

    Parameters
    ----------
    stat_type : str
        Name of the statistic column in df_output_metric (e.g. "avg", "min", "max", "total").
    df_output_metric : pd.DataFrame
        DataFrame with columns at least:
            ["num_cases", "sample_id", stat_type]
        and one row per (num_cases, sample_id) combination.
    problem : dict
        SALib problem definition for Morris (must contain "num_vars" or "names").
    samples : np.ndarray
        Design matrix X used for Morris analysis (previously U_var).
    conf_level : float
        Confidence level for mu_star_conf (e.g. 0.95).
    num_levels : int
        Number of levels used in the Morris design (must match sampling).
    seed : int
        Random seed for the Morris analysis.
    cases_list : list[int]
        List of num_cases values to iterate over.

    Returns
    -------
    pd.DataFrame
        Columns: ["name", "cases", "mu", "mu_star", "mu_star_conf", "sigma"],
        sorted by ["cases", "mu_star"] descending.
        If no results are computed, returns an empty DataFrame with those columns.
    """

    # Basic checks
    if stat_type not in df_output_metric.columns:
        raise ValueError(
            f"stat_type='{stat_type}' is not a column in df_output_metric "
            f"(available: {list(df_output_metric.columns)})"
        )

    if "num_cases" not in df_output_metric.columns or "sample_id" not in df_output_metric.columns:
        raise ValueError("df_output_metric must contain 'num_cases' and 'sample_id' columns")

    if not isinstance(problem, dict):
        raise TypeError("problem must be a dict compatible with SALib's Morris problem definition")

    if not isinstance(samples, np.ndarray):
        raise TypeError("samples must be a numpy.ndarray")

    # Determine dimensionality num_vars
    if "num_vars" in problem:
        num_vars = int(problem["num_vars"])
    elif "names" in problem:
        num_vars = len(problem["names"])
    else:
        raise ValueError("problem must contain 'num_vars' or 'names' to determine dimensionality")

    n_rows, n_cols = samples.shape
    if n_cols != num_vars:
        raise ValueError(
            f"Design matrix samples has {n_cols} columns but problem expects {num_vars} variables."
        )

    group_rows: list[dict] = []

    for cases in cases_list:
        # --- Filter df_output_metric for this num_cases ---
        df_cases = df_output_metric[df_output_metric["num_cases"] == cases].copy()

        if df_cases.empty:
            print(f"⚠️ No rows in df_output_metric for num_cases={cases}; skipping")
            continue

        # Prepare Y aligned to the Morris design rows
        Y = (
            df_cases.sort_values("sample_id")[stat_type]
            .astype(float)
            .to_numpy()
        )

        if len(Y) != n_rows:
            print(
                f"⚠️ len(Y)={len(Y)} != rows in samples ({n_rows}) for cases={cases}; skipping"
            )
            continue

        try:
            morris_analysis_result = morris_analyze.analyze(
                problem=problem,
                X=samples,
                Y=Y,
                conf_level=conf_level,
                num_levels=num_levels,
                print_to_console=False,
                seed=seed,
            )
        except Exception as e:
            print(f"⚠️ Morris analyze failed for cases={cases}: {e}")
            continue

        group_names = morris_analysis_result.get("names", None)

        if group_names is None:
            # Fallback: use generic names if missing
            group_names = [f"x{i}" for i in range(num_vars)]

        mu =          np.asarray(morris_analysis_result.get("mu",             np.full(num_vars, np.nan)))
        mu_star =     np.asarray(morris_analysis_result.get("mu_star",        np.full(num_vars, np.nan)))
        mu_star_conf = np.asarray(morris_analysis_result.get("mu_star_conf",  np.full(num_vars, np.nan)))
        sigma =       np.asarray(morris_analysis_result.get("sigma",          np.full(num_vars, np.nan)))

        for group_name, a, b, c, s in zip(group_names, mu, mu_star, mu_star_conf, sigma):
            group_rows.append(
                {
                    "name": group_name,
                    "cases": cases,
                    "mu": float(a),
                    "mu_star": float(b),
                    "mu_star_conf": float(c),
                    "sigma": float(s),
                }
            )

    if not group_rows:
        return pd.DataFrame(
            columns=["name", "cases", "mu", "mu_star", "mu_star_conf", "sigma"]
        )

    return (
        pd.DataFrame(group_rows)
        .sort_values(["cases", "mu_star"], ascending=[True, False])
        .reset_index(drop=True)
    )
