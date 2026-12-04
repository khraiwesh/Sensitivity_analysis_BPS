"""Rebuild and validate corrected Morris trajectory and prior-experiment summaries."""

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import scipy
import SALib
from SALib.analyze import morris
from scipy.stats import rankdata, spearmanr


DATASETS = ("ACR", "BPIC_2017")
MORRIS_SEEDS = (100, 200)
SIMULATION_SEEDS = (100, 101, 102)
KPIS = {"ACT": "cycle_time", "APT": "processing_time", "AWT": "waiting_time"}
TRAJECTORIES = (10, 20, 40, 80)
TRAJECTORY_PAIRS = tuple(combinations(TRAJECTORIES, 2))
GROUP_COUNT = 6
TOLERANCES = (0.01, 0.05, 0.10, 0.20)


def parse_args():
    repo_default = Path(__file__).resolve().parents[4]
    recovery_default = (
        Path(os.environ["LOCALAPPDATA"])
        / "BPS_Sensitivity_Analysis"
        / "recovery"
    )
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=repo_default)
    parser.add_argument("--recovery-root", type=Path, default=recovery_default)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    return parser.parse_args()


def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows, fields=None):
    if fields is None:
        fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def maybe_seed(value):
    return None if value in ("", None) else int(float(value))


def ordered_groups(values):
    return sorted(values, key=lambda group: (-values[group], group))


def rank_map(values):
    names = list(values)
    ranks = rankdata([-values[name] for name in names], method="min")
    return {name: float(rank) for name, rank in zip(names, ranks)}


def relative_separation(left, right):
    denominator = max(abs(left), abs(right))
    return abs(left - right) / denominator if denominator else 0.0


def field_matches(actual, expected, kind):
    if expected is None:
        return actual in ("", "None", "nan", "NaN")
    if kind == "float":
        return math.isclose(
            float(actual), float(expected), rel_tol=0, abs_tol=1e-10
        )
    if kind == "int":
        return int(float(actual)) == int(expected)
    if kind == "bool":
        return (actual.lower() == "true") == expected
    return actual == expected


def logical_path(path, repo_root, recovery_root):
    try:
        return str(path.relative_to(repo_root))
    except ValueError:
        try:
            return f"recovery/{path.relative_to(recovery_root)}"
        except ValueError:
            return path.name


def compare_vectors(left, right):
    groups = sorted(left)
    comparable = []
    reversals = []
    for first, second in combinations(groups, 2):
        left_difference = left[first] - left[second]
        right_difference = right[first] - right[second]
        if left_difference == 0 or right_difference == 0:
            continue
        agrees = left_difference * right_difference > 0
        comparable.append(agrees)
        if not agrees:
            reversals.append(
                {
                    "group_a": first,
                    "group_b": second,
                    "left_separation": relative_separation(
                        left[first], left[second]
                    ),
                    "right_separation": relative_separation(
                        right[first], right[second]
                    ),
                    "left_larger_group": (
                        first if left[first] > left[second] else second
                    ),
                    "right_larger_group": (
                        first if right[first] > right[second] else second
                    ),
                    "left_larger_share_of_leader": (
                        max(left[first], left[second]) / max(left.values())
                    ),
                    "right_larger_share_of_leader": (
                        max(right[first], right[second]) / max(right.values())
                    ),
                }
            )
    left_order = ordered_groups(left)
    right_order = ordered_groups(right)
    left_leaders = sorted(
        group for group in groups if left[group] == max(left.values())
    )
    right_leaders = sorted(
        group for group in groups if right[group] == max(right.values())
    )
    left_ranks = rank_map(left)
    right_ranks = rank_map(right)
    return {
        "pairwise_order_agreement": (
            float(np.mean(comparable)) if comparable else math.nan
        ),
        "comparable_pairs": len(comparable),
        "strict_reversals": len(reversals),
        "spearman": float(
            spearmanr(
                [left_ranks[group] for group in groups],
                [right_ranks[group] for group in groups],
            ).statistic
        ),
        "left_order": left_order,
        "right_order": right_order,
        "left_leaders": left_leaders,
        "right_leaders": right_leaders,
        "leader_agreement": left_leaders == right_leaders,
        "top_three_overlap": len(set(left_order[:3]) & set(right_order[:3])),
        "top_three_exact": set(left_order[:3]) == set(right_order[:3]),
        "full_ranking_agreement": left_order == right_order,
        "reversals": reversals,
    }


def tolerance_metrics(left, right, tolerance):
    compared = compare_vectors(left, right)
    eligible = compared["comparable_pairs"]
    near_equivalent = 0
    for reversal in compared["reversals"]:
        if (
            reversal["left_separation"] <= tolerance
            and reversal["right_separation"] <= tolerance
        ):
            near_equivalent += 1
    material = compared["strict_reversals"] - near_equivalent
    agreement = 1.0 - material / eligible if eligible else math.nan
    return {
        "eligible_pairs": eligible,
        "strict_reversals": compared["strict_reversals"],
        "near_equivalent_reversals": near_equivalent,
        "material_reversals": material,
        "tolerance_aware_agreement": agreement,
    }


def leading_tier(values, tolerance):
    leader = max(values.values())
    return {
        group
        for group, value in values.items()
        if relative_separation(leader, value) <= tolerance
    }


def tier_metrics(left, right, tolerance):
    left_tier = leading_tier(left, tolerance)
    right_tier = leading_tier(right, tolerance)
    union = left_tier | right_tier
    return {
        "left_leading_tier": " | ".join(sorted(left_tier)),
        "right_leading_tier": " | ".join(sorted(right_tier)),
        "leading_tier_exact": left_tier == right_tier,
        "leading_tier_jaccard": (
            len(left_tier & right_tier) / len(union) if union else 1.0
        ),
    }


def input_paths(repo_root, recovery_root, dataset, morris_seed):
    if dataset == "ACR" and morris_seed == 200:
        analysis_dir = (
            repo_root / "G" / "recovery" / "ACR" / "seed200_t80" / "analysis"
        )
    else:
        analysis_dir = (
            recovery_root
            / dataset
            / f"seed{morris_seed}_t80"
            / "analysis"
        )
    design_path = (
        repo_root
        / "G"
        / "morris"
        / "designs"
        / dataset
        / f"morris_seed_{morris_seed}_T80.json"
    )
    kpi_path = analysis_dir / "kpi_changes_by_sample_seed.csv"
    return design_path, kpi_path


