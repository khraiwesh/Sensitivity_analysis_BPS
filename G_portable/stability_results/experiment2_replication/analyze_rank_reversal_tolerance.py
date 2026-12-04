"""Analyze rank reversals and tolerance-aware agreement from saved indices."""

from __future__ import annotations

import hashlib
import itertools
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
INPUT_DIR = ROOT / "data"
OUTPUT_DIR = INPUT_DIR / "rank_reversal"
ZERO_TOLERANCE = 1e-12
RELATIVE_THRESHOLDS = (0.01, 0.05, 0.10, 0.20)
GROUPS = (
    "Arrival Calendar",
    "Arrival Distribution",
    "Gateways",
    "Resource Calendars",
    "Resource Numbers",
    "Tasks and Resources Distributions",
)
SUBSET_KEYS = (
    "dataset",
    "profile",
    "kpi",
    "available_seed_count",
    "replication_count",
    "subset_id",
    "subset_seeds",
)
METRIC_KEYS = ("dataset", "profile", "kpi", "replication_count", "subset_id")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative_separation(first: float, second: float) -> float:
    denominator = max(abs(first), abs(second))
    if denominator <= ZERO_TOLERANCE:
        return 0.0
    return abs(first - second) / denominator


def strict_order(first: float, second: float) -> int:
    difference = first - second
    if abs(difference) <= ZERO_TOLERANCE:
        return 0
    return 1 if difference > 0 else -1


