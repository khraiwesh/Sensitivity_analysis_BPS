import pandas as pd
from typing import Dict, Any


def extract_resource_numbers(
    data: Dict[str, Any]
) -> pd.DataFrame | None:
    """
    Extract resource numbers from resource profiles.

    Expected structure
    ------------------
    data["resource_profiles"] = [
        {
            "resource_list": [
                {"id": str, ...},
                ...
            ]
        },
        ...
    ]

    Returns
    -------
    pd.DataFrame or None
        Columns: ["name", "type", "resource_id"]
        One row per resource in all profiles.
    """

    rows = []
    rn_counter = 1

    for profile in data.get("resource_profiles", []) or []:
        for resource in profile.get("resource_list", []) or []:
            rows.append({
                "name": f"rn_{rn_counter}",
                "type": "resource_number",
                "resource_id": resource.get("id"),
            })
            rn_counter += 1

    df = pd.DataFrame(
        rows,
        columns=["name", "type", "resource_id"]
    ).reset_index(drop=True)

    return df