def reconstruct_trajectory(repo_root, recovery_root):
    saved_path = (
        recovery_root
        / "seed100_vs_seed200_t80_analysis"
        / "trajectory_convergence"
        / "trajectory_morris_statistics.csv"
    )
    saved = read_csv(saved_path)
    saved_lookup = {
        (
            row["dataset"],
            int(row["morris_seed"]),
            int(row["trajectories"]),
            row["kpi"],
            row["group"],
            row["result_type"],
        ): row
        for row in saved
    }
    mean_vectors = {}
    mean_replication_vectors = {}
    index_rows = []
    saved_checks = []
    input_files = {}

    for dataset in DATASETS:
        for morris_seed in MORRIS_SEEDS:
            design_path, kpi_path = input_paths(
                repo_root, recovery_root, dataset, morris_seed
            )
            input_files[f"design_{dataset}_{morris_seed}"] = design_path
            input_files[f"corrected_kpis_{dataset}_{morris_seed}"] = kpi_path
            design = json.loads(design_path.read_text(encoding="utf-8"))
            samples = np.asarray(design["samples"], dtype=float)
            if len(samples) != 560:
                raise RuntimeError(f"Expected 560 T80 rows: {design_path}")
            if len(design["problem"]["groups"]) != len(design["problem"]["names"]):
                raise RuntimeError(f"Malformed Morris grouping: {design_path}")

            kpi_rows = read_csv(kpi_path)
            corrected = {}
            for kpi, metric in KPIS.items():
                for simulation_seed in SIMULATION_SEEDS:
                    values = {
                        int(row["sample_id"]): float(row["corrected_avg"])
                        for row in kpi_rows
                        if int(row["simulation_seed"]) == simulation_seed
                        and row["metric"] == metric
                    }
                    if set(values) != set(range(560)):
                        raise RuntimeError(
                            f"Expected 560 corrected KPI rows for "
                            f"{dataset}/{morris_seed}/{simulation_seed}/{metric}"
                        )
                    corrected[(kpi, simulation_seed)] = np.array(
                        [values[index] for index in range(560)], dtype=float
                    )

                mean_response = np.mean(
                    [
                        corrected[(kpi, simulation_seed)]
                        for simulation_seed in SIMULATION_SEEDS
                    ],
                    axis=0,
                )
                t80_result = morris.analyze(
                    design["problem"],
                    samples[:560],
                    mean_response,
                    num_levels=4,
                    num_resamples=100,
                    seed=100,
                    print_to_console=False,
                )
                names = list(t80_result["names"])
                mean_vectors[(dataset, morris_seed, kpi, 80)] = {
                    name: float(t80_result["mu_star"][index])
                    for index, name in enumerate(names)
                }
                for trajectories in TRAJECTORIES:
                    sample_count = trajectories * 7
                    x = samples[:sample_count]
                    mean_result = (
                        t80_result
                        if trajectories == 80
                        else morris.analyze(
                            design["problem"],
                            x,
                            mean_response[:sample_count],
                            num_levels=4,
                            num_resamples=100,
                            seed=100,
                            print_to_console=False,
                        )
                    )
                    mean_values = {
                        name: float(mean_result["mu_star"][index])
                        for index, name in enumerate(names)
                    }
                    mean_conf = {
                        name: float(mean_result["mu_star_conf"][index])
                        for index, name in enumerate(names)
                    }
                    mean_mu = {
                        name: float(mean_result["mu"][index])
                        for index, name in enumerate(names)
                    }
                    mean_vectors[
                        (dataset, morris_seed, kpi, trajectories)
                    ] = mean_values
                    per_seed_vectors = []
                    for simulation_seed in SIMULATION_SEEDS:
                        result = morris.analyze(
                            design["problem"],
                            x,
                            corrected[(kpi, simulation_seed)][:sample_count],
                            num_levels=4,
                            num_resamples=100,
                            seed=100,
                            print_to_console=False,
                        )
                        per_seed_vectors.append(
                            {
                                name: float(result["mu_star"][index])
                                for index, name in enumerate(result["names"])
                            }
                        )
                    mean_replication_vectors[
                        (dataset, morris_seed, kpi, trajectories)
                    ] = {
                        name: float(
                            np.mean([vector[name] for vector in per_seed_vectors])
                        )
                        for name in names
                    }
                    current_ranks = rank_map(mean_values)
                    reference = mean_vectors[(dataset, morris_seed, kpi, 80)]
                    for name in names:
                        reference_value = reference[name]
                        relative_change = relative_separation(
                            mean_values[name], reference_value
                        )
                        leader = max(mean_values.values())
                        row = {
                            "dataset": dataset,
                            "morris_seed": morris_seed,
                            "trajectories": trajectories,
                            "sample_count": sample_count,
                            "result_type": "mean_kpi",
                            "simulation_seed": "",
                            "kpi": kpi,
                            "group": name,
                            "mu": mean_mu[name],
                            "mu_star": mean_values[name],
                            "mu_star_conf": mean_conf[name],
                            "rank": current_ranks[name],
                            "reference_mu_star_T80": reference_value,
                            "relative_index_change_vs_T80": relative_change,
                            "relative_gap_to_leader": relative_separation(
                                leader, mean_values[name]
                            ),
                        }
                        index_rows.append(row)

                    if trajectories in (20, 40, 80):
                        for name in names:
                            reference_row = saved_lookup[
                                (
                                    dataset,
                                    morris_seed,
                                    trajectories,
                                    kpi,
                                    name,
                                    "mean_kpi",
                                )
                            ]
                            delta_mu = abs(
                                float(reference_row["mu_star"]) - mean_values[name]
                            )
                            delta_conf = abs(
                                float(reference_row["mu_star_conf"])
                                - mean_conf[name]
                            )
                            delta_rank = abs(
                                float(reference_row["rank"]) - current_ranks[name]
                            )
                            if (
                                delta_mu > 1e-8
                                or delta_conf > 1e-8
                                or delta_rank != 0
                            ):
                                raise RuntimeError(
                                    "Reconstructed trajectory statistics do not "
                                    f"match saved corrected rows: {dataset}/"
                                    f"{morris_seed}/{trajectories}/{kpi}/{name}"
                                )
                            saved_checks.append(
                                {
                                    "dataset": dataset,
                                    "morris_seed": morris_seed,
                                    "trajectories": trajectories,
                                    "kpi": kpi,
                                    "group": name,
                                    "abs_mu_star_difference": delta_mu,
                                    "abs_conf_difference": delta_conf,
                                    "rank_match": True,
                                }
                            )

    return (
        mean_vectors,
        mean_replication_vectors,
        index_rows,
        saved_checks,
        saved_path,
        input_files,
    )


def trajectory_pair_outputs(mean_vectors, mean_replication_vectors, package_path):
    original_rows = read_csv(package_path)
    trajectory_rows = [
        row for row in original_rows if row["campaign"] == "trajectory"
    ]
    if len(trajectory_rows) != 72:
        raise RuntimeError(
            f"Expected 72 packaged trajectory comparisons, found {len(trajectory_rows)}"
        )
    reconciled = []
    pair_rows = []
    mismatch_by_field = Counter()
    mismatch_by_scope = Counter()
    mismatch_by_estimator = Counter()

    field_map = {
        "pairwise_order_agreement": (
            "corrected_pairwise_order_agreement",
            "float",
        ),
        "comparable_pairs": ("corrected_comparable_pairs", "int"),
        "spearman": ("corrected_spearman", "float"),
        "top_one_agreement": ("corrected_top_one_agreement", "bool"),
        "top_three_overlap": ("corrected_top_three_overlap", "int"),
        "left_top": ("corrected_left_top", "str"),
        "right_top": ("corrected_right_top", "str"),
    }
    for row in original_rows:
        updated = dict(row)
        if row["campaign"] != "trajectory":
            reconciled.append(updated)
            continue

        dataset = row["dataset"]
        kpi = row["kpi"]
        morris_seed = int(float(row["design_seed"]))
        left_count = int(row["left_profile"][1:])
        right_count = int(row["right_profile"][1:])
        left = mean_vectors[(dataset, morris_seed, kpi, left_count)]
        right = mean_vectors[(dataset, morris_seed, kpi, right_count)]
        observed = compare_vectors(left, right)
        alternative = compare_vectors(
            mean_replication_vectors[(dataset, morris_seed, kpi, left_count)],
            mean_replication_vectors[(dataset, morris_seed, kpi, right_count)],
        )
        mismatch_fields = []
        record = dict(row)
        record["recomputed_corrected_pairwise_order_agreement"] = (
            observed["pairwise_order_agreement"]
        )
        record["recomputed_corrected_comparable_pairs"] = observed[
            "comparable_pairs"
        ]
        record["recomputed_corrected_spearman"] = observed["spearman"]
        record["recomputed_corrected_top_one_agreement"] = (
            observed["leader_agreement"]
        )
        record["recomputed_corrected_top_three_overlap"] = observed[
            "top_three_overlap"
        ]
        record["recomputed_corrected_left_top"] = " | ".join(
            observed["left_leaders"]
        )
        record["recomputed_corrected_right_top"] = " | ".join(
            observed["right_leaders"]
        )
        record["mean_kpi_mismatch_fields"] = ""
        record["mean_of_replication_statistics_mismatch_fields"] = ""

        for metric, (column, kind) in field_map.items():
            actual = row[column]
            expected = {
                "pairwise_order_agreement": observed["pairwise_order_agreement"],
                "comparable_pairs": observed["comparable_pairs"],
                "spearman": observed["spearman"],
                "top_one_agreement": observed["leader_agreement"],
                "top_three_overlap": observed["top_three_overlap"],
                "left_top": " | ".join(observed["left_leaders"]),
                "right_top": " | ".join(observed["right_leaders"]),
            }[metric]
            matches = field_matches(actual, expected, kind)
            record[f"matches_reconstructed_{metric}"] = matches
            if not matches:
                mismatch_fields.append(metric)
                mismatch_by_field[metric] += 1

            alt_expected = {
                "pairwise_order_agreement": alternative[
                    "pairwise_order_agreement"
                ],
                "comparable_pairs": alternative["comparable_pairs"],
                "spearman": alternative["spearman"],
                "top_one_agreement": alternative["leader_agreement"],
                "top_three_overlap": alternative["top_three_overlap"],
                "left_top": " | ".join(alternative["left_leaders"]),
                "right_top": " | ".join(alternative["right_leaders"]),
            }[metric]
            alt_matches = field_matches(actual, alt_expected, kind)
            if not alt_matches:
                mismatch_by_estimator[metric] += 1

        scope = (
            "includes_T10"
            if left_count == 10 or right_count == 10
            else "T20_T40_T80_only"
        )
        mismatch_by_scope[scope] += len(mismatch_fields)
        record["mean_kpi_mismatch_fields"] = " | ".join(mismatch_fields)
        record["mean_of_replication_statistics_mismatch_fields"] = " | ".join(
            metric
            for metric, (column, kind) in field_map.items()
            if not field_matches(
                row[column],
                {
                    "pairwise_order_agreement": alternative[
                        "pairwise_order_agreement"
                    ],
                    "comparable_pairs": alternative["comparable_pairs"],
                    "spearman": alternative["spearman"],
                    "top_one_agreement": alternative["leader_agreement"],
                    "top_three_overlap": alternative["top_three_overlap"],
                    "left_top": " | ".join(alternative["left_leaders"]),
                    "right_top": " | ".join(alternative["right_leaders"]),
                }[metric],
                kind,
            )
        )

        updated.update(
            {
                "corrected_pairwise_order_agreement": observed[
                    "pairwise_order_agreement"
                ],
                "corrected_comparable_pairs": observed["comparable_pairs"],
                "corrected_spearman": observed["spearman"],
                "corrected_top_one_agreement": observed["leader_agreement"],
                "corrected_top_three_overlap": observed["top_three_overlap"],
                "corrected_left_top": " | ".join(observed["left_leaders"]),
                "corrected_right_top": " | ".join(observed["right_leaders"]),
            }
        )
        pair_rows.append(record)
        reconciled.append(updated)

    return (
        reconciled,
        pair_rows,
        {
            "mismatch_by_field": dict(mismatch_by_field),
            "mismatch_by_interval": dict(mismatch_by_scope),
            "mean_of_replication_statistics_mismatch_by_field": dict(
                mismatch_by_estimator
            ),
        },
    )