def build_pairwise_comparisons(indices: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, group in indices.groupby(list(SUBSET_KEYS), sort=False):
        group = group.set_index("group").reindex(GROUPS)
        if group.mu_star.isna().any() or group.reference_mu_star.isna().any():
            raise RuntimeError(f"Incomplete six-group vector for subset {key}")

        reference = group.reference_mu_star.to_dict()
        subset = group.mu_star.to_dict()
        reference_top3 = set(group.index[group.reference_rank <= 3])
        subset_top3 = set(group.index[group["rank"] <= 3])
        reference_leader = float(group.reference_mu_star.max())
        subset_leader = float(group.mu_star.max())

        for first, second in itertools.combinations(GROUPS, 2):
            reference_order = strict_order(reference[first], reference[second])
            subset_order = strict_order(subset[first], subset[second])
            reference_gap = relative_separation(
                reference[first], reference[second]
            )
            subset_gap = relative_separation(subset[first], subset[second])
            rows.append(
                {
                    **dict(zip(SUBSET_KEYS, key)),
                    "group_a": first,
                    "group_b": second,
                    "reference_mu_star_a": reference[first],
                    "reference_mu_star_b": reference[second],
                    "subset_mu_star_a": subset[first],
                    "subset_mu_star_b": subset[second],
                    "reference_relative_separation": reference_gap,
                    "subset_relative_separation": subset_gap,
                    "reference_pair_vs_leader": (
                        max(reference[first], reference[second]) / reference_leader
                        if reference_leader > ZERO_TOLERANCE
                        else float("nan")
                    ),
                    "subset_pair_vs_leader": (
                        max(subset[first], subset[second]) / subset_leader
                        if subset_leader > ZERO_TOLERANCE
                        else float("nan")
                    ),
                    "reference_order": reference_order,
                    "subset_order": subset_order,
                    "reference_exact_tie": reference_order == 0,
                    "subset_exact_tie": subset_order == 0,
                    "strict_reversal": bool(
                        reference_order != 0
                        and subset_order != 0
                        and reference_order != subset_order
                    ),
                    "reference_a_in_top3": first in reference_top3,
                    "reference_b_in_top3": second in reference_top3,
                    "subset_a_in_top3": first in subset_top3,
                    "subset_b_in_top3": second in subset_top3,
                    "top3_membership_changed": (
                        (first in reference_top3) != (first in subset_top3)
                        or (second in reference_top3) != (second in subset_top3)
                    ),
                    "reference_top3_set_match": reference_top3 == subset_top3,
                }
            )
    return pd.DataFrame(rows)


def summarize_tolerances(pairs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    group_keys = ("dataset", "kpi", "replication_count")
    for key, group in pairs.groupby(list(group_keys), sort=True):
        eligible = group.loc[
            ~group.reference_exact_tie & ~group.subset_exact_tie
        ]
        reversals = eligible.loc[eligible.strict_reversal]
        for threshold in RELATIVE_THRESHOLDS:
            near = reversals.loc[
                (reversals.reference_relative_separation <= threshold)
                & (reversals.subset_relative_separation <= threshold)
            ]
            material = reversals.loc[~reversals.index.isin(near.index)]
            reference_resolved = eligible.loc[
                eligible.reference_relative_separation > threshold
            ]
            resolved_agreement = (
                float(
                    (
                        reference_resolved.reference_order
                        == reference_resolved.subset_order
                    ).mean()
                )
                if len(reference_resolved)
                else float("nan")
            )
            rows.append(
                {
                    "dataset": key[0],
                    "kpi": key[1],
                    "replication_count": key[2],
                    "relative_separation_tolerance": threshold,
                    "all_pair_comparisons": len(group),
                    "exact_tie_pair_comparisons_excluded": len(group) - len(eligible),
                    "strictly_ordered_pair_comparisons": len(eligible),
                    "strict_reversal_events": len(reversals),
                    "near_equivalent_reversal_events": len(near),
                    "material_reversal_events": len(material),
                    "tolerance_aware_pairwise_agreement_pct": (
                        100 * (len(eligible) - len(material)) / len(eligible)
                        if len(eligible)
                        else float("nan")
                    ),
                    "agreement_on_reference_pairs_separated_over_tolerance_pct": (
                        100 * resolved_agreement
                    ),
                    "reversal_pairs_touching_reference_top3": int(
                        reversals[
                            reversals.reference_a_in_top3
                            | reversals.reference_b_in_top3
                        ].shape[0]
                    ),
                    "reversal_pairs_changing_top3_membership": int(
                        reversals.top3_membership_changed.sum()
                    ),
                    "median_reference_pair_vs_leader_pct": (
                        100 * reversals.reference_pair_vs_leader.median()
                        if len(reversals)
                        else float("nan")
                    ),
                    "median_subset_pair_vs_leader_pct": (
                        100 * reversals.subset_pair_vs_leader.median()
                        if len(reversals)
                        else float("nan")
                    ),
                    "reversal_pairs_below_10pct_of_leader_in_both": int(
                        (
                            (reversals.reference_pair_vs_leader < 0.10)
                            & (reversals.subset_pair_vs_leader < 0.10)
                        ).sum()
                    ),
                }
            )
    return pd.DataFrame(rows)


def summarize_pair_reversals(pairs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    group_keys = (
        "dataset",
        "kpi",
        "replication_count",
        "group_a",
        "group_b",
    )
    for key, group in pairs.groupby(list(group_keys), sort=True):
        eligible = group.loc[
            ~group.reference_exact_tie & ~group.subset_exact_tie
        ]
        reversals = eligible.loc[eligible.strict_reversal]
        row = {
            "dataset": key[0],
            "kpi": key[1],
            "replication_count": key[2],
            "group_a": key[3],
            "group_b": key[4],
            "pair_comparisons": len(group),
            "strictly_ordered_pair_comparisons": len(eligible),
            "strict_reversal_events": len(reversals),
            "reversal_events_touching_reference_top3": int(
                (
                    reversals.reference_a_in_top3
                    | reversals.reference_b_in_top3
                ).sum()
            ),
            "reversal_events_changing_top3_membership": int(
                reversals.top3_membership_changed.sum()
            ),
            "median_reference_pair_vs_leader_pct": (
                100 * reversals.reference_pair_vs_leader.median()
                if len(reversals)
                else float("nan")
            ),
            "median_subset_pair_vs_leader_pct": (
                100 * reversals.subset_pair_vs_leader.median()
                if len(reversals)
                else float("nan")
            ),
            "reversals_below_10pct_of_leader_in_both": int(
                (
                    (reversals.reference_pair_vs_leader < 0.10)
                    & (reversals.subset_pair_vs_leader < 0.10)
                ).sum()
            ),
        }
        for threshold in RELATIVE_THRESHOLDS:
            label = f"{int(threshold * 100)}pct"
            row[f"near_equivalent_reversals_{label}"] = int(
                (
                    reversals.reference_relative_separation.le(threshold)
                    & reversals.subset_relative_separation.le(threshold)
                ).sum()
            )
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_decision_impact(
    metrics: pd.DataFrame, pairs: pd.DataFrame
) -> pd.DataFrame:
    comparisons = metrics.loc[
        metrics.replication_count < metrics.available_seed_count
    ].copy()
    reversal_counts = pairs.groupby(
        list(METRIC_KEYS), as_index=False
    ).agg(strict_reversal_events=("strict_reversal", "sum"))
    comparisons = comparisons.merge(
        reversal_counts, on=list(METRIC_KEYS), how="left", validate="one_to_one"
    )
    rows = []
    for key, group in comparisons.groupby(
        ["dataset", "kpi", "replication_count"], sort=True
    ):
        rank_comparable = group.loc[group.full_rank_comparable]
        rows.append(
            {
                "dataset": key[0],
                "kpi": key[1],
                "replication_count": key[2],
                "subset_count": group.subset_id.nunique(),
                "leader_mismatch_subsets": int((~group.leader_set_match).sum()),
                "leader_agreement_pct": 100 * group.leader_set_match.mean(),
                "top3_mismatch_subsets": int((~group.top3_set_match).sum()),
                "top3_set_agreement_pct": 100 * group.top3_set_match.mean(),
                "strict_full_rank_comparable_subsets": len(rank_comparable),
                "strict_full_rank_mismatch_subsets": int(
                    (~rank_comparable.full_rank_match.astype(bool)).sum()
                ),
                "strict_full_rank_agreement_pct": (
                    100 * rank_comparable.full_rank_match.mean()
                    if len(rank_comparable)
                    else float("nan")
                ),
                "total_pairwise_reversal_events": int(
                    group.strict_reversal_events.sum()
                ),
                "median_relative_mu_star_l1_error_pct": (
                    100 * group.relative_mu_star_l1_error.median()
                ),
            }
        )
    return pd.DataFrame(rows)


def representative_vectors(
    indices: pd.DataFrame,
    metrics: pd.DataFrame,
    pairs: pd.DataFrame,
) -> pd.DataFrame:
    comparisons = metrics.loc[
        metrics.replication_count < metrics.available_seed_count
    ].copy()
    reversal_counts = pairs.groupby(
        list(METRIC_KEYS), as_index=False
    ).agg(strict_reversal_events=("strict_reversal", "sum"))
    comparisons = comparisons.merge(
        reversal_counts, on=list(METRIC_KEYS), how="left", validate="one_to_one"
    )
    selected = []
    for (dataset, kpi), group in comparisons.groupby(
        ["dataset", "kpi"], sort=True
    ):
        highest_k = int(group.replication_count.max())
        highest_k_rows = group.loc[group.replication_count == highest_k].copy()
        median_l1 = float(highest_k_rows.relative_mu_star_l1_error.median())
        typical = highest_k_rows.assign(
            median_distance=(
                highest_k_rows.relative_mu_star_l1_error - median_l1
            ).abs()
        ).sort_values(
            ["median_distance", "profile", "subset_id"]
        ).iloc[0]
        worst = highest_k_rows.sort_values(
            [
                "strict_reversal_events",
                "relative_mu_star_l1_error",
                "profile",
                "subset_id",
            ],
            ascending=[False, False, True, True],
        ).iloc[0]
        for selection, row in (
            ("median_index_error_at_highest_comparable_K", typical),
            ("most_pairwise_reversals_at_highest_comparable_K", worst),
        ):
            selected.append(
                {
                    **{key: row[key] for key in METRIC_KEYS},
                    "available_seed_count": int(row.available_seed_count),
                    "subset_seeds": row.subset_seeds,
                    "selection": selection,
                    "strict_reversal_events": int(row.strict_reversal_events),
                    "relative_mu_star_l1_error": float(
                        row.relative_mu_star_l1_error
                    ),
                    "leader_set_match": bool(row.leader_set_match),
                    "top3_set_match": bool(row.top3_set_match),
                    "full_rank_comparable": bool(row.full_rank_comparable),
                    "full_rank_match": (
                        bool(row.full_rank_match)
                        if pd.notna(row.full_rank_match)
                        else None
                    ),
                }
            )

    vectors = []
    for choice in selected:
        vector = indices.loc[
            (indices.dataset == choice["dataset"])
            & (indices.profile == choice["profile"])
            & (indices.kpi == choice["kpi"])
            & (indices.replication_count == choice["replication_count"])
            & (indices.subset_id == choice["subset_id"])
        ].set_index("group").reindex(GROUPS)
        reference_leader = float(vector.reference_mu_star.max())
        subset_leader = float(vector.mu_star.max())
        for name, row in vector.iterrows():
            vectors.append(
                {
                    **choice,
                    "group": name,
                    "reference_mu_star": float(row.reference_mu_star),
                    "reference_rank": float(row.reference_rank),
                    "subset_mu_star": float(row.mu_star),
                    "subset_rank": float(row["rank"]),
                    "reference_mu_star_as_pct_of_leader": (
                        100 * float(row.reference_mu_star) / reference_leader
                        if reference_leader > ZERO_TOLERANCE
                        else float("nan")
                    ),
                    "subset_mu_star_as_pct_of_leader": (
                        100 * float(row.mu_star) / subset_leader
                        if subset_leader > ZERO_TOLERANCE
                        else float("nan")
                    ),
                }
            )
    return pd.DataFrame(vectors)


def main() -> None:
    started = time.monotonic()
    index_path = INPUT_DIR / "seed_subset_morris_indices.csv"
    metrics_path = INPUT_DIR / "seed_subset_kpi_and_ranking_metrics.csv"
    indices_all = pd.read_csv(index_path)
    metrics_all = pd.read_csv(metrics_path)

    indices = indices_all.loc[
        indices_all.replication_count < indices_all.available_seed_count
    ].copy()
    metrics = metrics_all.loc[
        metrics_all.replication_count < metrics_all.available_seed_count
    ].copy()
    if indices.empty or metrics.empty:
        raise RuntimeError("No non-reference seed-subset comparisons were found")

    pairs = build_pairwise_comparisons(indices)
    tolerance_summary = summarize_tolerances(pairs)
    pair_summary = summarize_pair_reversals(pairs)
    decision_summary = summarize_decision_impact(metrics, pairs)
    vectors = representative_vectors(indices, metrics, pairs)
    reversal_events = pairs.loc[pairs.strict_reversal].copy()
    tables = {
        "pairwise_group_comparisons.csv": pairs,
        "strict_pairwise_reversal_events.csv": reversal_events,
        "pair_reversal_counts_by_dataset_kpi_k.csv": pair_summary,
        "tolerance_aware_ranking_summary.csv": tolerance_summary,
        "decision_impact_summary.csv": decision_summary,
        "representative_mu_star_vectors.csv": vectors,
    }

    input_hashes = {
        index_path.name: sha256(index_path),
        metrics_path.name: sha256(metrics_path),
    }
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.iterdir()):
        prior_manifest = OUTPUT_DIR / "provenance.json"
        if not prior_manifest.exists():
            raise FileExistsError(
                f"Refusing to overwrite output without provenance: {OUTPUT_DIR}"
            )
        prior = json.loads(prior_manifest.read_text(encoding="utf-8"))
        prior_hashes = {
            name: info["sha256"] for name, info in prior.get("inputs", {}).items()
        }
        allowed_names = set(tables) | {"provenance.json"}
        existing_names = {path.name for path in OUTPUT_DIR.iterdir()}
        if prior_hashes != input_hashes or existing_names - allowed_names:
            raise FileExistsError(
                f"Refusing to overwrite output with different inputs or files: "
                f"{OUTPUT_DIR}"
            )
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_files = {}
    for name, table in tables.items():
        path = OUTPUT_DIR / name
        table.to_csv(path, index=False)
        output_files[name] = {
            "rows": len(table),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }

    manifest = {
        "status": "completed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "analysis_script": str(Path(__file__).resolve()),
        "analysis_script_sha256": sha256(Path(__file__).resolve()),
        "inputs": {
            index_path.name: {
                "sha256": input_hashes[index_path.name],
                "rows": len(indices_all),
                "compared_rows": len(indices),
            },
            metrics_path.name: {
                "sha256": input_hashes[metrics_path.name],
                "rows": len(metrics_all),
                "compared_rows": len(metrics),
            },
        },
        "settings": {
            "simulations_launched": 0,
            "configuration_g_modified": False,
            "reference_only_comparisons_excluded": True,
            "reference_only_rule": "replication_count == available_seed_count",
            "strict_tie_tolerance_mu_star": ZERO_TOLERANCE,
            "relative_separation": (
                "abs(mu_star_a - mu_star_b) / max(abs(mu_star_a), abs(mu_star_b)); "
                "zero when both indices are zero"
            ),
            "tolerance_thresholds": list(RELATIVE_THRESHOLDS),
            "near_equivalent_reversal": (
                "strict reversal with reference and subset relative separations "
                "both <= threshold"
            ),
            "material_reversal": (
                "strict reversal with either reference or subset separation "
                "greater than threshold"
            ),
            "tolerance_aware_agreement": (
                "1 - material reversals / pair comparisons strictly ordered "
                "in both reference and subset"
            ),
            "importance_relative_to_leader": (
                "max(mu_star_a, mu_star_b) / maximum group mu_star, "
                "computed separately for reference and subset"
            ),
            "representative_subset_rule": (
                "at the highest non-reference K for each dataset/KPI, select "
                "the subset nearest the median index L1 error and the subset "
                "with the most strict pairwise reversals; tie-break by L1 error"
            ),
        },
        "summary": {
            "non_reference_subset_group_rows": len(indices),
            "pairwise_comparisons": len(pairs),
            "strict_reversal_events": int(pairs.strict_reversal.sum()),
            "output_files": output_files,
            "runtime_seconds": round(time.monotonic() - started, 2),
        },
    }
    manifest_path = OUTPUT_DIR / "provenance.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
