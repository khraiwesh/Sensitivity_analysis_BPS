from src.sensitivity_analysis.read_sa_inputs import read_sa_inputs
from src.sensitivity_analysis.run_sobol_analysis import run_sobol_analysis
from src.sensitivity_analysis.run_morris_analysis import run_morris_analysis

import pandas as pd


def run_sensitivity_analysis(
    kpi: str,
    stat_type: str,
    process_kpis: pd.DataFrame,
    sa_config: dict,
) -> dict:
    """
    Run sensitivity analysis for a selected KPI and statistic.

    Parameters
    ----------
    kpi : str
        The KPI/metric to evaluate, e.g. "cycle_time", "processing_time".
    
    stat_type : str
        The statistic to extract from process KPIs.
        Must be one of: {"min", "max", "avg", "total"}.

    process_kpis : pd.DataFrame
        A dataframe loaded from process_kpis.parquet.
        Must contain columns:
            ["sample_id", "metric", "min", "max", "avg", "total", ...].

    sa_config : dict
        JSON configuration dictionary controlling sensitivity analysis.

    Returns
    -------
    dict
        JSON-serializable dictionary containing:
        - "kpi": str
        - "stat_type": str
        - "n_samples": int
        - "values": list of {"sample_id": int, stat_type: float}
        - "sa_settings": dict with problem/is_sobol/... (without raw samples)
    """

    # Step 1: filter KPI data and parse SA configuration
    df_output_metric, config_values = read_sa_inputs(
        kpi=kpi,
        stat_type=stat_type,
        process_kpis=process_kpis,
        sa_config=sa_config,
    )

    is_sobol = config_values["is_sobol"]

    if is_sobol:
        sobol_results_first_and_total_order, sobol_results_second_order = run_sobol_analysis(
            stat_type=stat_type,
            df_output_metric=df_output_metric,
            problem=config_values["problem"],
            calc_second_order=config_values["calc_second_order"],
            cases_list=config_values["cases_list"],
            )
        print(sobol_results_first_and_total_order)
        print(sobol_results_second_order)
    else:
        morris_results_first_order = run_morris_analysis(
            stat_type=stat_type,
            df_output_metric=df_output_metric,
            problem=config_values["problem"],
            samples=config_values["samples"],
            conf_level=config_values["conf_level"],
            num_levels=config_values["num_levels"],
            seed=config_values["seed"],
            cases_list=config_values["cases_list"],
        )
        print(morris_results_first_order)


    # config_values contains: problem, is_sobol, calc_second_order,
    # samples (np.ndarray), conf_level, num_levels, seed

    return None
