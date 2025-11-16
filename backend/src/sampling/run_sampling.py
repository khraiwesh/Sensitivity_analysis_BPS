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
    n_samples: int | None = None,
    calc_second_order: bool = False,
    n_trajectories: int | None = None,
    num_levels: int | None = None,
    seed: int | None = None,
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
            n_samples=n_samples,
            calc_second_order=calc_second_order,
            seed=seed,
        )
    else: # !is_sobol = morris
        samples, problem = morris_sampling(
                merged_parameters,
                n_trajectories=n_trajectories*2,
                num_levels=num_levels,
                local_optimization=True,
                optimal_trajectories=n_trajectories,
                seed=seed,
            )

    #np.savetxt("samples.csv", samples, delimiter=",")
    #print(problem)

    return merged_parameters, problem, samples