def validate_case_count(recovery_root):
    base = recovery_root / "exp1_current_3000_verification_20261201"
    consolidated = base / "consolidated_analysis"
    group_rows = read_csv(consolidated / "morris_group_indices_by_case_count.csv")
    ranking_rows = read_csv(consolidated / "morris_ranking_by_case_count.csv")
    source_rows = read_csv(base / "analysis" / "morris_indices.csv")
    source = {}
    for row in source_rows:
        key = (
            row["dataset"],
            row["kpi"],
            int(row["cases"]),
            row["profile"],
            row["result_type"],
            maybe_seed(row["simulation_seed"]),
            row["group"],
        )
        if key in source:
            raise RuntimeError(f"Duplicate case-count Morris source row: {key}")
        source[key] = row

    group_mismatches = Counter()
    max_differences = defaultdict(float)
    vectors = defaultdict(list)
    for row in group_rows:
        case_count = int(row["case_count"])
        profile = "current_3000" if case_count == 3000 else row["condition"]
        seed = maybe_seed(row["simulation_seed"])
        source_row = source[
            (
                row["dataset"],
                row["kpi"],
                case_count,
                profile,
                row["estimand"],
                seed,
                row["group"],
            )
        ]
        reference_row = source[
            (
                row["dataset"],
                row["kpi"],
                3000,
                "current_3000",
                row["estimand"],
                seed,
                row["group"],
            )
        ]
        for output, source_field in (
            ("mu_star", "mu_star"),
            ("mu_star_conf", "mu_star_conf"),
            ("rank", "rank"),
        ):
            difference = abs(float(row[output]) - float(source_row[source_field]))
            max_differences[output] = max(max_differences[output], difference)
            if difference > 1e-8:
                group_mismatches[output] += 1
        for output, source_field in (
            ("reference_mu_star", "mu_star"),
            ("reference_mu_star_conf", "mu_star_conf"),
        ):
            difference = abs(
                float(row[output]) - float(reference_row[source_field])
            )
            max_differences[output] = max(max_differences[output], difference)
            if difference > 1e-8:
                group_mismatches[output] += 1
        vectors[
            (
                row["dataset"],
                row["kpi"],
                case_count,
                row["condition"],
                row["estimand"],
                seed,
            )
        ].append(row)

    ranking_mismatches = Counter()
    for row in ranking_rows:
        key = (
            row["dataset"],
            row["kpi"],
            int(row["case_count"]),
            row["condition"],
            row["estimand"],
            maybe_seed(row["simulation_seed"]),
        )
        group_vector = vectors[key]
        if len(group_vector) != GROUP_COUNT:
            raise RuntimeError(f"Incomplete case-count group vector: {key}")
        current = {
            item["group"]: float(item["mu_star"]) for item in group_vector
        }
        reference = {
            item["group"]: float(item["reference_mu_star"])
            for item in group_vector
        }
        current_order = ordered_groups(current)
        reference_order = ordered_groups(reference)
        current_leaders = {
            group for group in current if current[group] == max(current.values())
        }
        reference_leaders = {
            group
            for group in reference
            if reference[group] == max(reference.values())
        }
        expected = {
            "leading_group": current_order[0],
            "reference_leader": reference_order[0],
            "leader_set_intersects": bool(current_leaders & reference_leaders),
            "top_three_overlap_count": len(
                set(current_order[:3]) & set(reference_order[:3])
            ),
            "full_ranking_agreement": current_order == reference_order,
            "ties_present": (
                len(set(current.values())) < GROUP_COUNT
                or len(set(reference.values())) < GROUP_COUNT
            ),
            "p90_normalized_mu_star_change": float(
                np.percentile(
                    [float(item["normalized_abs_index_change"]) for item in group_vector],
                    90,
                )
            ),
        }
        for field, value in expected.items():
            actual = row[field]
            if isinstance(value, bool):
                matches = (actual.lower() == "true") == value
            elif isinstance(value, str):
                matches = actual == value
            elif isinstance(value, int):
                matches = int(float(actual)) == value
            else:
                matches = math.isclose(
                    float(actual), value, rel_tol=0, abs_tol=1e-9
                )
            if not matches:
                ranking_mismatches[field] += 1

    return {
        "group_rows": len(group_rows),
        "group_mismatches": dict(group_mismatches),
        "maximum_absolute_differences": dict(max_differences),
        "ranking_rows": len(ranking_rows),
        "ranking_mismatches": dict(ranking_mismatches),
        "source": base / "analysis" / "morris_indices.csv",
        "group_output": consolidated / "morris_group_indices_by_case_count.csv",
        "ranking_output": consolidated / "morris_ranking_by_case_count.csv",
    }


