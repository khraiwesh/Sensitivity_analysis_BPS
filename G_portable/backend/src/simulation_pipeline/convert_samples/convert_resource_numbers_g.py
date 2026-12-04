import math
from typing import Any, Dict

import numpy as np
import pandas as pd


RESOURCE_INPUT_LOWER = 0.05
RESOURCE_INPUT_UPPER = 0.95


def _validate_baseline_resource_numbers(
    resource_numbers: pd.DataFrame,
) -> tuple[list[str], np.ndarray, list[str]]:
    required = {"name", "resource_id", "baseline_amount"}
    missing = required.difference(resource_numbers.columns)
    if missing:
        raise ValueError(
            f"Resource-number table is missing columns: {sorted(missing)}."
        )
    if resource_numbers.empty:
        raise ValueError("Configuration G requires at least one resource quantity.")
    if resource_numbers["name"].duplicated().any():
        raise ValueError("Resource-number parameter names must be unique.")
    if resource_numbers["resource_id"].duplicated().any():
        raise ValueError("Resource IDs in the resource-number table must be unique.")

    names = resource_numbers["name"].astype(str).tolist()
    resource_ids = resource_numbers["resource_id"].astype(str).tolist()
    amounts = pd.to_numeric(
        resource_numbers["baseline_amount"], errors="coerce"
    ).to_numpy(float)
    if (
        not np.all(np.isfinite(amounts))
        or np.any(amounts < 1)
        or not np.all(amounts == np.floor(amounts))
    ):
        raise ValueError("Baseline resource amounts must be positive integers.")
    return names, amounts.astype(np.int64), resource_ids


def convert_resource_numbers_g(
    *,
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    resource_numbers: pd.DataFrame,
    max_increase: float,
    allocation_seed: int,
) -> pd.DataFrame:
    """Apply a bounded total-capacity increase using one seeded slot order."""
    if not math.isfinite(max_increase) or not 0.0 < max_increase <= 1.0:
        raise ValueError("max_increase must be finite and in (0, 1].")
    if (
        isinstance(allocation_seed, bool)
        or not isinstance(allocation_seed, (int, np.integer))
        or allocation_seed < 0
    ):
        raise ValueError("allocation_seed must be a nonnegative integer.")
    if samples.ndim != 2 or samples.shape[1] != len(merged_parameters):
        raise ValueError("Samples must have one column per merged parameter.")

    names, baseline_amounts, _ = _validate_baseline_resource_numbers(
        resource_numbers
    )
    resource_mask = merged_parameters["type"].astype(str).eq("resource_number")
    resource_columns = np.flatnonzero(resource_mask.to_numpy())
    sample_names = merged_parameters.iloc[resource_columns]["name"].astype(str).tolist()
    if sample_names != names or len(resource_columns) != len(names):
        raise ValueError(
            "Resource-number parameters do not align with the extracted baseline table."
        )
    groups = merged_parameters.iloc[resource_columns]["groups"].astype(str)
    if groups.nunique() != 1 or groups.iloc[0] != "Resource Numbers":
        raise ValueError("Configuration G resource quantities must form one group.")

    resource_inputs = samples[:, resource_columns]
    group_inputs = resource_inputs[:, 0]
    if not np.allclose(
        resource_inputs,
        group_inputs[:, np.newaxis],
        rtol=0.0,
        atol=1e-12,
    ):
        raise ValueError(
            "All resource quantities must share one grouped Morris input."
        )
    if (
        np.any(group_inputs < RESOURCE_INPUT_LOWER - 1e-12)
        or np.any(group_inputs > RESOURCE_INPUT_UPPER + 1e-12)
    ):
        raise ValueError(
            "Configuration G resource inputs must remain within [0.05, 0.95]."
        )

    baseline_total = int(baseline_amounts.sum())
    maximum_additions = math.floor(max_increase * baseline_total)
    normalized_inputs = (
        group_inputs - RESOURCE_INPUT_LOWER
    ) / (RESOURCE_INPUT_UPPER - RESOURCE_INPUT_LOWER)
    additions = np.floor(maximum_additions * normalized_inputs + 0.5).astype(int)
    additions = np.clip(additions, 0, maximum_additions)

    slots = np.repeat(np.arange(len(names), dtype=np.int64), baseline_amounts)
    allocation_order = np.random.default_rng(int(allocation_seed)).permutation(slots)
    increments_by_total: Dict[int, np.ndarray] = {}
    for total_additions in np.unique(additions):
        total_additions = int(total_additions)
        if total_additions > len(allocation_order):
            raise ValueError("Resource additions exceed the baseline slot allocation.")
        increments_by_total[total_additions] = np.bincount(
            allocation_order[:total_additions],
            minlength=len(names),
        )

    converted = np.vstack(
        [
            baseline_amounts + increments_by_total[int(total_additions)]
            for total_additions in additions
        ]
    )
    if (
        np.any(converted < baseline_amounts[np.newaxis, :])
        or not np.all(converted.sum(axis=1) == baseline_total + additions)
        or np.any(additions > max_increase * baseline_total + 1e-12)
    ):
        raise ValueError("Generated resource quantities violate the configured bounds.")

    sample_count, resource_count = converted.shape
    return pd.DataFrame(
        {
            "name": np.tile(np.asarray(names, dtype=object), sample_count),
            "sample": np.repeat(np.arange(sample_count), resource_count),
            "value": converted.ravel().astype(int),
        }
    )


