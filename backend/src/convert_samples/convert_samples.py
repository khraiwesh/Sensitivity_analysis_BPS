from src.convert_samples.convert_gateways import convert_gateways
import pandas as pd
import numpy as np

def convert_samples(
    *,
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    parameter_tables: dict,
    is_gateway: bool,
    is_arrival_distribution: bool,
    is_arrival_calendar: bool,
    is_tasks_resources: bool,
    is_resource_calendars: bool,
    is_resource_numbers: bool,
):
    """
    High-level wrapper for applying all parameter-specific transformations.

    Currently:
        - Calls convert_gateways() only.

    Later:
        - Add arrival distribution conversions
        - Add task-resource distribution sampling
        - Add resource calendar sampling
        - Add resource number transformations
        - Add arrival calendar peel-order logic
        - etc.

    Parameters
    ----------
    samples : np.ndarray
        The uniform sampling matrix (Sobol/Morris).
    merged_parameters : pd.DataFrame
        The final merged parameter table (df_parameters).
    parameter_tables : dict
        Dictionary of extracted parameter tables 
        e.g. {
            "gateways": df_gateways,
            "arrival_distribution": df_arrival_dist,
            ...
        }

    Returns
    -------
    results : dict
        {
            "gateways": (gamma_samples, gateway_names),
            # Later:
            # "arrival_distribution": (...),
            # "resource_numbers": (...),
            ...
        }
    """

    results = {}

    # ------------------------------------------------------------
    # 1) Gateways
    # ------------------------------------------------------------
    if is_gateway:
        gw_samples, gw_names, gw_probabilities = convert_gateways( # to be changed to results
            samples=samples,
            merged_parameters=merged_parameters,
            gateways=parameter_tables["gateways"],
        )
        # results["gateways"] = (gw_samples, gw_names)
        print(gw_samples)
        print(gw_names)
        print(gw_probabilities)

    # ------------------------------------------------------------
    # 2) (Future) Arrival distribution
    # ------------------------------------------------------------
    # if "arrival_distribution" in parameter_tables:
    #     results["arrival_distribution"] = convert_arrival_distribution(...)

    # ------------------------------------------------------------
    # 3) (Future) Resource numbers
    # ------------------------------------------------------------
    # if "resource_numbers" in parameter_tables:
    #     results["resource_numbers"] = convert_resource_numbers(...)

    # ------------------------------------------------------------
    # 4) (Future) Task-resource distributions
    # ------------------------------------------------------------
    # if "tasks_resources" in parameter_tables:
    #     results["tasks_resources"] = convert_tasks_resources(...)

    # ------------------------------------------------------------
    # 5) (Future) Calendars & peel-order logic
    # ------------------------------------------------------------
    # if "resource_calendars" in parameter_tables:
    #     results["resource_calendars"] = convert_resource_calendars(...)

    return results