def validate_prior_robustness(recovery_root):
    base = recovery_root / "working_time_offline_audit" / "corrected_robustness_analysis"
    scores = read_csv(base / "morris_score_comparison.csv")
    outputs = []
    specs = (
        ("allocation_robustness.csv", "allocation"),
        ("range_robustness.csv", "range"),
        ("replication_robustness.csv", "replication"),
    )

    def vector(campaign, dataset, kpi, profile, kind):
        rows = [
            row
            for row in scores
            if row["campaign"] == campaign
            and row["dataset"] == dataset
            and row["kpi"] == kpi
            and row["profile"] == profile
            and row["result_type"] == "mean_kpi"
        ]
        if kind == "allocation":
            study = "reference" if profile == "seed13_reference" else "allocation"
            rows = [row for row in rows if row["study"] == study]
        elif kind == "replication":
            rows = [row for row in rows if row["study"] == "replication"]
        if len(rows) != GROUP_COUNT:
            raise RuntimeError(
                f"Expected six corrected scores for {kind}/{dataset}/{kpi}/{profile}"
            )
        return {
            row["group"]: float(row["mu_star_corrected"]) for row in rows
        }

    metric_fields = (
        "pairwise_order_agreement",
        "comparable_pairs",
        "tied_pairs",
        "spearman",
        "top_one_agreement",
        "top_three_overlap",
        "left_top",
        "right_top",
    )
    for filename, kind in specs:
        rows = read_csv(base / filename)
        rows = [row for row in rows if row["method"] == "corrected"]
        mismatches = Counter()
        campaign = (
            "perturbation_range_t20"
            if kind == "range"
            else "allocation_replication_t20"
        )
        for row in rows:
            left = vector(
                campaign, row["dataset"], row["kpi"], row["left_profile"], kind
            )
            right = vector(
                campaign, row["dataset"], row["kpi"], row["right_profile"], kind
            )
            result = compare_vectors(left, right)
            expected = {
                "pairwise_order_agreement": result["pairwise_order_agreement"],
                "comparable_pairs": result["comparable_pairs"],
                "tied_pairs": GROUP_COUNT * (GROUP_COUNT - 1) // 2
                - result["comparable_pairs"],
                "spearman": result["spearman"],
                "top_one_agreement": (
                    result["leader_agreement"]
                    if len(result["left_leaders"])
                    == len(result["right_leaders"])
                    == 1
                    else None
                ),
                "top_three_overlap": result["top_three_overlap"],
                "left_top": " | ".join(result["left_leaders"]),
                "right_top": " | ".join(result["right_leaders"]),
            }
            for field in metric_fields:
                actual = row[field]
                value = expected[field]
                if value is None:
                    matches = actual in ("", "None", "nan", "NaN")
                elif isinstance(value, bool):
                    matches = (actual.lower() == "true") == value
                elif isinstance(value, str):
                    matches = actual == value
                elif isinstance(value, int):
                    matches = int(float(actual)) == value
                else:
                    matches = math.isclose(
                        float(actual), value, rel_tol=0, abs_tol=1e-10
                    )
                if not matches:
                    mismatches[field] += 1
        outputs.append(
            {
                "experiment": kind,
                "comparison_rows": len(rows),
                "mismatch_fields": sum(mismatches.values()),
                "mismatches_by_field": dict(mismatches),
                "status": "validated" if not mismatches else "mismatch",
                "source": f"recovery/working_time_offline_audit/corrected_robustness_analysis/{filename}",
            }
        )
    return outputs, base / "morris_score_comparison.csv"


def compare_saved_row(row, expected, kinds):
    mismatches = Counter()
    for field, value in expected.items():
        if not field_matches(row[field], value, kinds[field]):
            mismatches[field] += 1
    return mismatches


