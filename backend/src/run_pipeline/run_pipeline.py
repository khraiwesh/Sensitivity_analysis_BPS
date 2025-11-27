from typing import Dict, Any
import json
import os
from prosimos.simulation_engine import run_simulation as _run_simulation
import numpy as np
from pathlib import Path

from src.extract_parameters.extract_parameters import extract_parameters
from src.sampling.run_sampling import run_sampling
from src.convert_samples.convert_samples import convert_samples
from src.convert_samples.write_converted_samples import write_all_samples_to_json_files
from src.simulation.run_simulation import run_simulation

def run_process_simulation(
    *,
    bpmn_path: str,
    json_path: str,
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
    mc_runs: int,
    cases_list: list[int],
    simulation_results_folder: str,
    seed: int | None = None,
) -> Dict[str, Any]:
    """
    Run the base process simulation and (optionally) sensitivity analysis configuration.

    Parameters
    ----------
    bpmn_path : str
    json_path : str
    is_sobol : bool
        True -> Sobol (global), False -> Morris (local)
    is_groups : bool
        True  -> Between groups (>= 2 dimensions must be selected)
        False -> Within group  (exactly 1 dimension must be selected)
    is_gateway, is_arrival_distribution, is_arrival_calendar,
    is_tasks_resources, is_resource_calendars, is_resource_numbers : bool
        Toggles for which parameter dimensions are included in the SA scope.

    Returns
    -------
    dict
        {
          "status": "success",
          "max_cycle_time": float
        }
    """

    # --- Ensure results folder is unique and create it ---
    if os.path.exists(simulation_results_folder):
        # This will be caught in Flask and returned as {"error": "..."}
        raise ValueError(
            f"Results folder '{simulation_results_folder}' already exists. "
            "Please choose a different name."
        )
    os.makedirs(simulation_results_folder, exist_ok=False)

    def _safe(x):
        """Make values JSON serializable."""
        if isinstance(x, Path):
            return str(x)
        if isinstance(x, (np.integer, int)):
            return int(x)
        if isinstance(x, (np.floating, float)):
            return float(x)
        if isinstance(x, (list, tuple)):
            return [_safe(v) for v in x]
        if isinstance(x, dict):
            return {k: _safe(v) for k, v in x.items()}
        return x

    user_config = {
        "is_sobol": is_sobol,
        "is_groups": is_groups,
        "is_gateway": is_gateway,
        "is_arrival_distribution": is_arrival_distribution,
        "is_arrival_calendar": is_arrival_calendar,
        "is_tasks_resources": is_tasks_resources,
        "is_resource_calendars": is_resource_calendars,
        "is_resource_numbers": is_resource_numbers,
        "n_samples": n_samples,
        "calc_second_order": calc_second_order,
        "n_trajectories": n_trajectories,
        "num_levels": num_levels,
        "mc_runs": mc_runs,
        "cases_list": cases_list,
        "simulation_results_folder": simulation_results_folder,
        "seed": seed,
    }

    with open(os.path.join(simulation_results_folder, "user_config.json"), "w") as f:
        json.dump(user_config, f, indent=2)
    print(f"Saved all configuration input to {simulation_results_folder}\\user_config.json")

    # --- Build SA context from flags
    dims_map = {
        "is_gateway": is_gateway,
        "is_arrival_distribution": is_arrival_distribution,
        "is_arrival_calendar": is_arrival_calendar,
        "is_tasks_resources": is_tasks_resources,
        "is_resource_calendars": is_resource_calendars,
        "is_resource_numbers": is_resource_numbers,
    }
    selected_dimensions = [k for k, v in dims_map.items() if v]

    # --- Backend-side validation (mirrors the frontend rules)
    if is_groups:
        if len(selected_dimensions) < 2:
            raise ValueError(
                "For 'Between groups' (is_groups=True), select at least two dimensions."
            )
    else:
        if len(selected_dimensions) != 1:
            raise ValueError(
                "For 'Within group' (is_groups=False), select exactly one dimension."
            )
        
    # -------------------------------------------------------------------------
    # 1) LOAD JSON CONFIG
    # -------------------------------------------------------------------------
    with open(json_path, "r") as f:
        config = json.load(f)

    # -------------------------------------------------------------------------
    # 2) EXTRACT PARAMETER TABLES
    # -------------------------------------------------------------------------
    parameter_tables, extract_tasks_resources_warning = extract_parameters(
        config,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
        seed=seed
    )

    # Write tasks-resources warning to file (if any)
    # -------------------------------------------------------------------------
    warning_path = os.path.join(simulation_results_folder, "extract_tasks_resources_warning.txt")

    if extract_tasks_resources_warning:
        n_fixed = extract_tasks_resources_warning.get("n_fixed", 0)
        total = extract_tasks_resources_warning.get("total", 0)
        pct_fixed = extract_tasks_resources_warning.get("pct_fixed", 0.0)

        warning_text = (
            "TASK–RESOURCE PARAMETER EXTRACTION WARNING\n"
            "-----------------------------------------\n"
            f"Total task–resource distributions: {total}\n"
            f"Fixed distributions ignored:       {n_fixed}\n"
            f"Percentage fixed:                  {pct_fixed:.2f}%\n\n"
            "Note: Fixed ('fix') task–resource distributions are excluded "
            "from sensitivity analysis because they contain no stochastic variability.\n"
        )

        with open(warning_path, "w") as f:
            f.write(warning_text)

        print(f"[extract_parameters] Warning written to {warning_path}")
    else:
        # Still create an empty file for transparency (optional)
        with open(warning_path, "w") as f:
            f.write("No task–resource warnings.\n")

    merged_parameters, problem, samples = run_sampling(
        parameter_tables,
        is_sobol=is_sobol,
        is_groups=is_groups,
        n_samples=n_samples,
        calc_second_order=calc_second_order,
        n_trajectories=n_trajectories,
        num_levels=num_levels,
        seed=seed,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
    )

    converted_samples = convert_samples(
        samples=samples,
        merged_parameters=merged_parameters,
        parameter_tables=parameter_tables,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers
    )

    write_all_samples_to_json_files(
        data=config,
        samples=samples,
        is_sobol=is_sobol,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
        gateways=parameter_tables.get("gateways"),
        gateways_converted=converted_samples.get("gateways"),
        tasks_resources=parameter_tables.get("tasks_resources"),
        tasks_resources_converted=converted_samples.get("tasks_resources"),
        base_calendar=parameter_tables.get("base_calendar"),
        arrival_calendar_converted=converted_samples.get("arrival_calendar"),
        resource_calendars=parameter_tables.get("resource_calendars"),
        resource_calendars_converted=converted_samples.get("resource_calendars"),
        arrival_distribution_converted=converted_samples.get("arrival_distribution"),
        resource_numbers=parameter_tables.get("resource_numbers"),
        resource_numbers_converted=converted_samples.get("resource_numbers"),
        sobol_chunk_size=n_samples,
        morris_chunk_size=n_trajectories,
        simulation_results_folder=simulation_results_folder,
    )
    
    run_simulation(
        is_sobol=is_sobol,
        problem=problem,
        bpmn_path=bpmn_path,
        mc_runs=mc_runs,
        cases_list=cases_list,
        simulation_results_folder=simulation_results_folder,
        samples=samples,
        num_levels=num_levels,
        calc_second_order=calc_second_order,
        seed=seed,
    )

    # -------------------------------------------------------------------------
    # 3) RUN BASE PROCESS SIMULATION (Prosimos)
    # -------------------------------------------------------------------------
    START_ISO = "2026-02-18T00:00:00+02:00"

    result = _run_simulation(
        bpmn_path=bpmn_path,
        json_path=json_path,
        total_cases=100,
        starting_at=START_ISO,
        stat_out_path=None,
        log_out_path=None,
    )

    process_kpi, task_kpi, resource_kpi, started, ended = result[0][:5]
    max_cycle_time = float(process_kpi.cycle_time.max)

    return {
        "status": "success",
        "max_cycle_time": max_cycle_time
    }
