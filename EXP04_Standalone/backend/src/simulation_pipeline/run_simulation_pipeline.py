from typing import Dict, Any
from pathlib import Path
import numpy as np
import json
import os
import warnings

from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.extract_parameters.write_distributions_warning_files import write_tasks_resources_warning_file
from src.simulation_pipeline.extract_parameters.write_distributions_warning_files import write_arrival_distribution_warning_file
from src.simulation_pipeline.sampling.run_sampling import run_sampling
from src.simulation_pipeline.sampling.design_validation import (
    assert_sampling_design_matches,
)
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.convert_samples.write_converted_samples import write_all_samples_to_json_files
from src.simulation_pipeline.simulation.simulate_samples import simulate_samples
from src.simulation_pipeline.configuration_g import (
    ConfigurationGMagnitudes,
    calendar_feasibility_diagnostics,
    grouped_morris_step_delta,
)
from src.simulation_pipeline.convert_samples.convert_resource_numbers_g import (
    resource_quantity_diagnostics,
)


def run_simulation_pipeline(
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
    replication_runs: int,
    cases_list: list[int],
    simulation_results_folder: str,
    seed: int | None = None,
    calendar_seed: int | None = None,
    simulation_seed: int | None = None,
    simulator: str = "prosimos",
    configuration_mode: str = "G",
    configuration_g: Dict[str, Any] | ConfigurationGMagnitudes | None = None,
    generate_only: bool = False,
    expected_sampling_design_path: str | None = None,
    gateway_reference_morris_delta: float | None = None,
    resume_completed_chunks: bool = False,
    completion_diagnostics: bool = False,
    n_jobs: int = 1,
    recovery_context: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """
    Orchestrate sampling, parameter conversion, JSON generation, and process simulation.

    This high-level driver function performs the full pipeline:
      1. Validates the sensitivity-analysis configuration (within / between groups).
      2. Loads the base JSON configuration.
      3. Extracts parameter tables from the JSON according to selected dimensions
         (gateways, arrival distribution, arrival calendar, task–resources,
          resource calendars, resource numbers).
      4. Writes any extraction warnings (task–resources, arrival distribution)
         to dedicated text files in the results folder.
      5. Runs the sampling procedure (Sobol or Morris) and builds the SALib
         `problem` definition and sample matrix.
      6. Converts sampled uniforms into domain-specific values (probabilities,
         distributions, calendars, counts).
      7. Writes all sampled configurations to chunked JSON files for simulation.
      8. Runs Prosimos 2.0.6 on the sampled configurations
         and the base BPMN/JSON.
      9. Returns a small summary dict containing the maximum cycle time.

    Parameters
    ----------
    bpmn_path : str
        Path to the BPMN model file used by the simulator.
    json_path : str
        Path to the base JSON configuration file for the process.
    is_sobol : bool
        If True, use Sobol (global) sensitivity analysis; if False, use
        Morris (local) sensitivity analysis.
    is_groups : bool
        If True, run a between-groups design (at least two dimensions
        must be active). If False, run a within-group design (exactly
        one dimension must be active).
    is_gateway : bool
        Include gateway branching probabilities in the sensitivity analysis.
    is_arrival_distribution : bool
        Include arrival time distribution parameters in the sensitivity analysis.
    is_arrival_calendar : bool
        Include arrival-time calendar parameters (global arrival slots) in SA.
    is_tasks_resources : bool
        Include task–resource distribution parameters in the analysis.
    is_resource_calendars : bool
        Include resource calendar parameters (per-resource schedules).
    is_resource_numbers : bool
        Include resource-number parameters (resource amounts).
    n_samples : int or None, optional
        Number of Sobol samples (for global SA). Ignored for Morris.
    calc_second_order : bool, optional
        If True, request second-order Sobol indices during sampling/analysis.
    n_trajectories : int or None, optional
        Number of trajectories for Morris (local) SA. Ignored for Sobol.
    num_levels : int or None, optional
        Number of levels for Morris sampling (e.g. 4, 6, 8). May also be
        passed on to downstream SA routines.
    replication_runs : int
        Number of replication runs per configuration in the simulation.
    cases_list : list[int]
        List of case counts to simulate (e.g. [100, 500, 1000]) for the
        SA simulation part.
    simulation_results_folder : str
        Target directory where all outputs (user_config, warnings, sampled
        JSON files, simulation outputs) will be written. Must not exist
        beforehand.
    seed : int or None, optional
        Sampling seed. Also used for calendar peeling when calendar_seed is None.
    calendar_seed : int or None, optional
        Separate calendar-peeling seed. None retains the legacy use of seed.
    simulation_seed : int or None, optional
        Root Prosimos seed. Replication ``i`` uses ``simulation_seed + i - 1``
        across every configuration in that run.
    simulator : str, optional
        Prosimos 2.0.6 is the supported simulator.
    configuration_mode : str, optional
        Must be "G"; this standalone package does not expose legacy modes.
    configuration_g : dict or ConfigurationGMagnitudes, optional
        Required independent TRD, AD, RC, AC, gateway, and resource-quantity
        settings when configuration_mode is "G".
    generate_only : bool, optional
        If True, write sampled configurations and the sampling design without
        invoking the simulator.
    expected_sampling_design_path : str or None, optional
        If provided, require the regenerated sampling problem and sample matrix
        to exactly match the persisted design before converting configurations
        or invoking the simulator.
    gateway_reference_morris_delta : float or None, optional
        Morris gateway step used to calibrate Configuration G's ILR scale.
        Required for Configuration G Sobol sampling and sourced from the
        persisted reference Morris design.
    resume_completed_chunks : bool, optional
        If True, skip simulation chunks whose checkpoint and complete process
        KPI output match the current configurations and replication seed.
    n_jobs : int, optional
        Positive maximum worker count for configuration generation and simulation.

    Returns
    -------
    Dict[str, Any]
        A summary dictionary with at least:
        {
            "status": "success",
            "max_cycle_time": float  # maximum cycle time from the base run
        }
        If the results folder already exists or the SA configuration is
        invalid, a ValueError is raised instead of returning.
    """

    if configuration_mode.lower() != "g":
        raise ValueError(
            "This standalone package implements Configuration G only."
        )
    configuration_mode = "G"
    if simulator.lower() != "prosimos":
        raise ValueError(
            "This standalone Configuration G package supports Prosimos 2.0.6 only."
        )
    if isinstance(n_jobs, bool) or not isinstance(n_jobs, int) or n_jobs < 1:
        raise ValueError("n_jobs must be a positive integer.")

    if calendar_seed is not None and (
        isinstance(calendar_seed, bool)
        or not isinstance(calendar_seed, int)
        or calendar_seed < 0
    ):
        raise ValueError("calendar_seed must be a nonnegative integer or None.")
    effective_calendar_seed = seed if calendar_seed is None else calendar_seed

    if (
        isinstance(replication_runs, bool)
        or not isinstance(replication_runs, int)
        or replication_runs < 1
    ):
        raise ValueError("replication_runs must be a positive integer.")

    if simulation_seed is not None:
        if (
            isinstance(simulation_seed, bool)
            or not isinstance(simulation_seed, int)
            or simulation_seed < 0
            or simulation_seed + replication_runs - 1 > 2**32 - 1
        ):
            raise ValueError(
                "simulation_seed must be a nonnegative integer that leaves "
                "room for all replication seeds within NumPy's uint32 range."
            )

    g_magnitudes = None
    if configuration_mode == "G":
        if configuration_g is None:
            raise ValueError(
                "Configuration G requires explicit perturbation settings for all six groups."
            )
        if not isinstance(configuration_g, ConfigurationGMagnitudes):
            configuration_g = ConfigurationGMagnitudes.from_mapping(configuration_g)
        g_magnitudes = configuration_g
        if (
            not is_groups
            or not is_tasks_resources
            or not is_arrival_distribution
            or not is_arrival_calendar
            or not is_resource_calendars
            or not is_resource_numbers
        ):
            raise ValueError(
                "Configuration G requires grouped sampling with TRD, AD, "
                "RC, AC, and resource numbers enabled."
            )
        if not is_gateway and is_sobol and calc_second_order:
            raise ValueError("Gateway Sobol projection supports first/total order only.")
        if is_sobol and gateway_reference_morris_delta is None:
            raise ValueError(
                "Configuration G Sobol sampling requires the persisted reference "
                "Morris gateway step."
            )
        if gateway_reference_morris_delta is not None and (
            not np.isfinite(gateway_reference_morris_delta)
            or gateway_reference_morris_delta <= 0.0
        ):
            raise ValueError(
                "gateway_reference_morris_delta must be finite and positive."
            )
    elif gateway_reference_morris_delta is not None:
        raise ValueError(
            "gateway_reference_morris_delta is only valid for Configuration G."
        )

    # --- Ensure results folder is unique and create it ---
    # Create the results folder (with exist_ok=True to allow creation)
    os.makedirs(simulation_results_folder, exist_ok=True)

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
        "replication_runs": replication_runs,
        "cases_list": cases_list,
        "simulation_results_folder": simulation_results_folder,
        "seed": seed,
        "calendar_seed": calendar_seed,
        "effective_calendar_seed": effective_calendar_seed,
        "simulation_seed": simulation_seed,
        "configuration_mode": configuration_mode,
        "configuration_g": (
            g_magnitudes.to_dict() if g_magnitudes is not None else None
        ),
        "generate_only": generate_only,
        "expected_sampling_design_path": expected_sampling_design_path,
        "resume_completed_chunks": resume_completed_chunks,
        "completion_diagnostics": completion_diagnostics,
        "n_jobs": n_jobs,
    }
    if gateway_reference_morris_delta is not None:
        user_config["gateway_reference_morris_delta"] = (
            gateway_reference_morris_delta
        )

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
    parameter_tables, extract_tasks_resources_warning, extract_arrival_distribution_warning = extract_parameters(
        config,
        bpmn_path=bpmn_path,
        is_gateway=True,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
        seed=effective_calendar_seed,
        include_fixed_task_distributions=(g_magnitudes is not None),
        include_fixed_arrival_distribution=(g_magnitudes is not None),
    )

    # Write tasks-resources and arrival-distribution warnings to files (if any)
    # -------------------------------------------------------------------------
    if extract_tasks_resources_warning:
        warning_path_tr = Path(simulation_results_folder) / "extract_tasks_resources_warning.txt"
        write_tasks_resources_warning_file(extract_tasks_resources_warning, warning_path_tr)
    if extract_arrival_distribution_warning:
        warning_path_ad = Path(simulation_results_folder) / "extract_arrival_distribution_warning.txt"
        write_arrival_distribution_warning_file(extract_arrival_distribution_warning, warning_path_ad)

    merged_parameters, problem, sensitivity_analysis_samples, simulation_samples = run_sampling(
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
        configuration_mode=configuration_mode,
        configuration_g=g_magnitudes,
    )

    if expected_sampling_design_path is not None:
        assert_sampling_design_matches(
            problem,
            sensitivity_analysis_samples,
            expected_sampling_design_path,
        )

    morris_delta = 0.6
    if g_magnitudes is not None:
        if is_sobol:
            if gateway_reference_morris_delta is None:
                raise ValueError(
                    "Configuration G Sobol sampling requires the persisted "
                    "reference Morris gateway step."
                )
            morris_delta = float(gateway_reference_morris_delta)
        elif is_gateway:
            morris_delta = grouped_morris_step_delta(
                sensitivity_analysis_samples,
                problem,
                "Gateways",
            )

    converted_samples = convert_samples(
        samples=simulation_samples,
        merged_parameters=merged_parameters,
        parameter_tables=parameter_tables,
        is_gateway=is_gateway,
        is_arrival_distribution=is_arrival_distribution,
        is_arrival_calendar=is_arrival_calendar,
        is_tasks_resources=is_tasks_resources,
        is_resource_calendars=is_resource_calendars,
        is_resource_numbers=is_resource_numbers,
        configuration_mode=configuration_mode,
        configuration_g=g_magnitudes,
        morris_delta=morris_delta,
        calendar_rescaling_mode="corrected",
        calendar_rounding_mode="ceiling",
    )

    calendar_diagnostics = {
        "configuration_mode": "G",
        "gateway_scale_calibration": {
            "reference_morris_delta": morris_delta,
            "aitchison_step": g_magnitudes.gateway_aitchison_step,
            "ilr_scale_coefficient": (
                g_magnitudes.gateway_aitchison_step / morris_delta
            ),
        } if is_gateway else None,
        "calendar_diagnostics": {
            "arrival": calendar_feasibility_diagnostics(
                parameter_tables["arrival_calendar"],
                converted_samples["arrival_calendar"],
                "Arrival Calendar",
            ),
            "resources": calendar_feasibility_diagnostics(
                parameter_tables["resource_calendars"],
                converted_samples["resource_calendars"],
                "Resource Calendars",
            ),
        },
        "resource_quantity_diagnostics": resource_quantity_diagnostics(
            resource_numbers=parameter_tables["resource_numbers"],
            resource_numbers_converted=converted_samples["resource_numbers"],
            resource_calendars=parameter_tables["resource_calendars"],
            resource_calendars_converted=converted_samples[
                "resource_calendars"
            ],
            base_calendar=parameter_tables["base_calendar"],
            max_increase=g_magnitudes.resource_quantity_f,
            allocation_seed=g_magnitudes.resource_allocation_seed,
            num_levels=num_levels or 6,
        ),
    }
    diagnostics_path = (
        Path(simulation_results_folder) / "configuration_g_diagnostics.json"
    )
    diagnostics_path.write_text(
        json.dumps(calendar_diagnostics, indent=2),
        encoding="utf-8",
    )
    insufficient = [
        calendar["name"]
        for group in calendar_diagnostics["calendar_diagnostics"].values()
        for calendar in group["calendars"]
        if calendar["status"] != "adequate"
    ]
    if insufficient:
        warnings.warn(
            "Configuration G calendar perturbations have fewer than two "
            "distinct reduced integer levels for: "
            f"{insufficient}. See {diagnostics_path} for details.",
            RuntimeWarning,
            stacklevel=2,
        )
    resource_diagnostics = calendar_diagnostics[
        "resource_quantity_diagnostics"
    ]
    if resource_diagnostics["insufficient_integer_levels"]:
        warnings.warn(
            "Configuration G resource-quantity perturbations realize "
            f"{resource_diagnostics['realized_level_count']} distinct total "
            f"amount levels; {resource_diagnostics['required_morris_levels']} "
            "were requested. See "
            f"{diagnostics_path} for details.",
            RuntimeWarning,
            stacklevel=2,
        )

    write_all_samples_to_json_files(
        data=config,
        samples=simulation_samples,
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
        arrival_distribution=parameter_tables.get("arrival_distribution"),
        duration_distribution_mode="scale",
        resource_numbers=parameter_tables.get("resource_numbers"),
        resource_numbers_converted=converted_samples.get("resource_numbers"),
        sobol_chunk_size=n_samples,
        morris_chunk_size=n_trajectories,
        simulation_results_folder=simulation_results_folder,
        n_jobs=n_jobs,
    )

    if generate_only:
        sensitivity_input_folder = Path(simulation_results_folder) / "sensitivity_analysis_inputs"
        sensitivity_input_folder.mkdir(parents=True, exist_ok=True)
        if configuration_mode == "G" and is_sobol:
            expected_total_samples = int(sensitivity_analysis_samples.shape[0])
            gateway_scale_coefficient = (
                g_magnitudes.gateway_aitchison_step / morris_delta
            )
            sampling_design_path = (
                sensitivity_input_folder / "sampling_design.json"
            )
            with sampling_design_path.open("w", encoding="utf-8") as f:
                json.dump(
                    {
                        "problem": problem,
                        "samples": sensitivity_analysis_samples.tolist(),
                    },
                    f,
                    indent=2,
                )
            sa_config = {
                "is_sobol": True,
                "is_groups": is_groups,
                "cases_list": cases_list,
                "problem": problem,
                "calc_second_order": calc_second_order,
                "samples": None,
                "num_levels": None,
                "seed": seed,
                "simulation_seed": simulation_seed,
                "conf_level": None,
                "expected_total_samples": expected_total_samples,
                "sampling_design_path": str(sampling_design_path),
                "configuration_mode": configuration_mode,
                "configuration_g": g_magnitudes.to_dict(),
                "gateway_reference_morris_delta": morris_delta,
                "gateway_ilr_scale_coefficient": gateway_scale_coefficient,
            }
        else:
            sa_config = {
                "is_sobol": False,
                "is_groups": is_groups,
                "cases_list": cases_list,
                "problem": problem,
                "calc_second_order": None,
                "samples": sensitivity_analysis_samples.tolist(),
                "num_levels": num_levels,
                "seed": seed,
                "simulation_seed": simulation_seed,
                "conf_level": 0.95,
                "expected_total_samples": int(sensitivity_analysis_samples.shape[0]),
            }
        with (sensitivity_input_folder / "sa_config.json").open("w") as f:
            json.dump(sa_config, f, indent=2)
        return (
            "Configuration generation completed without running simulations. "
            f"Sampled JSON files and sampling design were written to "
            f"'{simulation_results_folder}'."
        )
    
    simulate_samples(
        is_sobol=is_sobol,
        is_groups=is_groups,
        problem=problem,
        bpmn_path=bpmn_path,
        replication_runs=replication_runs,
        cases_list=cases_list,
        simulation_results_folder=simulation_results_folder,
        samples=sensitivity_analysis_samples,
        num_levels=num_levels,
        calc_second_order=calc_second_order,
        seed=seed,
        simulation_seed=simulation_seed,
        simulator="prosimos",
        resume_completed_chunks=resume_completed_chunks,
        completion_diagnostics=completion_diagnostics,
        n_jobs=n_jobs,
        recovery_context=recovery_context,
    )

    return (
        "The sampling and simulation pipeline has completed successfully. "
        f"All results have been written to the directory "
        f"'{simulation_results_folder}'."
    )