def validate_existing_trajectory_summaries(
    recovery_root, mean_vectors, saved_statistics_path
):
    base = recovery_root / "seed100_vs_seed200_t80_analysis" / "trajectory_convergence"
    saved = read_csv(saved_statistics_path)
    stats = {
        (
            row["dataset"],
            int(row["morris_seed"]),
            row["kpi"],
            int(row["trajectories"]),
            row["group"],
            row["result_type"],
        ): row
        for row in saved
    }
    detailed_rows = read_csv(base / "convergence_against_T80.csv")
    convergence_rows = read_csv(base / "trajectory_convergence_summary.csv")
    cross_detailed_rows = read_csv(
        base / "cross_design_ranking_by_trajectory_count.csv"
    )
    cross_summary_rows = read_csv(base / "cross_design_agreement_summary.csv")
    results = []
    detail_expected = {}
    detail_kinds = {
        "pairwise_order_agreement": "float",
        "spearman_rank_correlation": "float",
        "top_one_agreement": "bool",
        "top_three_overlap_count": "int",
        "ranking_a": "str",
        "ranking_b": "str",
        "mean_abs_mu_star_error_vs_T80": "float",
        "mean_abs_relative_mu_star_error_percent_vs_T80": "float",
        "max_abs_relative_mu_star_error_percent_vs_T80": "float",
        "mean_ci_width": "float",
        "mean_ci_width_ratio_to_T80": "float",
        "T80_mu_star_inside_current_CI_count": "float",
        "CI_overlap_with_T80_count": "float",
    }
    detail_mismatches = Counter()
    checked_detail = 0
    for row in detailed_rows:
        if row["result_type"] != "mean_kpi":
            continue
        dataset = row["dataset"]
        morris_seed = int(row["morris_seed"])
        kpi = row["kpi"]
        trajectories = int(row["trajectories"])
        current = mean_vectors[(dataset, morris_seed, kpi, trajectories)]
        reference = mean_vectors[(dataset, morris_seed, kpi, 80)]
        result = compare_vectors(current, reference)
        absolute_errors = []
        relative_errors = []
        current_conf = []
        reference_conf = []
        covered = 0
        intervals_overlap = 0
        for group in current:
            current_stat = stats[
                (dataset, morris_seed, kpi, trajectories, group, "mean_kpi")
            ]
            reference_stat = stats[
                (dataset, morris_seed, kpi, 80, group, "mean_kpi")
            ]
            current_value = float(current_stat["mu_star"])
            reference_value = float(reference_stat["mu_star"])
            current_halfwidth = float(current_stat["mu_star_conf"])
            reference_halfwidth = float(reference_stat["mu_star_conf"])
            absolute_errors.append(abs(current_value - reference_value))
            relative_errors.append(
                abs(current_value - reference_value)
                / abs(reference_value)
                * 100
            )
            current_conf.append(current_halfwidth)
            reference_conf.append(reference_halfwidth)
            covered += int(
                current_value - current_halfwidth
                <= reference_value
                <= current_value + current_halfwidth
            )
            intervals_overlap += int(
                max(
                    current_value - current_halfwidth,
                    reference_value - reference_halfwidth,
                )
                <= min(
                    current_value + current_halfwidth,
                    reference_value + reference_halfwidth,
                )
            )
        expected = {
            "pairwise_order_agreement": result["pairwise_order_agreement"],
            "spearman_rank_correlation": result["spearman"],
            "top_one_agreement": result["leader_agreement"],
            "top_three_overlap_count": result["top_three_overlap"],
            "ranking_a": " > ".join(result["left_order"]),
            "ranking_b": " > ".join(result["right_order"]),
            "mean_abs_mu_star_error_vs_T80": float(np.mean(absolute_errors)),
            "mean_abs_relative_mu_star_error_percent_vs_T80": float(
                np.mean(relative_errors)
            ),
            "max_abs_relative_mu_star_error_percent_vs_T80": float(
                max(relative_errors)
            ),
            "mean_ci_width": 2 * float(np.mean(current_conf)),
            "mean_ci_width_ratio_to_T80": (
                float(np.mean(current_conf)) / float(np.mean(reference_conf))
            ),
            "T80_mu_star_inside_current_CI_count": float(covered),
            "CI_overlap_with_T80_count": float(intervals_overlap),
        }
        detail_mismatches.update(
            compare_saved_row(row, expected, detail_kinds)
        )
        detail_expected[(dataset, kpi, trajectories, morris_seed)] = expected
        checked_detail += 1
    results.append(
        {
            "summary": "convergence_against_T80_mean_kpi",
            "rows_checked": checked_detail,
            "mismatch_fields": sum(detail_mismatches.values()),
            "mismatches_by_field": dict(detail_mismatches),
            "status": "validated" if not detail_mismatches else "mismatch",
        }
    )

    convergence_kinds = {
        "comparison_count": "int",
        "pairwise_mean": "float",
        "pairwise_min": "float",
        "spearman_mean": "float",
        "spearman_min": "float",
        "top_one_fraction": "float",
        "top_three_overlap_mean": "float",
        "top_three_overlap_min": "float",
        "mean_abs_relative_mu_star_error_pct": "float",
        "max_abs_relative_mu_star_error_pct": "float",
        "ci_width_ratio_to_T80_mean": "float",
        "T80_mu_star_in_current_CI_mean_count": "float",
    }
    convergence_mismatches = Counter()
    checked_convergence = 0
    for row in convergence_rows:
        if row["result_type"] != "mean_kpi":
            continue
        dataset, kpi, trajectories = (
            row["dataset"],
            row["kpi"],
            int(row["trajectories"]),
        )
        details = [
            detail_expected[(dataset, kpi, trajectories, morris_seed)]
            for morris_seed in MORRIS_SEEDS
        ]
        pairwise = [item["pairwise_order_agreement"] for item in details]
        spearman_values = [
            item["spearman_rank_correlation"] for item in details
        ]
        overlaps = [
            item["top_three_overlap_count"] / 3 for item in details
        ]
        per_seed_relative_errors = []
        for morris_seed in MORRIS_SEEDS:
            current = mean_vectors[(dataset, morris_seed, kpi, trajectories)]
            reference = mean_vectors[(dataset, morris_seed, kpi, 80)]
            per_seed_relative_errors.append(
                [
                    abs(current[group] - reference[group])
                    / abs(reference[group])
                    * 100
                    for group in current
                ]
            )
        expected = {
            "comparison_count": len(details),
            "pairwise_mean": float(np.mean(pairwise)),
            "pairwise_min": float(np.min(pairwise)),
            "spearman_mean": float(np.mean(spearman_values)),
            "spearman_min": float(np.min(spearman_values)),
            "top_one_fraction": float(
                np.mean(
                    [
                        item["top_one_agreement"]
                        for item in details
                    ]
                )
            ),
            "top_three_overlap_mean": float(np.mean(overlaps)),
            "top_three_overlap_min": float(np.min(overlaps)),
            "mean_abs_relative_mu_star_error_pct": float(
                np.mean(per_seed_relative_errors)
            ),
            "max_abs_relative_mu_star_error_pct": float(
                np.mean([max(values) for values in per_seed_relative_errors])
            ),
            "ci_width_ratio_to_T80_mean": float(
                np.mean(
                    [
                        item["mean_ci_width_ratio_to_T80"]
                        for item in details
                    ]
                )
            ),
            "T80_mu_star_in_current_CI_mean_count": float(
                np.mean(
                    [
                        item["T80_mu_star_inside_current_CI_count"]
                        for item in details
                    ]
                )
            ),
        }
        convergence_mismatches.update(
            compare_saved_row(row, expected, convergence_kinds)
        )
        checked_convergence += 1
    results.append(
        {
            "summary": "trajectory_convergence_summary_mean_kpi",
            "rows_checked": checked_convergence,
            "mismatch_fields": sum(convergence_mismatches.values()),
            "mismatches_by_field": dict(convergence_mismatches),
            "status": (
                "validated" if not convergence_mismatches else "mismatch"
            ),
        }
    )

    cross_detail_kinds = {
        "pairwise_order_agreement": "float",
        "spearman_rank_correlation": "float",
        "top_one_agreement": "bool",
        "top_three_overlap_count": "int",
        "ranking_a": "str",
        "ranking_b": "str",
    }
    cross_detail_mismatches = Counter()
    checked_cross_detail = 0
    cross_expected = {}
    for row in cross_detailed_rows:
        if row["result_type"] != "mean_kpi":
            continue
        dataset, kpi, trajectories = (
            row["dataset"],
            row["kpi"],
            int(row["trajectories"]),
        )
        left = mean_vectors[(dataset, 100, kpi, trajectories)]
        right = mean_vectors[(dataset, 200, kpi, trajectories)]
        result = compare_vectors(left, right)
        expected = {
            "pairwise_order_agreement": result["pairwise_order_agreement"],
            "spearman_rank_correlation": result["spearman"],
            "top_one_agreement": result["leader_agreement"],
            "top_three_overlap_count": result["top_three_overlap"],
            "ranking_a": " > ".join(result["left_order"]),
            "ranking_b": " > ".join(result["right_order"]),
        }
        cross_detail_mismatches.update(
            compare_saved_row(row, expected, cross_detail_kinds)
        )
        cross_expected[(dataset, kpi, trajectories)] = expected
        checked_cross_detail += 1
    results.append(
        {
            "summary": "cross_design_ranking_by_trajectory_count_mean_kpi",
            "rows_checked": checked_cross_detail,
            "mismatch_fields": sum(cross_detail_mismatches.values()),
            "mismatches_by_field": dict(cross_detail_mismatches),
            "status": (
                "validated" if not cross_detail_mismatches else "mismatch"
            ),
        }
    )

    cross_summary_kinds = {
        "comparison_count": "int",
        "pairwise_mean": "float",
        "spearman_mean": "float",
        "top_one_fraction": "float",
        "top_three_overlap_mean": "float",
        "top_three_overlap_min": "float",
    }
    cross_summary_mismatches = Counter()
    checked_cross_summary = 0
    for row in cross_summary_rows:
        if row["result_type"] != "mean_kpi":
            continue
        expected_detail = cross_expected[
            (row["dataset"], row["kpi"], int(row["trajectories"]))
        ]
        expected = {
            "comparison_count": 1,
            "pairwise_mean": expected_detail["pairwise_order_agreement"],
            "spearman_mean": expected_detail["spearman_rank_correlation"],
            "top_one_fraction": float(expected_detail["top_one_agreement"]),
            "top_three_overlap_mean": (
                expected_detail["top_three_overlap_count"] / 3
            ),
            "top_three_overlap_min": (
                expected_detail["top_three_overlap_count"] / 3
            ),
        }
        cross_summary_mismatches.update(
            compare_saved_row(row, expected, cross_summary_kinds)
        )
        checked_cross_summary += 1
    results.append(
        {
            "summary": "cross_design_agreement_summary_mean_kpi",
            "rows_checked": checked_cross_summary,
            "mismatch_fields": sum(cross_summary_mismatches.values()),
            "mismatches_by_field": dict(cross_summary_mismatches),
            "status": (
                "validated" if not cross_summary_mismatches else "mismatch"
            ),
        }
    )
    return results, (
        base / "convergence_against_T80.csv",
        base / "trajectory_convergence_summary.csv",
        base / "cross_design_ranking_by_trajectory_count.csv",
        base / "cross_design_agreement_summary.csv",
    )


def validate_reconciled_package_table(original_path, reconciled_path):
    original_rows = read_csv(original_path)
    reconciled_rows = read_csv(reconciled_path)
    if len(original_rows) != len(reconciled_rows):
        raise RuntimeError("The reconciled combined table changed row count.")
    corrected_fields = {
        "corrected_pairwise_order_agreement",
        "corrected_comparable_pairs",
        "corrected_spearman",
        "corrected_top_one_agreement",
        "corrected_top_three_overlap",
        "corrected_left_top",
        "corrected_right_top",
    }
    changed = 0
    for before, after in zip(original_rows, reconciled_rows):
        if set(before) != set(after):
            raise RuntimeError("The reconciled combined table changed its schema.")
        is_trajectory = before["campaign"] == "trajectory"
        for field in before:
            if is_trajectory and field in corrected_fields:
                changed += before[field] != after[field]
            elif before[field] != after[field]:
                raise RuntimeError(
                    f"Unexpected change in preserved combined-table field: {field}"
                )
    return {
        "rows": len(original_rows),
        "preserved_nontrajectory_and_historical_fields": True,
        "corrected_trajectory_fields_changed": changed,
    }


