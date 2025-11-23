import pandas as pd
import numpy as np

def read_sa_inputs(kpi, stat_type, process_kpis, sa_config):
    """
    Filter the process_kpis DataFrame for the selected KPI/stat_type,
    and read sensitivity-analysis configuration stored in sa_config.json.
    
    Parameters
    ----------
    kpi : str
        KPI / metric name (e.g., "cycle_time").
    stat_type : str
        One of: {"min", "max", "avg", "total"}
    process_kpis : pd.DataFrame
        Dataframe containing KPI statistics per sample.
    sa_config : dict
        Sensitivity analysis configuration dictionary loaded from JSON.

    Returns
    -------
    df_output_metric : pd.DataFrame
        Columns: ["sample_id", stat_type]

    config_values : dict
        Dictionary with parsed SA parameters:
            - problem
            - is_sobol
            - calc_second_order
            - samples (np.ndarray)
            - conf_level
            - num_levels
            - seed
    """

    # ---------------------------
    # 1) Filter process_kpis
    # ---------------------------
    if not isinstance(process_kpis, pd.DataFrame):
        raise TypeError("process_kpis must be a pandas DataFrame")

    required_cols = {"sample_id", "metric", "min", "max", "avg", "total"}
    missing = required_cols - set(process_kpis.columns)
    if missing:
        raise ValueError(f"process_kpis DataFrame missing columns: {missing}")

    if stat_type not in {"min", "max", "avg", "total"}:
        raise ValueError("stat_type must be one of: 'min', 'max', 'avg', 'total'")

    df_metric = process_kpis[process_kpis["metric"] == kpi].copy()
    if df_metric.empty:
        raise ValueError(f"No rows found for metric '{kpi}' in process_kpis DataFrame")

    df_output_metric = df_metric[["sample_id", stat_type]].copy()

    # 🔥 Reset index
    df_output_metric = df_output_metric.reset_index(drop=True)

    # ---------------------------
    # 2) Parse sa_config
    # ---------------------------
    if not isinstance(sa_config, dict):
        raise TypeError("sa_config must be a dict loaded from JSON.")

    # Mandatory keys — raise error if missing
    required_config = [
        "problem",
        "is_sobol",
        "calc_second_order",
        "samples",
        "conf_level",
        "num_levels",
        "seed"
    ]

    for key in required_config:
        if key not in sa_config:
            raise ValueError(f"sa_config missing required key: '{key}'")

    # Extract config values
    problem = sa_config["problem"]
    is_sobol = bool(sa_config["is_sobol"])
    calc_second_order = bool(sa_config["calc_second_order"])
    conf_level = (sa_config["conf_level"])
    num_levels = sa_config["num_levels"]
    seed = sa_config["seed"]

    # Convert samples → numpy array
    samples_raw = sa_config["samples"]
    samples = np.array(samples_raw, dtype=float)

    print("\n=== SA Config Loaded ===")
    print("problem:", problem)
    print("is_sobol:", is_sobol)
    print("calc_second_order:", calc_second_order)
    print("conf_level:", conf_level)
    print("num_levels:", num_levels)
    print("seed:", seed)
    print("samples:", samples)

    # ---------------------------
    # Return both outputs
    # ---------------------------
    config_values = {
        "problem": problem,
        "is_sobol": is_sobol,
        "calc_second_order": calc_second_order,
        "samples": samples,
        "conf_level": conf_level,
        "num_levels": num_levels,
        "seed": seed
    }

    return df_output_metric, config_values
