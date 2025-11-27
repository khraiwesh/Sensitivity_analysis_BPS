from pathlib import Path
import json
import numpy as np
import pandas as pd

from src.sensitivity_analysis.read_sa_inputs import read_sa_inputs
from src.sensitivity_analysis.sobol_analysis import sobol_analysis
from src.sensitivity_analysis.morris_analysis import morris_analysis


def run_sensitivity_analysis(
    kpi: str,
    stat_type: str,
    process_kpis: pd.DataFrame,
    sa_config: dict,
    output_folder: Path,
) -> dict:
    """
    Run sensitivity analysis for a selected KPI and statistic and
    save the analysis results as JSON files in the given output folder.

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

    output_folder : Path
        Folder where the sensitivity analysis JSON files will be written.

    Returns
    -------
    dict
        JSON-serializable dictionary containing a summary:
        - "kpi": str
        - "stat_type": str
        - "n_samples": int
        - "is_sobol": bool
        - "output_folder": str
        - "files_written": list[str]
    """

    # Helper: recursively convert numpy types to JSON-serializable objects
    def _to_serializable(obj):
        if isinstance(obj, pd.DataFrame):
            return obj.to_dict(orient="records")
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.floating, np.integer)):
            return obj.item()
        if isinstance(obj, dict):
            return {k: _to_serializable(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_to_serializable(v) for v in obj]
        return obj
        
    # Ensure output folder exists
    output_folder = Path(output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)

    # Dump minimal configuration into user_config.json
    user_config = {
        "kpi": kpi,
        "stat_type": stat_type,
    }

    config_path = output_folder / "user_config.json"
    with open(config_path, "w") as f:
        json.dump(user_config, f, indent=2)
    print(f"Sensitivity-analysis config saved to {user_config}")

    # Step 1: filter KPI data and parse SA configuration
    df_output_metric, config_values = read_sa_inputs(
        kpi=kpi,
        stat_type=stat_type,
        process_kpis=process_kpis,
        sa_config=sa_config,
    )

    is_sobol = config_values["is_sobol"]
    files_written = []

    if is_sobol:
        sobol_results_first_and_total_order, sobol_results_second_order = sobol_analysis(
            stat_type=stat_type,
            df_output_metric=df_output_metric,
            problem=config_values["problem"],
            calc_second_order=config_values["calc_second_order"],
            cases_list=config_values["cases_list"],
        )

        # Save Sobol results to JSON
        sobol_first_total_path = output_folder / "sobol_first_and_total_order.json"
        sobol_second_path = output_folder / "sobol_second_order.json"

        with open(sobol_first_total_path, "w") as f:
            json.dump(_to_serializable(sobol_results_first_and_total_order), f, indent=2)
        with open(sobol_second_path, "w") as f:
            json.dump(_to_serializable(sobol_results_second_order), f, indent=2)

        files_written.extend([str(sobol_first_total_path), str(sobol_second_path)])

    else:
        morris_results_first_order = morris_analysis(
            stat_type=stat_type,
            df_output_metric=df_output_metric,
            problem=config_values["problem"],
            samples=config_values["samples"],
            conf_level=config_values["conf_level"],
            num_levels=config_values["num_levels"],
            seed=config_values["seed"],
            cases_list=config_values["cases_list"],
        )

        # Save Morris results to JSON
        morris_path = output_folder / "morris_first_order.json"
        with open(morris_path, "w") as f:
            json.dump(_to_serializable(morris_results_first_order), f, indent=2)

        files_written.append(str(morris_path))

    # Summary result back to the API caller
    return {
        "kpi": kpi,
        "stat_type": stat_type,
        "n_samples": int(len(df_output_metric)),
        "is_sobol": bool(is_sobol),
        "output_folder": str(output_folder),
        "files_written": files_written,
    }
