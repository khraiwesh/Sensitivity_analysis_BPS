# src/simulation/parameters/extract_parameters.py
from typing import Dict, Any
import pandas as pd

from src.extract_parameters.extract_gateways import extract_gateways
from src.extract_parameters.extract_tasks_resources import extract_tasks_resources
from src.extract_parameters.build_base_calendar import build_calendar_with_neighbors
from src.extract_parameters.extract_arrival_calendar import extract_arrival_calendar
from src.extract_parameters.extract_resource_calendars import extract_resource_calendars
from src.extract_parameters.compute_peel_order_arrival_calendar import compute_peel_order_arrival_calendar
from src.extract_parameters.compute_peel_order_resource_calendars import compute_peel_order_resource_calendars

def extract_parameters(
    config: Dict[str, Any],
    *,
    is_gateway: bool,
    is_arrival_distribution: bool,
    is_arrival_calendar: bool,
    is_tasks_resources: bool,
    is_resource_calendars: bool,
    is_resource_numbers: bool,
) -> Dict[str, pd.DataFrame]:
    """
    Extract selected parameter DataFrames based on active sensitivity flags.

    Returns a dictionary of DataFrames:
    {
        "gateways": df_gateways_raw (if enabled),
        ...
    }
    Only enabled dimensions are extracted.
    """

    parameter_tables = {}

    # ---- Gateways ----
    if is_gateway:
        parameter_tables["gateways"] = extract_gateways(config)

    
    if is_tasks_resources:
        parameter_tables["tasks_resources"] = extract_tasks_resources(config)

    if is_arrival_calendar or is_resource_calendars:
        parameter_tables["base_calendar"] = build_calendar_with_neighbors()
        parameter_tables["arrival_calendar"] = compute_peel_order_arrival_calendar(
            base_calendar=parameter_tables["base_calendar"],
            arrival_calendar=extract_arrival_calendar(config,parameter_tables["base_calendar"]),
            seed=None,  # or some int for reproducible randomness
        )

    if is_resource_calendars:
        parameter_tables["resource_calendars"] = compute_peel_order_resource_calendars(
            resource_calendars=extract_resource_calendars(config,parameter_tables["base_calendar"]),
            arrival_calendar=parameter_tables["arrival_calendar"],
            base_calendar=parameter_tables["base_calendar"],
            seed=None,
        )
    
    '''
    # ---- Other dimensions will be added later step-by-step ----

    df = parameter_tables.get("resource_calendars")
    if df is not None and not df.empty:
        df.to_csv("resource_calendars.csv", index=False)
        print("Saved resource_calendars.csv")
    else:
        print("No resource_calendars table found or it is empty.")

    if is_arrival_distribution:
        # placeholder for next implementation
        parameter_tables["arrival_distribution"] = pd.DataFrame()


    if is_resource_numbers:
        parameter_tables["resource_numbers"] = pd.DataFrame()'''

    return parameter_tables
