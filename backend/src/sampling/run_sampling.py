from typing import Dict, Any
import pandas as pd

from src.sampling.merge_parameter_tables import merge_parameter_tables

def run_sampling(
    parameter_tables: Dict[str, Any],
    *,
    is_gateway: bool,
    is_arrival_distribution: bool,
    is_arrival_calendar: bool,
    is_tasks_resources: bool,
    is_resource_calendars: bool,
    is_resource_numbers: bool,
) -> pd.DataFrame:
    """
    Orchestrate the sampling preparation step.

    1) Merge individual parameter tables (gateways, tasks_resources,
       calendars, etc.) into a single df_parameters.
    2) (Later) pass df_parameters to the actual sampling routines
       (Sobol, Morris, etc.).

    Parameters
    ----------
    parameter_tables : dict
        Dict of DataFrames produced by the extraction phase.
    is_gateway, is_arrival_distribution, is_arrival_calendar,
    is_tasks_resources, is_resource_calendars, is_resource_numbers : bool
        Toggles indicating which parameter tables are active.

    Returns
    -------
    pd.DataFrame
        df_parameters: columns ["name", "type", "groups"], ready for sampling.
    """

    # 1) Merge all enabled parameter tables into one parameter index
    merged_parameters = merge_parameter_tables(
        parameter_tables,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
    )

    print(merged_parameters)

    # 2) TODO: plug in your actual sampling here, e.g.:
    # samples = run_sobol_or_morris(df_parameters, ...)
    # return samples

    return merged_parameters
