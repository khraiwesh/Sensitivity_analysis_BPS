"""Generation-only helpers for EXP04 individual-parameter designs."""

from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Sequence

import numpy as np
import pandas as pd
from SALib.sample import morris as salib_morris

from src.simulation_pipeline.configuration_g import (
    ConfigurationGMagnitudes,
    gateway_balance_parameter_rows,
)
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.convert_samples.restriction_utils import (
    achievable_levels,
    retained_fraction_corrected,
    scale_distribution_params,
)
from src.simulation_pipeline.convert_samples.write_converted_samples import (
    apply_sampled_values,
)
from src.simulation_pipeline.extract_parameters.extract_parameters import (
    extract_parameters,
)


SUPPORTED_DATASETS = ("ACR", "BPIC_2012", "BPIC_2017", "Sepsis")
GROUP_LABELS = {
    "TRD": "Tasks and Resources Distributions",
    "RC": "Resource Calendars",
    "GW": "Gateways",
    "AD": "Arrival Distribution",
    "AC": "Arrival Calendar",
    "RN": "Resource Numbers",
}
_GROUP_TABLES = {
    "TRD": "tasks_resources",
    "RC": "resource_calendars",
    "GW": "gateways",
    "AD": "arrival_distribution",
    "AC": "arrival_calendar",
}
_BOUNDS = (0.05, 0.95)
_MAX_RN_CAPACITY_INCREASE = 0.2
_TRD_ELIGIBILITY_POLICY = (
    "retain-only-parameters-changed-by-configuration-g-scale-v1"
)
MORRIS_LEVELS = 4
MORRIS_SEEDS = (100, 200, 300)
MORRIS_TRAJECTORY_SIZES = (16, 32, 64, 128)
_KPI_NAMES = ("ACT", "APT", "AWT")


@dataclass(frozen=True)
class IndividualMorrisDesign:
    dataset: str
    group: str
    label: str
    seed: int
    calendar_seed: int
    n_trajectories: int
    num_levels: int
    parameters: pd.DataFrame
    parameter_tables: dict[str, Any]
    problem: dict[str, Any]
    samples: np.ndarray
    morris_delta: float
    configuration_g: ConfigurationGMagnitudes
    excluded_parameters: tuple[dict[str, Any], ...]
    calendar_diagnostics: dict[str, Any] | None
    extraction_warnings: dict[str, Any]

    @property
    def configuration_count(self) -> int:
        return int(self.samples.shape[0])


def _normalize_group(group: str) -> str:
    if group in GROUP_LABELS:
        return group
    for abbreviation, label in GROUP_LABELS.items():
        if group == label:
            return abbreviation
    raise ValueError(f"Unsupported EXP04 individual group: {group!r}.")


def individual_analysis_method(group: str) -> str:
    """Return the appropriate individual-level method for a selected group."""
    normalized = _normalize_group(group)
    if normalized == "RN":
        return "paired_capacity_intervention"
    return "conditional_individual_morris"


def hierarchical_group_analysis_plan(groups: Sequence[str]) -> list[dict[str, Any]]:
    """Map selected screening groups to reusable individual-analysis outputs."""
    normalized = [_normalize_group(group) for group in groups]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Selected hierarchical groups must be unique.")
    return [
        {
            "group": group,
            "group_label": GROUP_LABELS[group],
            "analysis_method": individual_analysis_method(group),
            "morris_indices_applicable": group != "RN",
            "reference_results_reusable_offline": True,
        }
        for group in normalized
    ]


def _fingerprint_context(
    model_fingerprint: dict[str, str] | None,
) -> dict[str, str] | None:
    if model_fingerprint is None:
        return None
    required = {"json_sha256", "bpmn_sha256"}
    if set(model_fingerprint) != required or any(
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value.lower())
        for value in model_fingerprint.values()
    ):
        raise ValueError(
            "Model fingerprint must contain lowercase or uppercase JSON and BPMN "
            "SHA-256 values."
        )
    return {key: model_fingerprint[key].lower() for key in sorted(required)}


def _stable_key(prefix: str, context: dict[str, Any]) -> str:
    encoded = json.dumps(context, sort_keys=True, separators=(",", ":")).encode()
    return f"{prefix}:{hashlib.sha256(encoded).hexdigest()}"


def _validate_dataset(dataset: str) -> None:
    if dataset not in SUPPORTED_DATASETS:
        raise ValueError(
            f"EXP04 supports only {', '.join(SUPPORTED_DATASETS)}; "
            f"received {dataset!r}."
        )


