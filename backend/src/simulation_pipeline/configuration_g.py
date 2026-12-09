from dataclasses import asdict, dataclass
import math
from typing import Any, Dict

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ConfigurationGMagnitudes:
    """Independent perturbation settings for Configuration G."""

    trd_f: float
    ad_f: float
    rc_f: float
    ac_f: float
    gateway_aitchison_step: float
    resource_quantity_f: float = 0.2
    resource_allocation_seed: int = 0

    @classmethod
    def from_mapping(cls, values: Dict[str, Any]) -> "ConfigurationGMagnitudes":
        required = {
            "trd_f",
            "ad_f",
            "rc_f",
            "ac_f",
            "gateway_aitchison_step",
        }
        optional = {"resource_quantity_f", "resource_allocation_seed"}
        missing = required.difference(values)
        extra = set(values).difference(required | optional)
        if missing or extra:
            raise ValueError(
                f"Configuration G requires {sorted(required)} and accepts "
                f"optional {sorted(optional)}; "
                f"missing={sorted(missing)}, unexpected={sorted(extra)}."
            )

        try:
            magnitudes = cls(
                **{key: float(values[key]) for key in required},
                resource_quantity_f=float(values.get("resource_quantity_f", 0.2)),
                resource_allocation_seed=values.get("resource_allocation_seed", 0),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Configuration G magnitudes must be numeric.") from exc

        for name in ("trd_f", "ad_f"):
            value = getattr(magnitudes, name)
            if not math.isfinite(value) or not 0.0 < value < 2.0:
                raise ValueError(f"{name} must be finite and in (0, 2).")

        for name in ("rc_f", "ac_f"):
            value = getattr(magnitudes, name)
            if not math.isfinite(value) or not 0.0 < value <= 1.0:
                raise ValueError(f"{name} must be finite and in (0, 1].")

        if (
            not math.isfinite(magnitudes.gateway_aitchison_step)
            or magnitudes.gateway_aitchison_step <= 0.0
        ):
            raise ValueError("gateway_aitchison_step must be finite and positive.")

        if (
            not math.isfinite(magnitudes.resource_quantity_f)
            or not 0.0 < magnitudes.resource_quantity_f <= 1.0
        ):
            raise ValueError("resource_quantity_f must be finite and in (0, 1].")
        if (
            isinstance(magnitudes.resource_allocation_seed, bool)
            or not isinstance(magnitudes.resource_allocation_seed, (int, np.integer))
            or magnitudes.resource_allocation_seed < 0
        ):
            raise ValueError("resource_allocation_seed must be a nonnegative integer.")

        return magnitudes

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def gateway_balance_parameter_rows(gateways: pd.DataFrame) -> pd.DataFrame:
    """Create Morris variables for each gateway's positive-support ILR balances."""
    required = {"gateway_id", "value"}
    missing = required.difference(gateways.columns)
    if missing:
        raise ValueError(f"Gateway table is missing required columns: {sorted(missing)}")

    rows = []
    for gateway_index, (gateway_id, branches) in enumerate(
        gateways.groupby("gateway_id", sort=False, dropna=False), start=1
    ):
        if pd.isna(gateway_id):
            raise ValueError("Gateway IDs must not be missing for Configuration G.")
        probabilities = pd.to_numeric(branches["value"], errors="coerce").to_numpy(float)
        if (
            not np.all(np.isfinite(probabilities))
            or np.any(probabilities < 0.0)
            or not np.isclose(probabilities.sum(), 1.0, rtol=0.0, atol=1e-10)
        ):
            raise ValueError(
                f"Gateway {gateway_id!r} must have finite, nonnegative "
                "probabilities summing to one."
            )

        positive_parts = int(np.count_nonzero(probabilities > 0.0))
        for balance_index in range(1, positive_parts):
            rows.append(
                {
                    "name": f"gateway_ilr_{gateway_index}_{balance_index}",
                    "type": "gateway",
                    "groups": "Gateways",
                }
            )

    return pd.DataFrame(rows, columns=["name", "type", "groups"])


def prepare_gateway_ilr_parameters(
    merged_parameters: pd.DataFrame,
    gateways: pd.DataFrame,
) -> pd.DataFrame:
    """Replace branch-level gateway rows with K-1 balance-level rows."""
    balance_rows = gateway_balance_parameter_rows(gateways)
    other_rows = merged_parameters.loc[
        merged_parameters["type"].astype(str) != "gateway"
    ].copy()
    return pd.concat([balance_rows, other_rows], ignore_index=True)


def calendar_feasibility_diagnostics(
    baseline_calendars: pd.DataFrame,
    converted_calendars: pd.DataFrame,
    group_name: str,
) -> Dict[str, Any]:
    """Summarize how many distinct reduced integer levels each calendar realizes."""
    required_baseline = {"name", "working_hours"}
    required_converted = {"name", "sample", "value"}
    missing_baseline = required_baseline.difference(baseline_calendars.columns)
    missing_converted = required_converted.difference(converted_calendars.columns)
    if missing_baseline or missing_converted:
        raise ValueError(
            f"Calendar diagnostics require baseline columns "
            f"{sorted(required_baseline)} and converted columns "
            f"{sorted(required_converted)}; missing baseline="
            f"{sorted(missing_baseline)}, converted={sorted(missing_converted)}."
        )
    if baseline_calendars["name"].duplicated().any():
        raise ValueError("Calendar baseline names must be unique.")
    if converted_calendars.duplicated(["name", "sample"]).any():
        raise ValueError("Converted calendars must have one row per name and sample.")

    converted_names = set(converted_calendars["name"].astype(str))
    result_rows = []
    for row in baseline_calendars.itertuples(index=False):
        name = str(row.name)
        try:
            baseline_value = float(row.working_hours)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Calendar {name!r} has a nonnumeric baseline size.") from exc
        if (
            not math.isfinite(baseline_value)
            or baseline_value < 0
            or not baseline_value.is_integer()
        ):
            raise ValueError(
                f"Calendar {name!r} must have a finite nonnegative integer baseline size."
            )
        values = converted_calendars.loc[
            converted_calendars["name"].astype(str) == name, "value"
        ]
        if values.empty:
            raise ValueError(f"Calendar {name!r} has no converted sample values.")
        numeric_values = pd.to_numeric(values, errors="coerce").to_numpy(float)
        if (
            not np.all(np.isfinite(numeric_values))
            or np.any(numeric_values < 0)
            or np.any(numeric_values > baseline_value)
            or not np.all(numeric_values == np.floor(numeric_values))
        ):
            raise ValueError(
                f"Calendar {name!r} has invalid realized integer levels."
            )

        levels = sorted({int(value) for value in numeric_values})
        reduced_levels = [value for value in levels if value < int(baseline_value)]
        if not reduced_levels:
            status = "frozen"
        elif len(reduced_levels) < 2:
            status = "coarse"
        else:
            status = "adequate"
        result_rows.append(
            {
                "name": name,
                "baseline_slots": int(baseline_value),
                "realized_levels": levels,
                "distinct_reduced_levels": len(reduced_levels),
                "status": status,
            }
        )

    baseline_names = set(baseline_calendars["name"].astype(str))
    unexpected_names = sorted(converted_names.difference(baseline_names))
    if unexpected_names:
        raise ValueError(
            f"Converted calendars contain unknown names: {unexpected_names}."
        )

    return {
        "group": group_name,
        "minimum_distinct_reduced_levels": 2,
        "calendar_count": len(result_rows),
        "insufficient_calendar_count": sum(
            row["status"] != "adequate" for row in result_rows
        ),
        "frozen_calendar_count": sum(
            row["status"] == "frozen" for row in result_rows
        ),
        "coarse_calendar_count": sum(
            row["status"] == "coarse" for row in result_rows
        ),
        "calendars": result_rows,
    }


def grouped_morris_step_delta(
    samples: np.ndarray,
    problem: Dict[str, Any],
    group_name: str,
) -> float:
    """Infer a group's normalized Morris step from its generated design."""
    groups = problem.get("groups")
    if not groups or len(groups) != samples.shape[1]:
        raise ValueError("Morris problem groups do not match the sample columns.")
    columns = np.flatnonzero(np.asarray(groups, dtype=object) == group_name)
    if columns.size == 0:
        raise ValueError(f"Morris group {group_name!r} is missing.")

    trajectory_length = len(set(groups)) + 1
    if samples.shape[0] % trajectory_length:
        raise ValueError("Morris samples cannot be divided into complete trajectories.")
    trajectories = samples.reshape(
        -1, trajectory_length, samples.shape[1]
    )
    changes = np.abs(np.diff(trajectories[:, :, columns], axis=1))
    nonzero = changes[changes > 1e-12]
    if nonzero.size == 0:
        raise ValueError(f"Morris group {group_name!r} has no changed inputs.")
    delta = float(nonzero[0])
    if not np.allclose(nonzero, delta, rtol=0.0, atol=1e-12):
        raise ValueError(
            f"Morris group {group_name!r} has inconsistent step sizes."
        )
    return delta


def helmert_ilr_basis(parts: int) -> np.ndarray:
    """Return an orthonormal sequential-balance basis for a simplex."""
    if parts < 2:
        raise ValueError("An ILR basis requires at least two parts.")

    basis = np.zeros((parts, parts - 1), dtype=float)
    for column in range(parts - 1):
        scale = math.sqrt((column + 1) * (column + 2))
        basis[: column + 1, column] = 1.0 / scale
        basis[column + 1, column] = -(column + 1) / scale
    return basis


def gateway_probabilities_from_ilr(
    samples: np.ndarray,
    merged_parameters: pd.DataFrame,
    gateways: pd.DataFrame,
    *,
    aitchison_step: float,
    morris_delta: float,
) -> np.ndarray:
    """Transform grouped Morris gateway coordinates to valid probabilities."""
    if not math.isfinite(aitchison_step) or aitchison_step <= 0.0:
        raise ValueError("aitchison_step must be finite and positive.")
    if not math.isfinite(morris_delta) or morris_delta <= 0.0:
        raise ValueError("morris_delta must be finite and positive.")

    gateway_columns = np.flatnonzero(
        merged_parameters["type"].astype(str).eq("gateway").to_numpy()
    )
    expected_rows = gateway_balance_parameter_rows(gateways)
    actual_names = merged_parameters.iloc[gateway_columns]["name"].astype(str).tolist()
    if actual_names != expected_rows["name"].tolist():
        raise ValueError(
            "Configuration G gateway balance rows do not match the gateway table."
        )
    if samples.ndim != 2 or samples.shape[1] != len(merged_parameters):
        raise ValueError(
            "The simulation sample matrix must have one column per merged parameter."
        )

    baseline_probabilities = pd.to_numeric(
        gateways["value"], errors="coerce"
    ).to_numpy(float)
    probabilities = np.repeat(
        baseline_probabilities[np.newaxis, :], samples.shape[0], axis=0
    )
    gateway_column_offset = 0
    for _, branches in gateways.groupby("gateway_id", sort=False, dropna=False):
        baseline = pd.to_numeric(branches["value"], errors="coerce").to_numpy(float)
        positive_mask = baseline > 0.0
        positive_baseline = baseline[positive_mask]
        balances = len(positive_baseline) - 1
        if balances == 0:
            continue

        basis = helmert_ilr_basis(len(positive_baseline))
        baseline_ilr = basis.T @ np.log(positive_baseline)
        balance_columns = gateway_columns[
            gateway_column_offset : gateway_column_offset + balances
        ]
        uniforms = samples[:, balance_columns]
        if np.any(uniforms < 0.05 - 1e-12) or np.any(uniforms > 0.95 + 1e-12):
            raise ValueError("Gateway Morris inputs must remain within [0.05, 0.95].")

        scale = aitchison_step / (morris_delta * math.sqrt(balances))
        ilr_values = baseline_ilr[np.newaxis, :] + scale * (uniforms - 0.5)
        clr_values = ilr_values @ basis.T
        clr_values -= clr_values.max(axis=1, keepdims=True)
        weights = np.exp(clr_values)
        node_probabilities = weights / weights.sum(axis=1, keepdims=True)
        if (
            not np.all(np.isfinite(node_probabilities))
            or np.any(node_probabilities <= 0.0)
            or not np.allclose(node_probabilities.sum(axis=1), 1.0, atol=1e-12)
        ):
            raise ValueError(
                "The selected gateway Aitchison step is not numerically feasible "
                "for the positive baseline support."
            )

        branch_positions = gateways.index.get_indexer(branches.index)
        positive_branch_positions = branch_positions[positive_mask]
        probabilities[:, positive_branch_positions] = node_probabilities
        gateway_column_offset += balances

    return probabilities
