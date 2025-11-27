import pandas as pd
from typing import Dict, Any, Tuple, Optional


def extract_arrival_distribution(
    data: Dict[str, Any]
) -> Tuple[pd.DataFrame, Optional[dict]]:
    """
    Extract the arrival time distribution into a DataFrame and
    filter out unsupported distributions.

    Behaviour
    ---------
    - Allowed distributions: {"gamma", "norm", "expon", "lognorm", "uniform"}
        -> kept, returned in df, warning is None.

    - 'fix' distribution:
        -> ignored for sensitivity analysis (cannot be perturbed),
           df is empty, a warning dict is returned and a message is printed.

    - Any other distribution name:
        -> treated as unsupported, df is empty, a warning dict is returned
           and a message is printed.

    Returns
    -------
    (df, extract_arrival_distribution_warning)

    df : pd.DataFrame
        If the distribution is allowed, contains one row with its parameters.
        If unsupported or 'fix', df is EMPTY (0 rows, correct columns).

    extract_arrival_distribution_warning : dict | None
        Only returned when the distribution is NOT supported for SA
        (including 'fix'). Otherwise None.

        Example for 'fix':
        {
            "distribution_name": "fix",
            "status": "fixed_value",
            "action": "discarded",
            "fixed_value": 0.0,
            "message": "Arrival distribution is 'fix' with value 0.0 and was excluded because fixed values cannot be perturbed."
        }

        Example for unsupported:
        {
            "distribution_name": "triang",
            "status": "unsupported",
            "action": "discarded",
            "message": "Arrival distribution 'triang' is not supported for sensitivity analysis and was ignored."
        }
    """

    allowed = {"gamma", "norm", "expon", "lognorm", "uniform"}

    ad = data.get("arrival_time_distribution", {}) or {}

    dist_name = ad.get("distribution_name")
    params_raw = ad.get("distribution_params", []) or []

    # Extract up to 4 parameter values
    params = [p.get("value") for p in params_raw if isinstance(p, dict)]
    p1 = params[0] if len(params) > 0 else None
    p2 = params[1] if len(params) > 1 else None
    p3 = params[2] if len(params) > 2 else None
    p4 = params[3] if len(params) > 3 else None

    cols = [
        "name", "type", "distribution_name",
        "parameter_1", "parameter_2", "parameter_3", "parameter_4",
    ]

    # Full-row DataFrame (we may or may not keep it)
    df = pd.DataFrame(
        [{
            "name": "ad_1",
            "type": "arrival_dist",
            "distribution_name": dist_name,
            "parameter_1": p1,
            "parameter_2": p2,
            "parameter_3": p3,
            "parameter_4": p4,
        }],
        columns=cols,
    )

    # If no distribution defined at all -> no warning, just empty df
    if dist_name is None:
        empty_df = pd.DataFrame(columns=cols)
        return empty_df, None

    # --- Case 1: 'fix' distribution (constant -> cannot be perturbed) ---
    if dist_name == "fix":
        fixed_value = p1  # usually the first/only value

        print(
            f"[arrival_distribution] Found 'fix' arrival distribution with "
            f"value={fixed_value}. It will be excluded from sensitivity "
            f"analysis because fixed values cannot be perturbed."
        )

        extract_arrival_distribution_warning = {
            "distribution_name": dist_name,
            "status": "fixed_value",
            "action": "discarded",
            "fixed_value": fixed_value,
            "message": (
                f"Arrival distribution is 'fix' with value {fixed_value} and "
                f"was excluded because fixed values cannot be perturbed."
            ),
        }

        empty_df = pd.DataFrame(columns=cols)
        return empty_df, extract_arrival_distribution_warning

    # --- Case 2: Unsupported distribution (not in allowed) ---
    if dist_name not in allowed:
        print(
            f"[arrival_distribution] WARNING: Arrival distribution '{dist_name}' "
            f"is not supported for sensitivity analysis and will be ignored."
        )

        extract_arrival_distribution_warning = {
            "distribution_name": dist_name,
            "status": "unsupported",
            "action": "discarded",
            "message": (
                f"Arrival distribution '{dist_name}' is not supported for "
                f"sensitivity analysis and was ignored."
            ),
        }

        empty_df = pd.DataFrame(columns=cols)
        return empty_df, extract_arrival_distribution_warning

    # --- Case 3: Allowed distribution -> keep, no warning ---
    # Convert parameters to numeric for safety
    for col in ["parameter_1", "parameter_2", "parameter_3", "parameter_4"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df, None
