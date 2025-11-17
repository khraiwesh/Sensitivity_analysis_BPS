from src.convert_samples.convert_gateways import convert_gateways
from src.convert_samples.convert_tasks_resources import convert_tasks_resources
from src.convert_samples.convert_arrival_calendar import convert_arrival_calendar
from src.convert_samples.convert_resource_calendars import convert_resource_calendars
from src.convert_samples.convert_arrival_distribution import convert_arrival_distribution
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

    converted_samples = {}

    # ------------------------------------------------------------
    # 1) Gateways
    # ------------------------------------------------------------
    if is_gateway:
        converted_samples["gateways"] = convert_gateways(
            samples=samples,
            merged_parameters=merged_parameters,
            gateways=parameter_tables["gateways"],
        )

    # ------------------------------------------------------------
    # 2) Task-resource distributions
    # ------------------------------------------------------------
    if is_tasks_resources:
        converted_samples["tasks_resources"] = convert_tasks_resources(
            samples=samples,
            merged_parameters=merged_parameters,
            tasks_resources=parameter_tables["tasks_resources"],
        )

    # ------------------------------------------------------------
    # 3) Arrival calendar
    # ------------------------------------------------------------
    if is_arrival_calendar:
        converted_samples["arrival_calendar"] = convert_arrival_calendar(
            samples=samples,
            merged_parameters=merged_parameters,
            arrival_calendar=parameter_tables["arrival_calendar"],
        )

    # ------------------------------------------------------------
    # 4) Resource calendars
    # ------------------------------------------------------------
    if is_resource_calendars:
        converted_samples["resource_calendars"] = convert_resource_calendars(
            samples=samples,
            merged_parameters=merged_parameters,
            resource_calendars=parameter_tables["resource_calendars"],
        )

    # ------------------------------------------------------------
    # 5) Arrival distribution
    # ------------------------------------------------------------
    if is_arrival_distribution:
        converted_samples["arrival_distribution"] = convert_arrival_distribution(
            samples=samples,
            merged_parameters=merged_parameters,
            arrival_distribution=parameter_tables["arrival_distribution"],
        )

    print(converted_samples["arrival_distribution"])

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
    # 5) (Future) Calendars & peel-order logic
    # ------------------------------------------------------------
    # if "resource_calendars" in parameter_tables:
    #     results["resource_calendars"] = convert_resource_calendars(...)

    return converted_samples