def resource_quantity_diagnostics(
    *,
    resource_numbers: pd.DataFrame,
    resource_numbers_converted: pd.DataFrame,
    resource_calendars: pd.DataFrame,
    resource_calendars_converted: pd.DataFrame,
    base_calendar: pd.DataFrame,
    max_increase: float,
    allocation_seed: int,
    num_levels: int,
) -> Dict[str, Any]:
    """Report realized capacity and weekly scheduled-hour changes per sample."""
    names, baseline_amounts, resource_ids = _validate_baseline_resource_numbers(
        resource_numbers
    )
    required_calendar_columns = {"resource_id", "name", "slots"}
    missing = required_calendar_columns.difference(resource_calendars.columns)
    if missing:
        raise ValueError(
            f"Resource calendars are missing columns: {sorted(missing)}."
        )
    if resource_calendars["resource_id"].astype(str).duplicated().any():
        raise ValueError("Resource calendar IDs must be unique.")
    if "slot_id" not in base_calendar or not {
        "beginTime",
        "endTime",
    }.issubset(base_calendar.columns):
        raise ValueError("The base calendar must define hourly slot intervals.")

    def slot_hours(start: str, end: str) -> float:
        def seconds(value: str) -> float:
            parts = value.split(":")
            if len(parts) != 3:
                raise ValueError(f"Invalid calendar time {value!r}.")
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])

        duration = seconds(end) - seconds(start)
        if duration < 0:
            duration += 24 * 3600
        return duration / 3600

    base_slot_hours = {
        int(row.slot_id): slot_hours(str(row.beginTime), str(row.endTime))
        for row in base_calendar.itertuples(index=False)
    }

    def hours_for_slots(slots: Any) -> float:
        return float(sum(base_slot_hours[int(slot)] for slot in (slots or [])))

    calendar_rows = resource_calendars.copy()
    calendar_rows["resource_id"] = calendar_rows["resource_id"].astype(str)
    calendar_rows["name"] = calendar_rows["name"].astype(str)
    calendar_by_resource = calendar_rows.set_index("resource_id")
    if not set(resource_ids).issubset(calendar_by_resource.index):
        raise ValueError("Every resource quantity must have a resource calendar.")
    calendar_names = [
        str(calendar_by_resource.loc[resource_id, "name"])
        for resource_id in resource_ids
    ]
    baseline_calendar_hours = np.asarray(
        [
            hours_for_slots(calendar_by_resource.loc[resource_id, "slots"])
            for resource_id in resource_ids
        ],
        dtype=float,
    )
    baseline_total = int(baseline_amounts.sum())
    baseline_weekly_hours = float(baseline_amounts @ baseline_calendar_hours)

    converted_amounts = resource_numbers_converted.pivot(
        index="sample", columns="name", values="value"
    ).reindex(columns=names)
    if converted_amounts.isna().any().any():
        raise ValueError("Converted resource counts are missing sample parameters.")
    calendar_hours_by_sample = {}
    for (sample, calendar_name), row in resource_calendars_converted.groupby(
        ["sample", "name"], sort=False
    ):
        calendar_hours_by_sample.setdefault(int(sample), {})[
            str(calendar_name)
        ] = hours_for_slots(row.iloc[0]["slots"])

    expected_samples = len(converted_amounts)
    if set(converted_amounts.index.astype(int)) != set(range(expected_samples)):
        raise ValueError("Resource quantity samples must be indexed consecutively from zero.")
    if set(calendar_hours_by_sample) != set(range(expected_samples)):
        raise ValueError("Calendar schedules do not cover every resource sample.")

    sample_rows = []
    for sample_index, row in converted_amounts.iterrows():
        values = pd.to_numeric(row, errors="coerce").to_numpy(float)
        if (
            not np.all(np.isfinite(values))
            or np.any(values < baseline_amounts)
            or not np.all(values == np.floor(values))
        ):
            raise ValueError("Converted resource amounts must be positive integers.")
        amounts = values.astype(np.int64)
        calendar_lookup = calendar_hours_by_sample[int(sample_index)]
        if any(name not in calendar_lookup for name in calendar_names):
            raise ValueError(
                f"Sample {sample_index} is missing one or more resource schedules."
            )
        sampled_hours = np.asarray(
            [calendar_lookup[name] for name in calendar_names],
            dtype=float,
        )
        sample_baseline_hours = float(baseline_amounts @ sampled_hours)
        quantity_added_hours = float((amounts - baseline_amounts) @ sampled_hours)
        final_hours = float(amounts @ sampled_hours)
        total_amount = int(amounts.sum())
        changed_count = int(np.count_nonzero(amounts != baseline_amounts))
        sample_rows.append(
            {
                "sample": int(sample_index),
                "baseline_total_amount": baseline_total,
                "realized_total_amount": total_amount,
                "additional_instances": total_amount - baseline_total,
                "relative_quantity_change": (total_amount - baseline_total)
                / baseline_total,
                "modified_resource_entries": changed_count,
                "proportion_resource_entries_modified": changed_count / len(names),
                "baseline_amount_hours_at_sampled_calendars": sample_baseline_hours,
                "resource_quantity_added_hours_per_week": quantity_added_hours,
                "relative_scheduled_hours_change_due_to_quantity": (
                    quantity_added_hours / sample_baseline_hours
                    if sample_baseline_hours > 0
                    else 0.0
                ),
                "final_scheduled_hours_per_week": final_hours,
                "scheduled_hours_change_vs_original_baseline": (
                    final_hours - baseline_weekly_hours
                ),
            }
        )

    realized_totals = sorted(
        {int(row["realized_total_amount"]) for row in sample_rows}
    )
    if len(realized_totals) == 1:
        status = "frozen"
    elif len(realized_totals) < num_levels:
        status = "coarse"
    else:
        status = "adequate"

    return {
        "group": "Resource Numbers",
        "allocation_policy": "seeded_proportional_capacity_slots",
        "allocation_seed": int(allocation_seed),
        "maximum_relative_total_increase": float(max_increase),
        "baseline_total_amount": baseline_total,
        "maximum_additional_instances": math.floor(max_increase * baseline_total),
        "baseline_scheduled_hours_per_week": baseline_weekly_hours,
        "required_morris_levels": int(num_levels),
        "realized_total_amount_levels": realized_totals,
        "realized_level_count": len(realized_totals),
        "status": status,
        "insufficient_integer_levels": status != "adequate",
        "samples": sample_rows,
    }
