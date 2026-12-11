#!/usr/bin/env python3
"""Offline EXP04 generation checks; does not execute process simulations."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = SCRIPT_DIR.parents[1]
BACKEND_ROOT = REPOSITORY_ROOT / "backend"
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(BACKEND_ROOT))

from generate_exp04 import MEDIUM_CONFIGURATION_G, load_dataset
from src.simulation_pipeline.configuration_g import (
    ConfigurationGMagnitudes,
    gateway_balance_parameter_rows,
)
from src.simulation_pipeline.individual_parameter_analysis import (
    MORRIS_SEEDS,
    MORRIS_TRAJECTORY_SIZES,
    SUPPORTED_DATASETS,
    build_individual_morris_design,
    extract_exp04_parameters,
    generate_individual_morris_configuration,
    individual_parameter_inventory,
    iter_resource_number_intervention_configurations,
    resource_number_intervention_manifest,
    verify_prosimos_resource_expansion,
)


EXPECTED_COUNTS = {
    "ACR": {
        "TRD": 1422, "TRD_eligible": 452, "TRD_fixed": 1127,
        "TRD_fixed_eligible": 157, "TRD_zero_fixed_excluded": 970,
        "RC": 561, "RC_eligible": 557,
        "GW_rows": 35, "GW": 18, "AD": 1, "AC": 1, "AC_eligible": 1,
        "RN": 561,
    },
    "BPIC_2012": {
        "TRD": 191, "TRD_eligible": 191, "TRD_fixed": 15,
        "TRD_fixed_eligible": 15, "TRD_zero_fixed_excluded": 0,
        "RC": 47, "RC_eligible": 47,
        "GW_rows": 22, "GW": 11, "AD": 1, "AC": 1, "AC_eligible": 1,
        "RN": 47,
    },
    "BPIC_2017": {
        "TRD": 433, "TRD_eligible": 432, "TRD_fixed": 43,
        "TRD_fixed_eligible": 42, "TRD_zero_fixed_excluded": 1,
        "RC": 105, "RC_eligible": 105,
        "GW_rows": 23, "GW": 12, "AD": 1, "AC": 1, "AC_eligible": 1,
        "RN": 105,
    },
    "Sepsis": {
        "TRD": 56, "TRD_eligible": 55, "TRD_fixed": 1,
        "TRD_fixed_eligible": 0, "TRD_zero_fixed_excluded": 1,
        "RC": 25, "RC_eligible": 25,
        "GW_rows": 36, "GW": 24, "AD": 1, "AC": 1, "AC_eligible": 1,
        "RN": 25,
    },
}
EXPECTED_MORRIS_BUDGET_PER_TRAJECTORY = 1957
MORRIS_GROUPS = ("TRD", "RC", "GW", "AD", "AC")
ALLOWED_CHANGED_KEYS = {
    "TRD": {"task_resource_distribution"},
    "RC": {"resource_calendars", "resource_profiles"},
    "GW": {"gateway_branching_probabilities"},
    "AD": {"arrival_time_distribution"},
    "AC": {"arrival_time_calendar"},
}
_MAGNITUDES = ConfigurationGMagnitudes.from_mapping(MEDIUM_CONFIGURATION_G)


def _assert_only_group_changed(
    baseline: dict[str, Any], generated: dict[str, Any], group: str
) -> None:
    allowed = ALLOWED_CHANGED_KEYS[group]
    for key in baseline.keys() | generated.keys():
        if key not in allowed and baseline.get(key) != generated.get(key):
            raise AssertionError(
                f"{group} configuration changed nonselected top-level field {key!r}."
            )


def _verify_distribution_families(
    baseline: dict[str, Any], generated: dict[str, Any]
) -> None:
    def families(data: dict[str, Any]) -> dict[tuple[str, str], str]:
        return {
            (str(task["task_id"]), str(resource["resource_id"])): str(
                resource["distribution_name"]
            )
            for task in data["task_resource_distribution"]
            for resource in task["resources"]
        }

    if families(baseline) != families(generated):
        raise AssertionError("A TRD configuration changed a distribution family.")


def _task_resource_lookup(data: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (str(task["task_id"]), str(resource["resource_id"])): resource
        for task in data["task_resource_distribution"]
        for resource in task["resources"]
    }


def _verify_trd_exclusions(
    baseline: dict[str, Any],
    generated: dict[str, Any],
    excluded_parameters: tuple[dict[str, Any], ...],
) -> None:
    baseline_lookup = _task_resource_lookup(baseline)
    generated_lookup = _task_resource_lookup(generated)
    for parameter in excluded_parameters:
        key = (parameter["task_id"], parameter["resource_id"])
        if key not in baseline_lookup or key not in generated_lookup:
            raise AssertionError(
                f"Excluded TRD parameter {parameter['parameter_id']!r} is missing."
            )
        original = baseline_lookup[key]
        actual = generated_lookup[key]
        if (
            actual.get("distribution_name") != original.get("distribution_name")
            or actual.get("distribution_params") != original.get("distribution_params")
        ):
            raise AssertionError(
                f"Excluded TRD parameter {parameter['parameter_id']!r} changed "
                "from its exact baseline."
            )


def _verify_gateway_compositions(
    baseline: dict[str, Any], generated: dict[str, Any]
) -> None:
    original = {
        str(gateway["gateway_id"]): {
            str(branch["path_id"]): float(branch["value"])
            for branch in gateway["probabilities"]
        }
        for gateway in baseline["gateway_branching_probabilities"]
    }
    changed = {
        str(gateway["gateway_id"]): {
            str(branch["path_id"]): float(branch["value"])
            for branch in gateway["probabilities"]
        }
        for gateway in generated["gateway_branching_probabilities"]
    }
    if original.keys() != changed.keys():
        raise AssertionError("Gateway identities changed.")
    for gateway_id, probabilities in changed.items():
        if not np.isclose(sum(probabilities.values()), 1.0, rtol=0.0, atol=1e-10):
            raise AssertionError(f"Gateway {gateway_id} probabilities do not sum to 1.")
        if {
            path_id for path_id, value in original[gateway_id].items() if value == 0.0
        } != {
            path_id for path_id, value in probabilities.items() if value == 0.0
        }:
            raise AssertionError(f"Gateway {gateway_id} structural zeros changed.")


def validate_dataset(dataset: str) -> dict[str, Any]:
    print(f"Validating {dataset} generation...", file=sys.stderr, flush=True)
    baseline, bpmn_path, fingerprint = load_dataset(dataset)
    extracted = extract_exp04_parameters(
        baseline, bpmn_path=bpmn_path, calendar_seed=100
    )
    tables, warnings = extracted
    inventory = individual_parameter_inventory(tables, _MAGNITUDES)
    expected = EXPECTED_COUNTS[dataset]
    observed = {
        "TRD": inventory["TRD"]["total_parameters"],
        "TRD_eligible": inventory["TRD"]["eligible_parameters"],
        "TRD_fixed": inventory["TRD"]["fixed_distribution_count"],
        "TRD_fixed_eligible": inventory["TRD"][
            "eligible_fixed_distribution_count"
        ],
        "TRD_zero_fixed_excluded": inventory["TRD"]["excluded_parameter_count"],
        "RC": inventory["RC"]["total_parameters"],
        "RC_eligible": inventory["RC"]["eligible_parameters"],
        "GW_rows": inventory["GW"]["total_branch_rows"],
        "GW": inventory["GW"]["eligible_parameters"],
        "AD": inventory["AD"]["total_parameters"],
        "AC": inventory["AC"]["total_parameters"],
        "AC_eligible": inventory["AC"]["eligible_parameters"],
        "RN": inventory["RN"]["total_parameters"],
    }
    if observed != expected:
        raise AssertionError(
            f"{dataset} parameter inventory {observed} does not match {expected}."
        )

    candidate_morris_count = 0
    validated_morris_config_count = 0
    group_results = {}
    for group in MORRIS_GROUPS:
        design = build_individual_morris_design(
            dataset=dataset,
            group=group,
            data=baseline,
            bpmn_path=bpmn_path,
            n_trajectories=1,
            seed=100,
            calendar_seed=100,
            configuration_g=_MAGNITUDES,
            extracted_parameters=extracted,
        )
        repeated_design = build_individual_morris_design(
            dataset=dataset,
            group=group,
            data=baseline,
            bpmn_path=bpmn_path,
            n_trajectories=1,
            seed=100,
            calendar_seed=100,
            configuration_g=_MAGNITUDES,
            extracted_parameters=extracted,
        )
        np.testing.assert_array_equal(design.samples, repeated_design.samples)
        if len(set(design.parameters["name"].astype(str))) != design.problem["num_vars"]:
            raise AssertionError(f"{dataset} {group} parameter IDs are not unique.")
        expected_design_count = design.problem["num_vars"] + 1
        if design.configuration_count != expected_design_count:
            raise AssertionError(f"{dataset} {group} Morris row count is incorrect.")

        sample_indices = sorted(
            {0, design.configuration_count // 2, design.configuration_count - 1}
        )
        for sample_index in sample_indices:
            generated = generate_individual_morris_configuration(
                baseline, design, sample_index
            )
            _assert_only_group_changed(baseline, generated, group)
            if group == "TRD":
                _verify_distribution_families(baseline, generated)
                _verify_trd_exclusions(
                    baseline, generated, design.excluded_parameters
                )
            elif group == "GW":
                _verify_gateway_compositions(baseline, generated)
        candidate_morris_count += design.configuration_count
        validated_morris_config_count += len(sample_indices)
        group_result = {
            "parameter_count": design.problem["num_vars"],
            "candidate_configurations_for_T1": design.configuration_count,
            "excluded_parameter_count": len(design.excluded_parameters),
            "excluded_parameters": list(design.excluded_parameters),
            "representative_configurations_generated_and_checked": len(sample_indices),
            "validated_sample_indices": sample_indices,
            "unique_parameter_ids": True,
            "deterministic_for_seed_100": True,
            "nonselected_groups_unchanged": True,
        }
        if group in ("RC", "AC"):
            diagnostic = design.calendar_diagnostics
            group_result["calendar_diagnostics"] = {
                key: value
                for key, value in diagnostic.items()
                if key != "calendars"
            }
            group_result["calendar_realized_level_counts"] = {
                status: sum(
                    calendar["status"] == status
                    for calendar in diagnostic["calendars"]
                )
                for status in (
                    "adequate",
                    "coarse",
                    "no_reduction_realized",
                    "frozen",
                )
            }
        group_results[group] = group_result
        print(
            f"  {group}: checked {len(sample_indices)} representative configs "
            f"of {design.configuration_count} T1 candidates.",
            file=sys.stderr,
            flush=True,
        )

    calendar_candidate_diagnostics = {}
    for group in ("RC", "AC"):
        calendar_design = build_individual_morris_design(
            dataset=dataset,
            group=group,
            data=baseline,
            bpmn_path=bpmn_path,
            n_trajectories=MORRIS_TRAJECTORY_SIZES[0],
            seed=100,
            calendar_seed=100,
            configuration_g=_MAGNITUDES,
            extracted_parameters=extracted,
        )
        diagnostics = calendar_design.calendar_diagnostics
        calendar_candidate_diagnostics[group] = {
            "trajectory_count": MORRIS_TRAJECTORY_SIZES[0],
            "candidate_configurations": calendar_design.configuration_count,
            "calendar_count": diagnostics["calendar_count"],
            "eligible_count": diagnostics["eligible_count"],
            "frozen_count": diagnostics["frozen_count"],
            "no_reduction_realized_count": diagnostics[
                "no_reduction_realized_count"
            ],
            "coarse_count": diagnostics["coarse_count"],
            "adequate_count": sum(
                row["status"] == "adequate" for row in diagnostics["calendars"]
            ),
        }

    gateway_parameters = gateway_balance_parameter_rows(tables["gateways"])
    resource_manifest = resource_number_intervention_manifest(
        dataset=dataset,
        resource_numbers=tables["resource_numbers"],
        simulation_seeds=[11, 23],
        model_fingerprint=fingerprint,
    )
    rn_generated = 0
    for metadata, generated in iter_resource_number_intervention_configurations(
        baseline,
        tables["resource_numbers"],
        dataset=dataset,
        simulation_seeds=[11, 23],
    ):
        if metadata["config_id"] == "baseline":
            if generated != baseline:
                raise AssertionError(f"{dataset} RN baseline is not exact.")
        else:
            expected_config = copy.deepcopy(baseline)
            target_id = metadata["resource_id"]
            target_resources = [
                resource
                for profile in expected_config["resource_profiles"]
                for resource in profile["resource_list"]
                if resource["id"] == target_id
            ]
            if len(target_resources) != 1:
                raise AssertionError(f"{dataset} RN target is not unique.")
            target_resources[0]["amount"] = 2
            if generated != expected_config:
                raise AssertionError(
                    f"{dataset} RN intervention altered more than target amount."
                )
            verified = verify_prosimos_resource_expansion(
                baseline, generated, target_id
            )
            if verified["intervention_instances"] != 2:
                raise AssertionError(f"{dataset} Prosimos RN expansion is invalid.")
        rn_generated += 1

    if rn_generated != resource_manifest["configuration_count"]:
        raise AssertionError(f"{dataset} RN generation count does not match manifest.")
    print(
        f"  RN: checked {rn_generated} configurations.",
        file=sys.stderr,
        flush=True,
    )
    return {
        "dataset": dataset,
        "model_fingerprint": fingerprint,
        "inventory": inventory,
        "extraction_warnings": warnings,
        "individual_morris": group_results,
        "T16_calendar_candidate_diagnostics": calendar_candidate_diagnostics,
        "morris_candidate_configurations_for_T1": candidate_morris_count,
        "morris_representative_configurations_generated_and_checked": (
            validated_morris_config_count
        ),
        "rn_manifest_summary": {
            key: resource_manifest[key]
            for key in (
                "analysis_method",
                "baseline_total_amount",
                "maximum_additions",
                "resource_parameter_count",
                "configuration_count",
                "intervention_count",
                "simulation_seeds",
                "model_fingerprint",
                "configuration_set_key",
                "result_reuse_key",
            )
        },
        "rn_configurations_generated": rn_generated,
        "rn_intervention_configurations_parser_checked": resource_manifest[
            "intervention_count"
        ],
        "gateway_ilr_dimensions": len(gateway_parameters),
        "simulation_executed": False,
    }


def main() -> int:
    reports = [validate_dataset(dataset) for dataset in SUPPORTED_DATASETS]
    total_morris_candidates = sum(
        report["morris_candidate_configurations_for_T1"]
        for report in reports
    )
    total_morris_checked = sum(
        report["morris_representative_configurations_generated_and_checked"]
        for report in reports
    )
    total_rn = sum(
        report["rn_configurations_generated"]
        for report in reports
    )
    total_rn_interventions_checked = sum(
        report["rn_intervention_configurations_parser_checked"]
        for report in reports
    )
    if total_morris_candidates != EXPECTED_MORRIS_BUDGET_PER_TRAJECTORY:
        raise AssertionError(
            "Expected corrected Morris budget of "
            f"{EXPECTED_MORRIS_BUDGET_PER_TRAJECTORY}, found "
            f"{total_morris_candidates}."
        )
    if total_rn != 742:
        raise AssertionError(f"Expected 742 RN configs, generated {total_rn}.")
    print(
        json.dumps(
            {
                "validation": "generation-only",
                "simulation_executed": False,
                "datasets": reports,
                "total_T1_morris_candidate_configurations": total_morris_candidates,
                "total_representative_morris_configurations_generated_and_checked": (
                    total_morris_checked
                ),
                "total_RN_configurations_generated": total_rn,
                "total_RN_intervention_configurations_parser_checked": (
                    total_rn_interventions_checked
                ),
                "total_representative_and_RN_configurations_generated": (
                    total_morris_checked + total_rn
                ),
                "candidate_morris_budget_per_sampling_seed": {
                    str(trajectories): (
                        EXPECTED_MORRIS_BUDGET_PER_TRAJECTORY * trajectories
                    )
                    for trajectories in MORRIS_TRAJECTORY_SIZES
                },
                "candidate_morris_budget_for_three_sampling_seeds": {
                    str(trajectories): (
                        EXPECTED_MORRIS_BUDGET_PER_TRAJECTORY
                        * trajectories
                        * len(MORRIS_SEEDS)
                    )
                    for trajectories in MORRIS_TRAJECTORY_SIZES
                },
                "sampling_seeds": list(MORRIS_SEEDS),
                "morris_levels": 4,
                "percentile_bounds": [0.05, 0.95],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
