import pandas as pd
from typing import Dict, Any


def extract_arrival_distribution(
    data: Dict[str, Any]
) -> pd.DataFrame | None:
    """
    Extract the arrival time distribution into a DataFrame.

    Expected structure
    ------------------
    data["arrival_time_distribution"] = {
        "distribution_name": str,
        "distribution_params": [
            {"value": float},
            {"value": float},
            ...
        ]
    }

    Returns
    -------
    pd.DataFrame or None
        Columns:
        ["name", "type", "distribution_name",
         "parameter_1", "parameter_2", "parameter_3", "parameter_4"]
    """

    ad = data.get("arrival_time_distribution", {}) or {}

    dist_name = ad.get("distribution_name")
    params_raw = ad.get("distribution_params", []) or []

    # extract param values (up to 4)
    params = [p.get("value") for p in params_raw if isinstance(p, dict)]
    p1 = params[0] if len(params) > 0 else None
    p2 = params[1] if len(params) > 1 else None
    p3 = params[2] if len(params) > 2 else None
    p4 = params[3] if len(params) > 3 else None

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
        columns=[
            "name", "type", "distribution_name",
            "parameter_1", "parameter_2",
            "parameter_3", "parameter_4",
        ]
    )

    return df