def extract_exp04_parameters(
    data: dict[str, Any],
    *,
    bpmn_path: str | Path,
    calendar_seed: int,
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Extract all groups so unselected groups can remain at source baseline."""
    if (
        isinstance(calendar_seed, bool)
        or not isinstance(calendar_seed, int)
        or calendar_seed < 0
    ):
        raise ValueError("calendar_seed must be a nonnegative integer.")
    tables, task_warning, arrival_warning = extract_parameters(
        data,
        bpmn_path=str(bpmn_path),
        is_gateway=True,
        is_arrival_distribution=True,
        is_arrival_calendar=True,
        is_tasks_resources=True,
        is_resource_calendars=True,
        is_resource_numbers=True,
        seed=calendar_seed,
        include_fixed_task_distributions=True,
        include_fixed_arrival_distribution=True,
    )
    return tables, {
        "tasks_resources": task_warning,
        "arrival_distribution": arrival_warning,
    }


def _calendar_parameter_table(
    group: str,
    parameter_tables: dict[str, Any],
    configuration_g: ConfigurationGMagnitudes,
) -> tuple[pd.DataFrame, tuple[dict[str, Any], ...]]:
    table_key = _GROUP_TABLES[group]
    table = parameter_tables.get(table_key)
    if table is None or table.empty:
        raise ValueError(f"No extracted parameters are available for group {group}.")

    if group not in ("RC", "AC"):
        return table.copy().reset_index(drop=True), ()

    min_fraction = 1.0 - (
        configuration_g.rc_f if group == "RC" else configuration_g.ac_f
    )
    eligible_names = []
    excluded = []
    for row in table.itertuples(index=False):
        baseline_hours = int(row.working_hours)
        levels = achievable_levels(baseline_hours, min_fraction)
        if len(levels) >= 2:
            eligible_names.append(str(row.name))
        else:
            excluded.append(
                {
                    "parameter_id": str(row.name),
                    "reason": "fewer than two achievable integer calendar sizes",
                    "baseline_slots": baseline_hours,
                    "minimum_retained_fraction": min_fraction,
                    "achievable_levels": levels,
                }
            )
    selected = table.loc[table["name"].astype(str).isin(eligible_names)].copy()
    if selected.empty:
        raise ValueError(
            f"Group {group} has no calendar with two achievable sizes under "
            f"the Configuration G range [retained fraction {min_fraction}, 1]."
        )
    return selected.reset_index(drop=True), tuple(excluded)


def _trd_parameter_table(
    parameter_tables: dict[str, Any],
    configuration_g: ConfigurationGMagnitudes,
) -> tuple[pd.DataFrame, tuple[dict[str, Any], ...]]:
    table = parameter_tables.get("tasks_resources")
    if table is None or table.empty:
        raise ValueError("No extracted parameters are available for group TRD.")

    theta_hi = 1.0 + configuration_g.trd_f / 2.0
    active_names = []
    excluded = []
    parameter_columns = [f"parameter_{index}" for index in range(1, 5)]
    for row in table.itertuples(index=False):
        parameters = [
            float(value)
            for value in (getattr(row, column) for column in parameter_columns)
            if pd.notna(value)
        ]
        distribution_name = str(row.distribution_name)
        scaled_parameters = scale_distribution_params(
            distribution_name, parameters, theta_hi
        )
        if not np.array_equal(
            np.asarray(parameters, dtype=float),
            np.asarray(scaled_parameters, dtype=float),
        ):
            active_names.append(str(row.name))
            continue

        reason = (
            "zero fixed duration is unchanged by multiplicative "
            "Configuration G scaling"
            if distribution_name.lower() == "fix"
            and len(parameters) == 1
            and parameters[0] == 0.0
            else "Configuration G scaling leaves distribution parameters unchanged"
        )
        excluded.append(
            {
                "parameter_id": str(row.name),
                "task_id": str(row.task_id),
                "resource_id": str(row.resource_id),
                "distribution_name": distribution_name,
                "baseline_parameters": parameters,
                "reason": reason,
            }
        )

    selected = table.loc[table["name"].astype(str).isin(active_names)].copy()
    if selected.empty:
        raise ValueError(
            "Group TRD has no parameters that change under Configuration G scaling."
        )
    return selected.reset_index(drop=True), tuple(excluded)


def _selected_parameters(
    group: str,
    parameter_tables: dict[str, Any],
    configuration_g: ConfigurationGMagnitudes,
) -> tuple[pd.DataFrame, tuple[dict[str, Any], ...]]:
    if group == "GW":
        parameters = gateway_balance_parameter_rows(parameter_tables["gateways"])
        excluded: tuple[dict[str, Any], ...] = ()
    elif group == "TRD":
        parameters, excluded = _trd_parameter_table(
            parameter_tables, configuration_g
        )
    else:
        parameters, excluded = _calendar_parameter_table(
            group, parameter_tables, configuration_g
        )

    if group != "GW":
        parameters = parameters.loc[:, ["name", "type"]].copy()

    if parameters.empty:
        raise ValueError(f"Group {group} has no eligible individual parameters.")
    parameters["name"] = parameters["name"].astype(str)
    if parameters["name"].duplicated().any():
        duplicates = parameters.loc[
            parameters["name"].duplicated(keep=False), "name"
        ].tolist()
        raise ValueError(f"Group {group} has duplicate parameter IDs: {duplicates}.")
    parameters["groups"] = parameters["name"]
    return parameters.reset_index(drop=True), excluded


def individual_parameter_inventory(
    parameter_tables: dict[str, Any],
    configuration_g: ConfigurationGMagnitudes | dict[str, Any],
) -> dict[str, Any]:
    """Summarize total and perturbable individual parameters by EXP04 group."""
    if isinstance(configuration_g, dict):
        configuration_g = ConfigurationGMagnitudes.from_mapping(configuration_g)

    trd, trd_excluded = _trd_parameter_table(parameter_tables, configuration_g)
    trd_table = parameter_tables["tasks_resources"]
    gateway_rows = parameter_tables["gateways"]
    gateway_factors = gateway_balance_parameter_rows(gateway_rows)
    inventory = {
        "TRD": {
            "total_parameters": len(trd_table),
            "eligible_parameters": len(trd),
            "fixed_distribution_count": int(
                trd_table["distribution_name"].astype(str).str.lower().eq("fix").sum()
            ),
            "eligible_fixed_distribution_count": int(
                trd["distribution_name"].astype(str).str.lower().eq("fix").sum()
            ),
            "excluded_parameter_count": len(trd_excluded),
            "excluded_parameters": list(trd_excluded),
            "distribution_families": {
                str(family): int(count)
                for family, count in trd_table["distribution_name"]
                .astype(str)
                .value_counts()
                .sort_index()
                .items()
            },
        },
        "RC": {
            "total_parameters": len(parameter_tables["resource_calendars"]),
            "eligible_parameters": 0,
            "frozen_parameters": 0,
        },
        "GW": {
            "total_branch_rows": len(gateway_rows),
            "gateway_compositions": int(
                gateway_rows["gateway_id"].nunique(dropna=False)
            ),
            "eligible_parameters": len(gateway_factors),
            "structural_zero_branch_rows": int(
                pd.to_numeric(gateway_rows["value"], errors="coerce").eq(0.0).sum()
            ),
        },
        "AD": {
            "total_parameters": len(parameter_tables["arrival_distribution"]),
            "eligible_parameters": len(parameter_tables["arrival_distribution"]),
            "fixed_distribution_count": int(
                parameter_tables["arrival_distribution"]["distribution_name"]
                .astype(str)
                .str.lower()
                .eq("fix")
                .sum()
            ),
        },
        "AC": {
            "total_parameters": len(parameter_tables["arrival_calendar"]),
            "eligible_parameters": 0,
            "frozen_parameters": 0,
        },
        "RN": {
            "total_parameters": len(parameter_tables["resource_numbers"]),
            "eligible_parameters": len(parameter_tables["resource_numbers"]),
            "baseline_amounts": sorted(
                pd.to_numeric(
                    parameter_tables["resource_numbers"]["baseline_amount"],
                    errors="coerce",
                )
                .dropna()
                .astype(int)
                .unique()
                .tolist()
            ),
        },
    }

    for group in ("RC", "AC"):
        table, excluded = _selected_parameters(
            group, parameter_tables, configuration_g
        )
        inventory[group]["eligible_parameters"] = len(table)
        inventory[group]["frozen_parameters"] = len(excluded)
    return inventory


def validate_individual_morris_design(
    samples: np.ndarray,
    problem: dict[str, Any],
    *,
    n_trajectories: int,
    num_levels: int = MORRIS_LEVELS,
) -> float:
    """Validate trajectory shape, bounds, and one-factor elementary steps."""
    dimension = int(problem.get("num_vars", 0))
    expected_shape = (n_trajectories * (dimension + 1), dimension)
    if dimension < 1 or samples.shape != expected_shape:
        raise ValueError(
            f"Morris design has shape {samples.shape}, expected {expected_shape}."
        )
    names = problem.get("names", [])
    groups = problem.get("groups", [])
    bounds = problem.get("bounds", [])
    if len(names) != dimension or len(set(names)) != dimension:
        raise ValueError("Morris parameter names must be unique and match num_vars.")
    if len(groups) != dimension or len(set(groups)) != dimension:
        raise ValueError("Every individual Morris factor must have a unique group.")
    if len(bounds) != dimension or any(
        list(bound) != list(_BOUNDS) for bound in bounds
    ):
        raise ValueError(f"Individual Morris bounds must all be {_BOUNDS}.")
    if np.any(samples < _BOUNDS[0] - 1e-12) or np.any(samples > _BOUNDS[1] + 1e-12):
        raise ValueError(f"Morris samples must remain inside {_BOUNDS}.")

    expected_delta = (_BOUNDS[1] - _BOUNDS[0]) * num_levels / (
        2.0 * (num_levels - 1)
    )
    trajectories = samples.reshape(n_trajectories, dimension + 1, dimension)
    for trajectory_index, trajectory in enumerate(trajectories):
        changes = np.diff(trajectory, axis=0)
        changed_mask = np.abs(changes) > 1e-12
        if not np.all(changed_mask.sum(axis=1) == 1):
            raise ValueError(
                f"Trajectory {trajectory_index} has an edge that changes "
                "other than exactly one individual factor."
            )
        if not np.array_equal(
            changed_mask.sum(axis=0), np.ones(dimension, dtype=int)
        ):
            raise ValueError(
                f"Trajectory {trajectory_index} does not change each factor "
                "exactly once."
            )
        step_sizes = np.abs(changes[changed_mask])
        if not np.allclose(step_sizes, expected_delta, rtol=0.0, atol=1e-12):
            raise ValueError(
                f"Trajectory {trajectory_index} has invalid elementary-step sizes."
            )
    return float(expected_delta)


def _calendar_diagnostics(
    group: str,
    source_table: pd.DataFrame,
    active_parameters: pd.DataFrame,
    samples: np.ndarray,
    configuration_g: ConfigurationGMagnitudes,
) -> dict[str, Any]:
    min_fraction = 1.0 - (
        configuration_g.rc_f if group == "RC" else configuration_g.ac_f
    )
    column_by_name = {
        str(name): column for column, name in enumerate(active_parameters["name"])
    }
    results = []
    for row in source_table.itertuples(index=False):
        name = str(row.name)
        baseline = int(row.working_hours)
        column = column_by_name.get(name)
        if column is None:
            values = np.asarray([baseline], dtype=int)
            theoretical = achievable_levels(baseline, min_fraction)
            status = "frozen"
        else:
            retained = retained_fraction_corrected(
                samples[:, column], min_retained_fraction=min_fraction
            )
            values = np.ceil(retained * baseline - 1e-9).astype(int)
            values = np.minimum(np.maximum(values, 1), baseline)
            theoretical = achievable_levels(baseline, min_fraction)
            reduced = sorted({int(value) for value in values if value < baseline})
            if not reduced:
                status = "no_reduction_realized"
            elif len(reduced) < 2:
                status = "coarse"
            else:
                status = "adequate"
        results.append(
            {
                "parameter_id": name,
                "baseline_slots": baseline,
                "theoretical_levels": theoretical,
                "realized_levels": sorted({int(value) for value in values}),
                "status": status,
            }
        )
    return {
        "group": group,
        "minimum_retained_fraction": min_fraction,
        "calendar_count": len(results),
        "eligible_count": len(column_by_name),
        "frozen_count": sum(row["status"] == "frozen" for row in results),
        "no_reduction_realized_count": sum(
            row["status"] == "no_reduction_realized" for row in results
        ),
        "coarse_count": sum(row["status"] == "coarse" for row in results),
        "calendars": results,
    }


def build_individual_morris_design(
    *,
    dataset: str,
    group: str,
    data: dict[str, Any],
    bpmn_path: str | Path,
    n_trajectories: int,
    seed: int,
    calendar_seed: int,
    configuration_g: ConfigurationGMagnitudes | dict[str, Any],
    num_levels: int = MORRIS_LEVELS,
    extracted_parameters: tuple[dict[str, pd.DataFrame], dict[str, Any]] | None = None,
) -> IndividualMorrisDesign:
    """Build one conditional, individual-parameter Morris design."""
    _validate_dataset(dataset)
    group = _normalize_group(group)
    if group == "RN":
        raise ValueError(
            "RN uses paired capacity interventions, not Morris sampling."
        )
    if num_levels != MORRIS_LEVELS:
        raise ValueError("EXP04 individual Morris uses exactly four levels.")
    if (
        isinstance(n_trajectories, bool)
        or not isinstance(n_trajectories, int)
        or n_trajectories < 1
    ):
        raise ValueError("n_trajectories must be a positive integer.")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer.")
    if isinstance(configuration_g, dict):
        configuration_g = ConfigurationGMagnitudes.from_mapping(configuration_g)

    if extracted_parameters is None:
        parameter_tables, warnings = extract_exp04_parameters(
            data, bpmn_path=bpmn_path, calendar_seed=calendar_seed
        )
    else:
        parameter_tables, warnings = extracted_parameters
    parameters, excluded = _selected_parameters(
        group, parameter_tables, configuration_g
    )
    parameter_ids = parameters["name"].astype(str).tolist()
    names = [f"exp04_factor_{index + 1:05d}" for index in range(len(parameter_ids))]
    problem = {
        "num_vars": len(names),
        "names": names,
        "bounds": [list(_BOUNDS) for _ in names],
        "groups": [
            f"exp04_parameter_{parameter_id}" for parameter_id in parameter_ids
        ],
    }
    if len(parameter_ids) == 1:
        # SALib's grouped sampler needs at least two groups; retain the edge
        # where the real factor moves in a 2D trajectory and project it to 1D.
        augmented_problem = {
            "num_vars": 2,
            "names": ["exp04_single_factor", "exp04_dummy_factor"],
            "bounds": [list(_BOUNDS), list(_BOUNDS)],
            "groups": ["exp04_single_parameter", "exp04_dummy_parameter"],
        }
        augmented = np.asarray(
            salib_morris.sample(
                augmented_problem,
                N=n_trajectories,
                num_levels=num_levels,
                optimal_trajectories=None,
                local_optimization=False,
                seed=seed,
            ),
            dtype=float,
        ).reshape(n_trajectories, 3, 2)
        single_factor_trajectories = []
        for trajectory in augmented:
            changed_steps = np.flatnonzero(
                np.abs(np.diff(trajectory[:, 0])) > 1e-12
            )
            if len(changed_steps) != 1:
                raise ValueError(
                    "The one-factor Morris projection has an invalid trajectory."
                )
            edge = int(changed_steps[0])
            single_factor_trajectories.append(trajectory[edge : edge + 2, :1])
        samples = np.concatenate(single_factor_trajectories, axis=0)
    else:
        samples = np.asarray(
            salib_morris.sample(
                problem,
                N=n_trajectories,
                num_levels=num_levels,
                optimal_trajectories=None,
                local_optimization=False,
                seed=seed,
            ),
            dtype=float,
        )
    morris_delta = validate_individual_morris_design(
        samples,
        problem,
        n_trajectories=n_trajectories,
        num_levels=num_levels,
    )

    calendar_diagnostics = None
    if group in ("RC", "AC"):
        source_table = parameter_tables[_GROUP_TABLES[group]]
        calendar_diagnostics = _calendar_diagnostics(
            group,
            source_table,
            parameters,
            samples,
            configuration_g,
        )
    return IndividualMorrisDesign(
        dataset=dataset,
        group=group,
        label=GROUP_LABELS[group],
        seed=seed,
        calendar_seed=calendar_seed,
        n_trajectories=n_trajectories,
        num_levels=num_levels,
        parameters=parameters,
        parameter_tables=parameter_tables,
        problem=problem,
        samples=samples,
        morris_delta=morris_delta,
        configuration_g=configuration_g,
        excluded_parameters=excluded,
        calendar_diagnostics=calendar_diagnostics,
        extraction_warnings=warnings,
    )


def _conversion_flags(group: str) -> dict[str, bool]:
    return {
        "is_gateway": group == "GW",
        "is_tasks_resources": group == "TRD",
        "is_arrival_calendar": group == "AC",
        "is_resource_calendars": group == "RC",
        "is_arrival_distribution": group == "AD",
        "is_resource_numbers": False,
    }


def _complete_resource_calendar_values(
    converted: dict[str, pd.DataFrame],
    design: IndividualMorrisDesign,
) -> None:
    if design.group != "RC":
        return
    active_names = set(design.parameters["name"].astype(str))
    baseline = design.parameter_tables["resource_calendars"]
    frozen_rows = []
    for row in baseline.itertuples(index=False):
        if str(row.name) in active_names:
            continue
        frozen_rows.append(
            {
                "name": str(row.name),
                "sample": 0,
                "value": int(row.working_hours),
                "slots": list(row.slots),
            }
        )
    frozen = pd.DataFrame(
        frozen_rows, columns=["name", "sample", "value", "slots"]
    )
    converted["resource_calendars"] = pd.concat(
        [converted["resource_calendars"], frozen], ignore_index=True
    )


def generate_individual_morris_configuration(
    data: dict[str, Any],
    design: IndividualMorrisDesign,
    sample_index: int,
) -> dict[str, Any]:
    """Convert one Morris row and apply only its selected parameter group."""
    if isinstance(sample_index, bool) or not isinstance(sample_index, int):
        raise ValueError("sample_index must be an integer.")
    if sample_index < 0 or sample_index >= design.configuration_count:
        raise IndexError("sample_index is outside the Morris design.")

    flags = _conversion_flags(design.group)
    row_samples = design.samples[sample_index : sample_index + 1]
    converted = convert_samples(
        samples=row_samples,
        merged_parameters=design.parameters,
        parameter_tables=design.parameter_tables,
        **flags,
        configuration_mode="G",
        configuration_g=design.configuration_g,
        morris_delta=design.morris_delta,
        duration_distribution_mode="scale",
        calendar_rescaling_mode="corrected",
        calendar_rounding_mode="ceiling",
    )
    _complete_resource_calendar_values(converted, design)
    return apply_sampled_values(
        data=data,
        **flags,
        gateways=design.parameter_tables.get("gateways"),
        gateways_converted=converted.get("gateways"),
        tasks_resources=design.parameter_tables.get("tasks_resources"),
        tasks_resources_converted=converted.get("tasks_resources"),
        base_calendar=design.parameter_tables.get("base_calendar"),
        arrival_calendar_converted=converted.get("arrival_calendar"),
        resource_calendars=design.parameter_tables.get("resource_calendars"),
        resource_calendars_converted=converted.get("resource_calendars"),
        arrival_distribution_converted=converted.get("arrival_distribution"),
        resource_numbers=design.parameter_tables.get("resource_numbers"),
        resource_numbers_converted=None,
        arrival_distribution=design.parameter_tables.get("arrival_distribution"),
        duration_distribution_mode="scale",
        sample=0,
    )


def iter_individual_morris_configurations(
    data: dict[str, Any],
    design: IndividualMorrisDesign,
) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield configurations lazily to avoid retaining every model copy."""
    for sample_index in range(design.configuration_count):
        yield sample_index, generate_individual_morris_configuration(
            data, design, sample_index
        )


def write_individual_morris_generation(
    output_dir: str | Path,
    data: dict[str, Any],
    design: IndividualMorrisDesign,
    *,
    model_fingerprint: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Write a reusable design and JSON configurations; never runs a simulator."""
    fingerprint = _fingerprint_context(model_fingerprint)
    if fingerprint is None:
        raise ValueError(
            "Writing reusable Morris results requires the JSON and BPMN fingerprints."
        )
    reuse_context = {
        "dataset": design.dataset,
        "model_fingerprint": fingerprint,
        "group": design.group,
        "sampling_seed": design.seed,
        "calendar_seed": design.calendar_seed,
        "num_levels": design.num_levels,
        "n_trajectories": design.n_trajectories,
        "configuration_g": design.configuration_g.to_dict(),
    }
    if design.group == "TRD":
        reuse_context["parameter_eligibility_policy"] = (
            _TRD_ELIGIBILITY_POLICY
        )
        reuse_context["parameter_ids"] = (
            design.parameters["name"].astype(str).tolist()
        )
        reuse_context["excluded_parameter_ids"] = [
            str(parameter["parameter_id"])
            for parameter in design.excluded_parameters
        ]
    reuse_key = _stable_key("EXP04-MORRIS", reuse_context)
    configuration_id_prefix = (
        f"exp04-v2-{design.dataset}-{design.group.lower()}-"
        f"L{design.num_levels}-T{design.n_trajectories}-S{design.seed}-"
        f"{reuse_key.split(':', 1)[1][:12]}"
    )

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    configs_dir = output / "configurations"
    configs_dir.mkdir()
    (output / "problem.json").write_text(
        json.dumps(design.problem, indent=2) + "\n", encoding="utf-8"
    )
    np.savez_compressed(output / "morris_samples.npz", samples=design.samples)

    for sample_index, config in iter_individual_morris_configurations(data, design):
        configuration_id = f"{configuration_id_prefix}-{sample_index:06d}"
        config_path = configs_dir / f"{configuration_id}.json"
        config_path.write_text(
            json.dumps(config, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    manifest = {
        "schema_version": 2,
        "experiment": "EXP04",
        "dataset": design.dataset,
        "group": design.group,
        "group_label": design.label,
        "analysis_method": individual_analysis_method(design.group),
        "morris_indices_applicable": True,
        "seed": design.seed,
        "calendar_seed": design.calendar_seed,
        "num_levels": design.num_levels,
        "n_trajectories": design.n_trajectories,
        "num_vars": int(design.problem["num_vars"]),
        "parameter_ids": design.parameters["name"].astype(str).tolist(),
        "configuration_count": design.configuration_count,
        "morris_delta": design.morris_delta,
        "configuration_g": design.configuration_g.to_dict(),
        "model_fingerprint": fingerprint,
        "conditioned_nonselected_groups": "exact source-model baseline",
        "kpis": list(_KPI_NAMES),
        "excluded_parameters": list(design.excluded_parameters),
        "parameter_eligibility_policy": (
            _TRD_ELIGIBILITY_POLICY
            if design.group == "TRD"
            else "existing-configuration-g-group-specific-eligibility"
        ),
        "configuration_id_prefix": configuration_id_prefix,
        "configuration_id_pattern": "{prefix}-{sample_index:06d}",
        "configuration_filename_pattern": "{configuration_id}.json",
        "calendar_diagnostics": design.calendar_diagnostics,
        "extraction_warnings": design.extraction_warnings,
        "reuse_context": reuse_context,
        "reuse_key": reuse_key,
        "simulation_executed": False,
    }
    manifest_path = output / "generation_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def _validated_simulation_seeds(simulation_seeds: Sequence[int]) -> tuple[int, ...]:
    if isinstance(simulation_seeds, (str, bytes)):
        raise ValueError("At least one independent simulation seed is required.")
    try:
        seed_values = list(simulation_seeds)
    except TypeError as exc:
        raise ValueError(
            "Simulation seeds must be a nonempty sequence of integers."
        ) from exc
    if not seed_values:
        raise ValueError("At least one independent simulation seed is required.")
    seeds = []
    for seed in seed_values:
        if (
            isinstance(seed, bool)
            or not isinstance(seed, (int, np.integer))
            or seed < 0
            or seed > 2**32 - 1
        ):
            raise ValueError("Simulation seeds must be integers in [0, 2**32-1].")
        seeds.append(int(seed))
    if len(set(seeds)) != len(seeds):
        raise ValueError("Simulation seeds must be unique.")
    return tuple(seeds)


def _resource_occurrences(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    occurrences: dict[str, list[dict[str, Any]]] = {}
    for profile in data.get("resource_profiles", []) or []:
        for resource in profile.get("resource_list", []) or []:
            resource_id = str(resource.get("id", ""))
            occurrences.setdefault(resource_id, []).append(resource)
    return occurrences


def resource_number_intervention_manifest(
    *,
    dataset: str,
    resource_numbers: pd.DataFrame,
    simulation_seeds: Sequence[int],
    max_increase: float = 0.2,
    model_fingerprint: dict[str, str] | None = None,
) -> dict[str, Any]:
    _validate_dataset(dataset)
    seeds = _validated_simulation_seeds(simulation_seeds)
    if (
        isinstance(max_increase, bool)
        or not math.isfinite(max_increase)
        or not 0.0 < max_increase <= _MAX_RN_CAPACITY_INCREASE
    ):
        raise ValueError(
            "max_increase must be finite and in (0, 0.2] for EXP04 RN."
        )
    if resource_numbers.empty:
        raise ValueError("No resource-number entries were extracted.")
    required = {"name", "resource_id", "baseline_amount"}
    missing = required.difference(resource_numbers.columns)
    if missing:
        raise ValueError(f"Resource-number table is missing {sorted(missing)}.")
    if resource_numbers["name"].astype(str).duplicated().any():
        raise ValueError("Resource-number parameter IDs must be unique.")
    if resource_numbers["resource_id"].astype(str).duplicated().any():
        raise ValueError("Resource IDs must be unique for individual interventions.")

    amounts = pd.to_numeric(
        resource_numbers["baseline_amount"], errors="coerce"
    ).to_numpy(float)
    if (
        not np.all(np.isfinite(amounts))
        or not np.all(amounts == 1.0)
    ):
        raise ValueError(
            "EXP04 RN interventions require every baseline resource amount to be 1."
        )
    baseline_total = int(amounts.sum())
    max_additions = math.floor(max_increase * baseline_total)
    if max_additions < 1:
        raise ValueError(
            "The 20% capacity limit does not permit a one-instance intervention."
        )
    if 1 > max_additions:
        raise ValueError("An individual intervention would exceed the capacity limit.")
    fingerprint = _fingerprint_context(model_fingerprint)
    configuration_context = {
        "dataset": dataset,
        "model_fingerprint": fingerprint,
        "group": "RN",
        "resource_parameter_ids": resource_numbers["name"].astype(str).tolist(),
        "resource_ids": resource_numbers["resource_id"].astype(str).tolist(),
        "max_increase": float(max_increase),
    }
    result_context = {
        "configuration_set_key": _stable_key(
            "EXP04-RN-CONFIG", configuration_context
        ),
        "simulation_seeds": list(seeds),
    }
    return {
        "schema_version": 1,
        "experiment": "EXP04",
        "dataset": dataset,
        "group": "RN",
        "group_label": GROUP_LABELS["RN"],
        "analysis_method": "paired_capacity_intervention",
        "morris_indices_applicable": False,
        "baseline_total_amount": baseline_total,
        "maximum_additions": max_additions,
        "resource_parameter_count": len(resource_numbers),
        "resource_parameter_ids": resource_numbers["name"].astype(str).tolist(),
        "resource_ids": resource_numbers["resource_id"].astype(str).tolist(),
        "configuration_count": len(resource_numbers) + 1,
        "intervention_count": len(resource_numbers),
        "simulation_seeds": list(seeds),
        "model_fingerprint": fingerprint,
        "configuration_reuse_context": configuration_context,
        "configuration_set_key": _stable_key(
            "EXP04-RN-CONFIG", configuration_context
        ),
        "result_reuse_key": _stable_key("EXP04-RN-RESULT", result_context),
        "shared_baseline_config_id": "baseline",
        "baseline_reuse_rule": "one baseline result per simulation seed, shared across all interventions",
        "kpis": list(_KPI_NAMES),
        "simulation_executed": False,
    }


def iter_resource_number_intervention_configurations(
    data: dict[str, Any],
    resource_numbers: pd.DataFrame,
    *,
    dataset: str,
    simulation_seeds: Sequence[int],
    max_increase: float = 0.2,
) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """Yield the exact baseline and one 1-to-2 resource intervention per entry."""
    manifest = resource_number_intervention_manifest(
        dataset=dataset,
        resource_numbers=resource_numbers,
        simulation_seeds=simulation_seeds,
        max_increase=max_increase,
    )
    occurrences = _resource_occurrences(data)
    rows = resource_numbers.reset_index(drop=True)
    expected_ids = set(rows["resource_id"].astype(str))
    if set(occurrences) != expected_ids:
        raise ValueError(
            "Extracted resource IDs do not exactly match the model resource profiles."
        )
    for resource_id, matches in occurrences.items():
        if len(matches) != 1 or int(matches[0].get("amount", 0)) != 1:
            raise ValueError(
                f"Resource {resource_id!r} must occur once with baseline amount 1."
            )

    baseline = copy.deepcopy(data)
    yield (
        {
            "config_id": "baseline",
            "parameter_id": None,
            "resource_id": None,
            "baseline_config_id": None,
            "analysis_method": "paired_capacity_intervention",
            "simulation_seeds": manifest["simulation_seeds"],
        },
        baseline,
    )

    for row in rows.itertuples(index=False):
        resource_id = str(row.resource_id)
        config = copy.deepcopy(data)
        resource = _resource_occurrences(config)[resource_id][0]
        resource["amount"] = 2
        added = sum(
            int(item.get("amount", 0))
            for matches in _resource_occurrences(config).values()
            for item in matches
        ) - manifest["baseline_total_amount"]
        if added != 1 or added > manifest["maximum_additions"]:
            raise ValueError(
                f"Intervention for {resource_id!r} violates the total-capacity limit."
            )
        metadata = {
            "config_id": f"intervention_{str(row.name).replace(' ', '_')}",
            "parameter_id": str(row.name),
            "resource_id": resource_id,
            "baseline_config_id": "baseline",
            "analysis_method": "paired_capacity_intervention",
            "simulation_seeds": manifest["simulation_seeds"],
            "additional_instances": added,
            "morris_indices_applicable": False,
        }
        yield metadata, config


def verify_prosimos_resource_expansion(
    baseline_config: dict[str, Any],
    intervention_config: dict[str, Any],
    resource_id: str,
) -> dict[str, Any]:
    """Verify amount=2 parses as two interchangeable instances without simulating."""
    from prosimos.simulation_properties_parser import parse_resource_profiles

    baseline_map, baseline_pool = parse_resource_profiles(
        baseline_config.get("resource_profiles", [])
    )
    intervention_map, intervention_pool = parse_resource_profiles(
        intervention_config.get("resource_profiles", [])
    )
    if len(intervention_map) != len(baseline_map) + 1:
        raise ValueError("Prosimos parser did not create exactly one extra instance.")
    if len(baseline_pool.get(resource_id, [])) != 1:
        raise ValueError("Baseline resource profile did not parse as one instance.")
    expanded_ids = intervention_pool.get(resource_id, [])
    if len(expanded_ids) != 2:
        raise ValueError("Intervention profile did not parse as two instances.")
    original_resource = baseline_map[baseline_pool[resource_id][0]]
    for expanded_id in expanded_ids:
        expanded_resource = intervention_map[expanded_id]
        if (
            expanded_resource.calendar_id != original_resource.calendar_id
            or expanded_resource.cost_per_hour != original_resource.cost_per_hour
            or expanded_resource.pool_info.pool_id != original_resource.pool_info.pool_id
            or expanded_resource.pool_info.pool_name
            != original_resource.pool_info.pool_name
        ):
            raise ValueError(
                "Prosimos clones did not preserve calendar, cost, and pool assignment."
            )
    return {
        "resource_id": resource_id,
        "baseline_instances": 1,
        "intervention_instances": 2,
        "added_instances": 1,
        "calendar_preserved": True,
        "cost_preserved": True,
        "pool_assignment_preserved": True,
    }


def write_resource_number_intervention_generation(
    output_dir: str | Path,
    data: dict[str, Any],
    resource_numbers: pd.DataFrame,
    *,
    dataset: str,
    simulation_seeds: Sequence[int],
    max_increase: float = 0.2,
    model_fingerprint: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Write the RN baseline/intervention set once, with seed reuse metadata."""
    if _fingerprint_context(model_fingerprint) is None:
        raise ValueError(
            "Writing reusable RN results requires the JSON and BPMN fingerprints."
        )
    manifest = resource_number_intervention_manifest(
        dataset=dataset,
        resource_numbers=resource_numbers,
        simulation_seeds=simulation_seeds,
        max_increase=max_increase,
        model_fingerprint=model_fingerprint,
    )
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    configs_dir = output / "configurations"
    configs_dir.mkdir()
    records_path = output / "interventions.jsonl"
    with records_path.open("w", encoding="utf-8") as records:
        for metadata, config in iter_resource_number_intervention_configurations(
            data,
            resource_numbers,
            dataset=dataset,
            simulation_seeds=simulation_seeds,
            max_increase=max_increase,
        ):
            (configs_dir / f"{metadata['config_id']}.json").write_text(
                json.dumps(config, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            records.write(json.dumps(metadata, ensure_ascii=False) + "\n")
    manifest_path = output / "generation_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
