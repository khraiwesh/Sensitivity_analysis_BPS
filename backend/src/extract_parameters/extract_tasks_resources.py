from typing import Any, Dict, List
import pandas as pd

def extract_tasks_resources(data: Dict[str, Any]) -> pd.DataFrame:
    """
    Extract task–resource distributions from parsed JSON config.

    Expected structure
    ------------------
    data["task_resource_distribution"] = [
        {
            "task_id": str,
            "resources": [
                {
                    "resource_id": str,
                    "distribution_name": str,
                    "distribution_params": [
                        {"value": float}, ...
                    ]
                },
                ...
            ]
        },
        ...
    ]

    Returns
    -------
    pd.DataFrame
        Columns:
        ["name", "type", "task_id", "resource_id",
         "distribution_name", "parameter_1", "parameter_2",
         "parameter_3", "parameter_4"]
        One row per resource distribution. Filters out 'fix' distributions.
    """
    columns = [
        "name", "type", "task_id", "resource_id",
        "distribution_name", "parameter_1", "parameter_2",
        "parameter_3", "parameter_4"
    ]

    raw_list = data.get("task_resource_distribution", [])
    rows: List[Dict[str, Any]] = []
    tr_counter = 1

    for tr in raw_list:
        task_id = tr.get("task_id")
        resources = tr.get("resources", [])

        for res in resources:
            params_raw = res.get("distribution_params", []) or []
            params = [p.get("value") for p in params_raw if isinstance(p, dict)]

            # Extract first four parameters
            p1 = params[0] if len(params) > 0 else None
            p2 = params[1] if len(params) > 1 else None
            p3 = params[2] if len(params) > 2 else None
            p4 = params[3] if len(params) > 3 else None

            rows.append({
                "name": f"tr_{tr_counter}",
                "type": "task_resource",
                "task_id": task_id,
                "resource_id": res.get("resource_id"),
                "distribution_name": res.get("distribution_name"),
                "parameter_1": p1,
                "parameter_2": p2,
                "parameter_3": p3,
                "parameter_4": p4,
            })
            tr_counter += 1

    df = pd.DataFrame(rows, columns=columns)

    if df.empty:
        return df
    
    # --- Inform about fixed distributions before dropping them ---
    total = len(df)
    fixed_mask = df["distribution_name"] == "fix"
    n_fixed = int(fixed_mask.sum())
    pct_fixed = (n_fixed / total * 100.0) if total > 0 else 0.0

    print(
        f"\n[tasks_resources] {n_fixed}/{total} "
        f"({pct_fixed:.1f}%) task–resource distributions are 'fix' "
        f"and will be excluded from sensitivity analysis.\n"
    )

    extract_tasks_resources_warning =  {
        "n_fixed": n_fixed,
        "total": total,
        "pct_fixed": pct_fixed,
    }
    # If you want this in the frontend, propagate `n_fixed` and `pct_fixed`
    # via the API that calls this function.

    # remove fixed distributions — constant => not part of SA
    df = df[df["distribution_name"] != "fix"].reset_index(drop=True)

    # convert parameters to numbers
    for col in ["parameter_1", "parameter_2", "parameter_3", "parameter_4"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df, extract_tasks_resources_warning