def summarize_trajectory(mean_vectors, index_rows):
    index_by_key = {
        (
            row["dataset"],
            row["morris_seed"],
            row["kpi"],
            row["trajectories"],
            row["group"],
        ): row
        for row in index_rows
    }
    stability_rows = []
    tolerance_rows = []
    detail_rows = []

    for trajectories in TRAJECTORIES:
        pair_results = []
        relative_errors = []
        for dataset in DATASETS:
            for morris_seed in MORRIS_SEEDS:
                for kpi in KPIS:
                    current = mean_vectors[(dataset, morris_seed, kpi, trajectories)]
                    reference = mean_vectors[(dataset, morris_seed, kpi, 80)]
                    result = compare_vectors(current, reference)
                    pair_results.append(result)
                    for group in current:
                        relative_errors.append(
                            relative_separation(current[group], reference[group])
                        )
                    detail_rows.append(
                        {
                            "dataset": dataset,
                            "kpi": kpi,
                            "morris_seed": morris_seed,
                            "trajectories": trajectories,
                            "leader": result["left_leaders"][0],
                            "reference_leader_T80": result["right_leaders"][0],
                            "leader_agreement": result["leader_agreement"],
                            "top_three_overlap_count": result["top_three_overlap"],
                            "top_three_exact": result["top_three_exact"],
                            "full_ranking_agreement": result[
                                "full_ranking_agreement"
                            ],
                            "pairwise_order_agreement": result[
                                "pairwise_order_agreement"
                            ],
                            "strict_reversals": result["strict_reversals"],
                            "eligible_pairs": result["comparable_pairs"],
                        }
                    )
        stability_rows.append(
            {
                "trajectories": trajectories,
                "comparisons_vs_T80": len(pair_results),
                "mu_star_group_comparisons": len(relative_errors),
                "median_relative_mu_star_change_vs_T80": float(
                    np.median(relative_errors)
                ),
                "p90_relative_mu_star_change_vs_T80": float(
                    np.percentile(relative_errors, 90)
                ),
                "leading_group_matches": sum(
                    item["leader_agreement"] for item in pair_results
                ),
                "top_three_set_matches": sum(
                    item["top_three_exact"] for item in pair_results
                ),
                "mean_top_three_overlap_count": float(
                    np.mean(
                        [item["top_three_overlap"] for item in pair_results]
                    )
                ),
                "full_rank_matches": sum(
                    item["full_ranking_agreement"] for item in pair_results
                ),
                "pooled_strict_pairwise_agreement": float(
                    np.mean(
                        [
                            item["pairwise_order_agreement"]
                            for item in pair_results
                        ]
                    )
                ),
                "strict_reversals": sum(
                    item["strict_reversals"] for item in pair_results
                ),
                "eligible_pair_count": sum(
                    item["comparable_pairs"] for item in pair_results
                ),
            }
        )

        for tolerance in TOLERANCES:
            tolerance_summary = {
                "trajectories": trajectories,
                "relative_tolerance": tolerance,
                "comparisons_vs_T80": 0,
                "eligible_pairs": 0,
                "strict_reversals": 0,
                "near_equivalent_reversals": 0,
                "material_reversals": 0,
                "leading_tier_exact_matches": 0,
                "mean_leading_tier_jaccard": 0.0,
            }
            jaccards = []
            for dataset in DATASETS:
                for morris_seed in MORRIS_SEEDS:
                    for kpi in KPIS:
                        current = mean_vectors[
                            (dataset, morris_seed, kpi, trajectories)
                        ]
                        reference = mean_vectors[(dataset, morris_seed, kpi, 80)]
                        pair_result = tolerance_metrics(
                            current, reference, tolerance
                        )
                        tiers = tier_metrics(current, reference, tolerance)
                        tolerance_summary["comparisons_vs_T80"] += 1
                        tolerance_summary["eligible_pairs"] += pair_result[
                            "eligible_pairs"
                        ]
                        tolerance_summary["strict_reversals"] += pair_result[
                            "strict_reversals"
                        ]
                        tolerance_summary["near_equivalent_reversals"] += (
                            pair_result["near_equivalent_reversals"]
                        )
                        tolerance_summary["material_reversals"] += pair_result[
                            "material_reversals"
                        ]
                        tolerance_summary["leading_tier_exact_matches"] += int(
                            tiers["leading_tier_exact"]
                        )
                        jaccards.append(tiers["leading_tier_jaccard"])
            tolerance_summary["tolerance_aware_agreement"] = (
                1.0
                - tolerance_summary["material_reversals"]
                / tolerance_summary["eligible_pairs"]
                if tolerance_summary["eligible_pairs"]
                else math.nan
            )
            tolerance_summary["mean_leading_tier_jaccard"] = float(
                np.mean(jaccards)
            )
            tolerance_rows.append(tolerance_summary)

    return stability_rows, tolerance_rows, detail_rows


def summarize_cross_design(mean_vectors):
    details = []
    summaries = []
    for trajectories in TRAJECTORIES:
        group_results = []
        index_changes = []
        for dataset in DATASETS:
            for kpi in KPIS:
                left = mean_vectors[(dataset, 100, kpi, trajectories)]
                right = mean_vectors[(dataset, 200, kpi, trajectories)]
                result = compare_vectors(left, right)
                for group in left:
                    index_changes.append(relative_separation(left[group], right[group]))
                detail = {
                    "dataset": dataset,
                    "kpi": kpi,
                    "trajectories": trajectories,
                    "leader_seed100": result["left_leaders"][0],
                    "leader_seed200": result["right_leaders"][0],
                    "leader_agreement": result["leader_agreement"],
                    "top_three_overlap_count": result["top_three_overlap"],
                    "top_three_exact": result["top_three_exact"],
                    "full_ranking_agreement": result["full_ranking_agreement"],
                    "pairwise_order_agreement": result[
                        "pairwise_order_agreement"
                    ],
                    "spearman_rank_correlation": result["spearman"],
                    "ranking_seed100": " > ".join(result["left_order"]),
                    "ranking_seed200": " > ".join(result["right_order"]),
                    "strict_reversals": result["strict_reversals"],
                    "eligible_pairs": result["comparable_pairs"],
                    "median_relative_mu_star_difference": float(
                        np.median(
                            [
                                relative_separation(left[group], right[group])
                                for group in left
                            ]
                        )
                    ),
                }
                for tolerance in TOLERANCES:
                    details_tolerance = tolerance_metrics(
                        left, right, tolerance
                    )
                    detail[
                        f"tolerance_agreement_{int(tolerance * 100)}pct"
                    ] = details_tolerance["tolerance_aware_agreement"]
                group_results.append(result)
                details.append(detail)
        summaries.append(
            {
                "trajectories": trajectories,
                "dataset_kpi_comparisons": len(group_results),
                "median_relative_mu_star_difference": float(
                    np.median(index_changes)
                ),
                "p90_relative_mu_star_difference": float(
                    np.percentile(index_changes, 90)
                ),
                "leading_group_matches": sum(
                    item["leader_agreement"] for item in group_results
                ),
                "top_three_set_matches": sum(
                    item["top_three_exact"] for item in group_results
                ),
                "mean_top_three_overlap_count": float(
                    np.mean(
                        [item["top_three_overlap"] for item in group_results]
                    )
                ),
                "full_rank_matches": sum(
                    item["full_ranking_agreement"] for item in group_results
                ),
                "mean_strict_pairwise_agreement": float(
                    np.mean(
                        [
                            item["pairwise_order_agreement"]
                            for item in group_results
                        ]
                    )
                ),
                "mean_spearman_rank_correlation": float(
                    np.mean(
                        [
                            item["spearman"]
                            for item in group_results
                        ]
                    )
                ),
                "strict_reversals": sum(
                    item["strict_reversals"] for item in group_results
                ),
                "eligible_pairs": sum(
                    item["comparable_pairs"] for item in group_results
                ),
                **{
                    f"tolerance_agreement_{int(tolerance * 100)}pct": float(
                        np.mean(
                            [
                                item[
                                    f"tolerance_agreement_{int(tolerance * 100)}pct"
                                ]
                                for item in details
                                if item["trajectories"] == trajectories
                            ]
                        )
                    )
                    for tolerance in TOLERANCES
                },
            }
        )
    return details, summaries


def validate_mean_replication_statistics(saved_path, mean_replication_vectors):
    saved = read_csv(saved_path)
    differences = []
    for row in saved:
        if row["result_type"] != "mean_of_replication_statistics":
            continue
        key = (
            row["dataset"],
            int(row["morris_seed"]),
            row["kpi"],
            int(row["trajectories"]),
        )
        difference = abs(
            float(row["mu_star"]) - mean_replication_vectors[key][row["group"]]
        )
        differences.append(difference)
    return {
        "rows": len(differences),
        "max_absolute_mu_star_difference": max(differences, default=0.0),
    }


