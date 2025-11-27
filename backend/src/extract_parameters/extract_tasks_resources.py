from typing import Any, Dict, List
import pandas as pd

def extract_tasks_resources(data: Dict[str, Any]) -> tuple[pd.DataFrame, dict]:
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
        One row per resource distribution. Filters out all distributions except gamma, norm, lognorm, expon and uniform.
    Warning dict example:
        {
            "total": 42,
            "distributions": [
                {"name": "fix", "count": 10, "pct": 23.8},
                {"name": "triang", "count": 5, "pct": 11.9},
                {"name": "exponnorm", "count": 2, "pct": 4.8}
            ]
        }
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
        return df, {"total": 0, "distributions": []}

    # --- Inform about not allowed distributions before dropping them ---
    total = len(df)

    # Allowed SA distributions
    allowed = {"gamma", "norm", "expon", "lognorm", "uniform"}

    # Count only distributions *not* in allowed like fix or triang
    unsupported_dist_counts = df.loc[
        ~df["distribution_name"].isin(allowed),
        "distribution_name"
    ].value_counts()

    unsupported_dist_list = []

    for dist_name, count in unsupported_dist_counts.items():
        pct = (count / total * 100.0) if total > 0 else 0.0
        unsupported_dist_list.append({
            "name": str(dist_name),
            "count": int(count),
            "pct": pct,
        })

    # --- Backend warnings ---
    print("\n[tasks_resources] Fixed/Unsupported distributions found BEFORE filtering:")
    for entry in unsupported_dist_list:
        print(f"  - {entry['name']}: {entry['count']}/{total} ({entry['pct']:.1f}%)\n")

    # Unified warning structure
    extract_tasks_resources_warning = {
        "total": total,
        "distributions": unsupported_dist_list,
    }

    # remove fixed distributions — constant => not part of SA
    # remove unsupported distributions such as triang. 
    df = df[df["distribution_name"].isin(allowed)].reset_index(drop=True)

    # convert parameters to numbers
    for col in ["parameter_1", "parameter_2", "parameter_3", "parameter_4"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df, extract_tasks_resources_warning
