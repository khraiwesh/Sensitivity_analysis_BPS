from typing import Dict, Any
import pandas as pd
import numpy as np

from src.sampling.merge_parameter_tables import merge_parameter_tables
from src.sampling.sobol_sampling import sobol_sampling
from src.sampling.morris_sampling import morris_sampling

def run_sampling(
    parameter_tables: Dict[str, Any],
    *,
    is_sobol: bool,
    is_groups: bool,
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
        is_groups=is_groups,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
    )

    # 2) Perform sampling
    if is_sobol:
        samples, problem = sobol_sampling(
            merged_parameters,
            n_samples=128,
            calc_second_order=False,
            #seed=180,
        )
    else: # !is_sobol = morris
        samples, problem = morris_sampling(
                merged_parameters,
                n_trajectories=60,
                num_levels=6,
                local_optimization=True,
                optimal_trajectories=20,
                #seed=42,
            )

    #np.savetxt("samples.csv", samples, delimiter=",")
    #print(problem)


    return merged_parameters