def write_report(
    output_dir,
    trajectory_validation,
    saved_checks,
    case_validation,
    prior_validations,
    existing_summary_validations,
    stability_rows,
    tolerance_rows,
    cross_design_summaries,
    pair_discrepancy,
    mean_replication_validation,
):
    tolerance_by_count = {}
    for row in tolerance_rows:
        tolerance_by_count.setdefault(row["trajectories"], {})[
            row["relative_tolerance"]
        ] = row
    lines = [
        "# Offline reconciliation of Morris trajectory summaries",
        "",
        "## Scope and method",
        "",
        "This is an offline audit only. No simulator was invoked, no new simulation",
        "was launched, and Configuration G was not modified. The primary",
        "estimand is the Morris index computed from the per-configuration mean KPI",
        "across simulation seeds 100, 101, and 102. For each saved nested T80",
        "design, T10/T20/T40/T80 use the first 70/140/280/560 design rows",
        "(7 rows per trajectory). Morris analysis used four levels, 100",
        "bootstrap resamples, and analysis seed 100.",
        "",
        "Corrected `corrected_avg` values were averaged across simulation seeds",
        "at each design row before Morris analysis. This is the `mean_kpi`",
        "estimand, not the arithmetic mean of separate per-seed Morris indices.",
        "T10 statistics were reconstructed from the first 10 trajectories of",
        "the persisted T80 designs because no separate T10 statistics file was",
        "present in the saved trajectory-convergence output.",
        "",
        "## Findings",
        "",
        f"- Reconstructed and checked {len(saved_checks)} saved T20/T40/T80",
        "  `mean_kpi` group indices against the corrected trajectory statistics;",
        "  ranks match and maximum absolute differences for `mu*` and its",
        "  uncertainty half-width are reported in `validation_summary.json`.",
        "- The packaged combined comparison table contains 72 trajectory rows.",
        f"  Its corrected comparison fields disagree with the reconstructed",
        f"  `mean_kpi` results in {sum(pair_discrepancy['mismatch_by_field'].values())}",
        "  fields. `trajectory_pair_reconciliation.csv` identifies each affected",
        "  field; the reconciled full table updates only corrected trajectory",
        "  columns and preserves historical columns and all non-trajectory rows.",
        "- The old table's corrected comparisons also do not reproduce the",
        "  alternative arithmetic mean of per-seed `mu*` vectors. This rules out",
        "  that simple aggregation substitution as a complete explanation, but",
        "  does not identify the missing producer's exact error.",
        "- Corrected allocation, perturbation-range, and replication comparison",
        "  rows were independently rebuilt from their corrected group-score",
        "  vectors. The current-code case-count group indices and ranking rows",
        "  were also checked against their corrected source indices.",
        "",
        "### Trajectory-count comparison against T80",
        "",
        "T80 is a finite reference, not evidence of convergence. Leader, top-three,",
        "and full-rank stability are distinct from `mu*` magnitude stability.",
        "",
        "| T | Median/P90 relative `mu*` change | Leader | Exact top three | Mean overlap | Full rank | Strict pairs | Tolerance-aware pairs (1/5/10/20%) | Decision-tier Jaccard (1/5/10/20%) |",
        "|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in stability_rows:
        tolerance_values = tolerance_by_count[row["trajectories"]]
        pairwise_by_tolerance = "/".join(
            f"{tolerance_values[value]['tolerance_aware_agreement']:.1%}"
            for value in (0.01, 0.05, 0.10, 0.20)
        )
        decision_jaccard = "/".join(
            f"{tolerance_values[value]['mean_leading_tier_jaccard']:.3f}"
            for value in (0.01, 0.05, 0.10, 0.20)
        )
        lines.append(
            "| {trajectories} | {median:.1%}/{p90:.1%} | {leader}/{n} | "
            "{top3}/{n} | {overlap:.2f}/3 | {full}/{n} | {pairwise:.1%} | "
            "{tolerant} | {decision} |".format(
                trajectories=row["trajectories"],
                median=row["median_relative_mu_star_change_vs_T80"],
                p90=row["p90_relative_mu_star_change_vs_T80"],
                leader=row["leading_group_matches"],
                top3=row["top_three_set_matches"],
                overlap=row["mean_top_three_overlap_count"],
                full=row["full_rank_matches"],
                pairwise=row["pooled_strict_pairwise_agreement"],
                tolerant=pairwise_by_tolerance,
                decision=decision_jaccard,
                n=row["comparisons_vs_T80"],
            )
        )
    lines.extend(
        [
            "",
            "### Tolerance-aware reversals and leading importance tiers",
            "",
            "A reversed pair is treated as near-equivalent at threshold `t` only",
            "when its relative separation is at most `t` at both endpoints.",
            "Agreement is one minus material reversals divided by pairs strictly",
            "ordered at both endpoints. Leading-tier membership is defined",
            "descriptively as groups within the same relative threshold of the",
            "largest `mu*`; every threshold is retained, not selected as a",
            "universal cutoff. The leading-tier Jaccard is a descriptive",
            "decision-stability proxy for whether the same groups would be",
            "prioritized for analyst attention; it is not evidence about an",
            "actual downstream intervention.",
            "",
            "| T | Gap tolerance | Eligible pairs | Strict reversals | Near-equivalent reversals | Material reversals | Tolerance-aware agreement | Exact leading-tier set | Mean leading-tier Jaccard |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in tolerance_rows:
        lines.append(
            "| {t} | {tol:.0%} | {eligible} | {reversals} | {near} | {material} | "
            "{agreement:.1%} | {tiers}/12 | {jaccard:.3f} |".format(
                t=row["trajectories"],
                tol=row["relative_tolerance"],
                eligible=row["eligible_pairs"],
                reversals=row["strict_reversals"],
                near=row["near_equivalent_reversals"],
                material=row["material_reversals"],
                agreement=row["tolerance_aware_agreement"],
                tiers=row["leading_tier_exact_matches"],
                jaccard=row["mean_leading_tier_jaccard"],
            )
        )
    lines.extend(
        [
            "",
            "### Design-seed differences",
            "",
            "The two Morris designs are separate seeds, not nested prefixes of",
            "one another. Their comparison therefore captures design-seed",
            "dependence at a fixed trajectory count and must not be attributed",
            "to increasing T.",
            "",
            "| T | Median relative `mu*` difference | P90 difference | Leader match | Exact top-three set | Exact full ranking | Mean strict pairwise agreement | Mean Spearman |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in cross_design_summaries:
        lines.append(
            "| {trajectories} | {median:.1%} | {p90:.1%} | {leader}/6 | "
            "{top3}/6 | {full}/6 | {pairwise:.1%} | {spearman:.3f} |".format(
                trajectories=row["trajectories"],
                median=row["median_relative_mu_star_difference"],
                p90=row["p90_relative_mu_star_difference"],
                leader=row["leading_group_matches"],
                top3=row["top_three_set_matches"],
                full=row["full_rank_matches"],
                pairwise=row["mean_strict_pairwise_agreement"],
                spearman=row["mean_spearman_rank_correlation"],
            )
        )
    lines.extend(
        [
            "",
            "## Prior experiment summary validation",
            "",
            "| Analysis | Checked rows | Mismatches | Result |",
            "|---|---:|---:|---|",
        ]
    )
    for result in existing_summary_validations:
        lines.append(
            f"| Existing `{result['summary']}` | {result['rows_checked']} | "
            f"{result['mismatch_fields']} | {result['status']} |"
        )
    for result in prior_validations:
        lines.append(
            f"| Corrected {result['experiment']} comparisons | "
            f"{result['comparison_rows']} | {result['mismatch_fields']} | "
            f"{result['status']} |"
        )
    lines.extend(
        [
            f"| Corrected case-count group indices | {case_validation['group_rows']} | "
            f"{sum(case_validation['group_mismatches'].values())} | "
            f"{'validated' if not case_validation['group_mismatches'] else 'mismatch'} |",
            f"| Corrected case-count rankings | {case_validation['ranking_rows']} | "
            f"{sum(case_validation['ranking_mismatches'].values())} | "
            f"{'validated' if not case_validation['ranking_mismatches'] else 'mismatch'} |",
            "",
            "The case-count validation uses the later `exp1_current_3000_verification`",
            "consolidated output, which points to the new current-implementation",
            "3,000-case baseline. The first-stage case-count files and historical",
            "3,000-case baseline are not substituted for this corrected summary.",
            "",
            "## Discrepancy assessment and limitations",
            "",
            "The demonstrated root cause is an artifact-level inconsistency:",
            "corrected rank-comparison fields in the packaged combined table do",
            "not follow from its saved corrected `mean_kpi` Morris indices. The",
            "exact table-producing code was not found in the repository or",
            "preserved provenance, and no separate T10 statistics file was",
            "available. Alternative mean-of-replication-statistics comparisons",
            "also fail to reproduce the packaged fields. Therefore a specific",
            "join, stale-input, or coding error cannot be proven from available",
            "evidence; those remain possible mechanisms, not findings.",
            "",
            "The original package table is preserved unchanged. Use",
            "`morris_kpi_robustness_comparisons_reconciled.csv` for corrected",
            "trajectory fields. The historical comparison fields remain as",
            "originally reported. This audit covers the saved corrected traces,",
            "designs, and summaries for ACR and BPIC 2017 only; it does not",
            "establish convergence beyond T80 or generalize to other datasets.",
            "",
            "## Reproducibility",
            "",
            "`manifest.json` records SHA-256 hashes for source inputs and all",
            "generated outputs. Run `rebuild_reconciliation.py` from this",
            "directory with Python, NumPy, SciPy, and SALib installed. No",
            "simulation or Configuration G runner is called.",
            "",
        ]
    )
    (output_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    args = parse_args()
    repo_root = args.repo_root.resolve()
    recovery_root = args.recovery_root.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    (
        mean_vectors,
        mean_replication_vectors,
        index_rows,
        saved_checks,
        saved_path,
        trajectory_inputs,
    ) = reconstruct_trajectory(repo_root, recovery_root)
    package_table = (
        repo_root
        / "Configuration_G"
        / "stability_results"
        / "selected"
        / "morris_kpi_robustness_comparisons.csv"
    )
    (
        reconciled_table,
        pair_rows,
        pair_discrepancy,
    ) = trajectory_pair_outputs(
        mean_vectors, mean_replication_vectors, package_table
    )
    case_validation = validate_case_count(recovery_root)
    prior_validations, corrected_score_path = validate_prior_robustness(
        recovery_root
    )
    existing_summary_validations, existing_summary_paths = (
        validate_existing_trajectory_summaries(
            recovery_root, mean_vectors, saved_path
        )
    )
    stability_rows, tolerance_rows, detail_rows = summarize_trajectory(
        mean_vectors, index_rows
    )
    cross_design_details, cross_design_summaries = summarize_cross_design(
        mean_vectors
    )
    mean_replication_validation = validate_mean_replication_statistics(
        saved_path, mean_replication_vectors
    )

    write_csv(output_dir / "reconstructed_mean_kpi_morris_indices.csv", index_rows)
    write_csv(
        output_dir / "trajectory_pair_reconciliation.csv",
        pair_rows,
    )
    write_csv(
        output_dir / "morris_kpi_robustness_comparisons_reconciled.csv",
        reconciled_table,
    )
    table_integrity = validate_reconciled_package_table(
        package_table,
        output_dir / "morris_kpi_robustness_comparisons_reconciled.csv",
    )
    write_csv(output_dir / "trajectory_stability_by_count.csv", stability_rows)
    write_csv(output_dir / "trajectory_tolerance_and_tiers.csv", tolerance_rows)
    write_csv(output_dir / "trajectory_comparisons_by_dataset_kpi.csv", detail_rows)
    write_csv(output_dir / "cross_design_seed_comparisons.csv", cross_design_details)
    write_csv(output_dir / "cross_design_seed_summary.csv", cross_design_summaries)
    write_csv(output_dir / "saved_trajectory_index_validation.csv", saved_checks)
    write_csv(
        output_dir / "existing_trajectory_summary_validation.csv",
        [
            {
                **row,
                "mismatches_by_field": json.dumps(
                    row["mismatches_by_field"], sort_keys=True
                ),
            }
            for row in existing_summary_validations
        ],
    )

    validation = {
        "simulations_launched": 0,
        "configuration_g_modified": False,
        "trajectory": {
            "reconstructed_mean_kpi_index_rows": len(index_rows),
            "saved_T20_T40_T80_rows_checked": len(saved_checks),
            "saved_mu_star_max_abs_difference": max(
                (row["abs_mu_star_difference"] for row in saved_checks),
                default=0.0,
            ),
            "saved_mu_star_conf_max_abs_difference": max(
                (row["abs_conf_difference"] for row in saved_checks),
                default=0.0,
            ),
            "mean_of_replication_statistics_rows_checked": (
                mean_replication_validation["rows"]
            ),
            "mean_of_replication_statistics_mu_star_max_abs_difference": (
                mean_replication_validation["max_absolute_mu_star_difference"]
            ),
            "packaged_trajectory_comparison_rows": len(pair_rows),
            "packaged_corrected_comparison_mismatches": pair_discrepancy,
            "reconciled_table_integrity": table_integrity,
        },
        "prior_experiments": {
            "allocation_range_replication": prior_validations,
            "case_count": {
                "group_rows": case_validation["group_rows"],
                "group_mismatches": case_validation["group_mismatches"],
                "maximum_absolute_differences": case_validation[
                    "maximum_absolute_differences"
                ],
                "ranking_rows": case_validation["ranking_rows"],
                "ranking_mismatches": case_validation["ranking_mismatches"],
                "current_3000_profile_used": True,
            },
        },
        "existing_trajectory_summaries": existing_summary_validations,
    }
    validation_path = output_dir / "validation_summary.json"
    validation_path.write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    write_report(
        output_dir,
        validation["trajectory"],
        saved_checks,
        case_validation,
        prior_validations,
        existing_summary_validations,
        stability_rows,
        tolerance_rows,
        cross_design_summaries,
        pair_discrepancy,
        mean_replication_validation,
    )

    source_files = {
        **trajectory_inputs,
        "saved_corrected_trajectory_statistics": saved_path,
        "trajectory_validation": (
            recovery_root
            / "seed100_vs_seed200_t80_analysis"
            / "trajectory_convergence"
            / "trajectory_convergence_validation.json"
        ),
        "packaged_combined_comparisons": package_table,
        "corrected_robustness_group_scores": corrected_score_path,
        "current_3000_case_count_morris_indices": case_validation["source"],
        "case_count_group_indices": case_validation["group_output"],
        "case_count_ranking_summary": case_validation["ranking_output"],
        **{
            f"existing_{path.stem}": path for path in existing_summary_paths
        },
    }
    robustness_dir = (
        recovery_root
        / "working_time_offline_audit"
        / "corrected_robustness_analysis"
    )
    for name in (
        "allocation_robustness.csv",
        "range_robustness.csv",
        "replication_robustness.csv",
    ):
        source_files[f"corrected_{name.removesuffix('.csv')}"] = (
            robustness_dir / name
        )
    output_files = sorted(
        path
        for path in output_dir.iterdir()
        if path.is_file() and path.name != "manifest.json"
    )
    manifest = {
        "scope": "Offline summary reconciliation; no simulations",
        "simulations_launched": 0,
        "configuration_g_modified": False,
        "method": {
            "primary_estimand": "Morris analysis of per-configuration mean KPI across simulation seeds 100, 101, and 102",
            "trajectory_counts": list(TRAJECTORIES),
            "rows_per_trajectory": 7,
            "num_levels": 4,
            "num_resamples": 100,
            "analysis_seed": 100,
            "relative_index_change": "abs(a-b)/max(abs(a),abs(b)); zero if both are zero",
            "tolerance_grid": list(TOLERANCES),
        },
        "software": {
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "salib": getattr(SALib, "__version__", "unknown"),
        },
        "inputs": {
            label: {
                "logical_path": logical_path(path, repo_root, recovery_root),
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
            for label, path in source_files.items()
        },
        "outputs": {
            path.name: {
                "sha256": sha256(path),
                "bytes": path.stat().st_size,
            }
            for path in output_files
        },
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(validation, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
