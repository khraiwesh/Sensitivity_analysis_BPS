"""Analyze verified T20/T40 response grids without running simulations."""

import json
import math
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import analyze_configuration_g_followup as followup
import recover_configuration_g_acr_seed200_t80 as recovery
import run_configuration_g_independent_validation as campaign
from execute_t40_recovery import DESTINATION, load_plan
from t40_occurrences import remap_process_frame

ALLOCATIONS = (1, 7, 13, 29, 53, 97)
SEEDS = (100, 101, 102)
TOLERANCES = (0.01, 0.05, 0.10, 0.20)
OUTPUT = DESTINATION / "trajectory_analysis"


def separation(a, b):
    denominator = max(abs(a), abs(b))
    return abs(a - b) / denominator if denominator else 0.0


def compare(left, right):
    groups = sorted(left)
    if set(groups) != set(right) or len(groups) != 6:
        raise RuntimeError("The group vectors are incomplete.")
    leaders_left = {g for g in groups if left[g] == max(left.values())}
    leaders_right = {g for g in groups if right[g] == max(right.values())}
    ranks_left = {g: 1 + sum(left[h] > left[g] for h in groups) for g in groups}
    ranks_right = {g: 1 + sum(right[h] > right[g] for h in groups) for g in groups}
    top_left = {g for g in groups if ranks_left[g] <= 3}
    top_right = {g for g in groups if ranks_right[g] <= 3}
    comparable = []
    reversals = []
    ties = 0
    for first, second in combinations(groups, 2):
        diff_left = left[first] - left[second]
        diff_right = right[first] - right[second]
        if diff_left == 0 or diff_right == 0:
            ties += 1
            continue
        agrees = diff_left * diff_right > 0
        comparable.append(agrees)
        if not agrees:
            reversals.append({
                "group_a": first,
                "group_b": second,
                "t20_separation": separation(left[first], left[second]),
                "t40_separation": separation(right[first], right[second]),
                "t20_higher": first if diff_left > 0 else second,
                "t40_higher": first if diff_right > 0 else second,
            })
    row = {
        "t20_leaders": " | ".join(sorted(leaders_left)),
        "t40_leaders": " | ".join(sorted(leaders_right)),
        "leader_exact": leaders_left == leaders_right,
        "t20_top3_including_ties": " | ".join(sorted(top_left)),
        "t40_top3_including_ties": " | ".join(sorted(top_right)),
        "top3_boundary_tie": len(top_left) > 3 or len(top_right) > 3,
        "top3_exact": top_left == top_right,
        "top3_intersection": len(top_left & top_right),
        "top3_jaccard": len(top_left & top_right) / len(top_left | top_right),
        "full_ranking_exact": ranks_left == ranks_right,
        "comparable_pairs": len(comparable),
        "tied_pairs_excluded": ties,
        "strict_reversals": len(reversals),
        "strict_pair_agreement": float(np.mean(comparable)) if comparable else math.nan,
    }
    for tolerance in TOLERANCES:
        label = f"{round(100 * tolerance)}pct"
        near = sum(
            r["t20_separation"] <= tolerance and r["t40_separation"] <= tolerance
            for r in reversals
        )
        tier_left = {g for g in groups if separation(left[g], max(left.values())) <= tolerance}
        tier_right = {g for g in groups if separation(right[g], max(right.values())) <= tolerance}
        row[f"near_reversals_{label}"] = near
        row[f"material_reversals_{label}"] = len(reversals) - near
        row[f"pair_agreement_{label}"] = (
            1 - (len(reversals) - near) / len(comparable) if comparable else math.nan
        )
        row[f"tier_t20_{label}"] = " | ".join(sorted(tier_left))
        row[f"tier_t40_{label}"] = " | ".join(sorted(tier_right))
        row[f"tier_exact_{label}"] = tier_left == tier_right
        row[f"tier_jaccard_{label}"] = len(tier_left & tier_right) / len(tier_left | tier_right)
    return row, reversals


def read_verified_rows(provenance_path):
    rows = []
    with provenance_path.open(encoding="utf-8") as file:
        for line in file:
            rows.append(json.loads(line))
    expected = {(a, s, i) for a in ALLOCATIONS for s in SEEDS for i in range(280)}
    actual = {(r["allocation_seed"], r["simulation_seed"], r["sample_id"]) for r in rows}
    if len(rows) != len(expected) or actual != expected:
        raise RuntimeError(f"Incomplete or duplicated occurrence provenance: {provenance_path}")
    return rows


def main():
    plan, plan_sha = load_plan()
    verification_path = DESTINATION / "final_verification.json"
    verification = campaign.read(verification_path)
    if verification["status"] != "passed" or verification["plan_sha256"] != plan_sha:
        raise RuntimeError("Completed campaign verification is required.")
    if OUTPUT.exists():
        raise RuntimeError("Analysis output already exists; refusing to overwrite.")
    OUTPUT.mkdir(parents=True, exist_ok=False)
    all_indices = []
    comparisons = []
    reversals = []
    response_rows = []
    validation = []
    for dataset, data in plan["datasets"].items():
        provenance_path = DESTINATION / dataset / "t40_provenance.jsonl"
        if recovery._file_sha256(provenance_path) != verification["datasets"][dataset]["provenance_sha256"]:
            raise RuntimeError(f"{dataset}: verified occurrence provenance changed.")
        design_path = Path(data["design_path"])
        if recovery._file_sha256(design_path) != data["design_sha256"]:
            raise RuntimeError(f"{dataset}: design changed.")
        design = campaign.read(design_path)
        samples = np.asarray(design["samples"], dtype=float)
        if len(samples) != 280:
            raise RuntimeError(f"{dataset}: unexpected T40 design size.")
        rows = read_verified_rows(provenance_path)
        cached_frames = {}
        records = []
        for row in rows:
            path = Path(row["pair_path"])
            key = str(path)
            if key not in cached_frames:
                manifest_path = path / "manifest.json"
                if recovery._file_sha256(manifest_path) != row["pair_manifest_sha256"]:
                    raise RuntimeError(f"{dataset}: cache manifest changed: {path}")
                manifest = campaign.read(manifest_path)
                expected_file = manifest["files"]["process.parquet"]
                process_path = path / "process.parquet"
                if (process_path.stat().st_size != expected_file["bytes"]
                        or recovery._file_sha256(process_path) != expected_file["sha256"]):
                    raise RuntimeError(f"{dataset}: process KPI artifact changed: {path}")
                cached_frames[key] = pd.read_parquet(process_path)
            frame = remap_process_frame(cached_frames[key], row["source_sample_id"], row["sample_id"])
            frame = frame[frame["metric"].isin(followup.KPI_METRICS.values())].copy()
            frame["allocation"] = row["allocation_seed"]
            frame["simulation_seed"] = row["simulation_seed"]
            records.append(frame[["sample_id", "metric", "avg", "allocation", "simulation_seed"]])
        responses = pd.concat(records, ignore_index=True)
        grouped = responses.groupby(["allocation", "sample_id", "metric"])["avg"]
        if not (grouped.size() == 3).all():
            raise RuntimeError(f"{dataset}: incomplete replication grid.")
        mean = grouped.mean().reset_index()
        if len(mean) != 6 * 280 * len(followup.KPI_METRICS) or not np.isfinite(mean["avg"]).all():
            raise RuntimeError(f"{dataset}: invalid mean-response grid.")
        mean.insert(0, "dataset", dataset)
        response_rows.append(mean)
        official = pd.read_csv(
            ROOT / "Configuration_G" / "stability_results" / "selected" / dataset
            / "analysis" / "T20_K3" / "morris_statistics.csv"
        )
        official = official[official["result_type"] == "mean_kpi"]
        if len(official) != 6 * 3 * 6:
            raise RuntimeError(f"{dataset}: authoritative T20 index coverage differs.")
        for allocation in ALLOCATIONS:
            for trajectories in (20, 40):
                length = trajectories * 7
                frame = mean[(mean["allocation"] == allocation) & (mean["sample_id"] < length)]
                for kpi, metric in followup.KPI_METRICS.items():
                    result = followup._analyze_one(
                        frame, problem=design["problem"], samples=samples[:length],
                        metric=metric, profile=f"seed_{allocation}", dataset=dataset,
                        study="t40_extension", result_type="mean_kpi",
                        simulation_seed=None, replication_count=3,
                    )
                    all_indices.append(result)
                    if trajectories == 20:
                        expected = official[(official["profile"] == f"seed_{allocation}")
                                            & (official["kpi"] == kpi)]
                        matched = result.merge(expected, on="group", suffixes=("", "_reference"),
                                               validate="one_to_one")
                        if len(matched) != 6:
                            raise RuntimeError(f"{dataset}/{allocation}/{kpi}: T20 group mismatch.")
                        for column in ("mu_star", "mu_star_conf", "rank"):
                            delta = np.abs(matched[column] - matched[f"{column}_reference"])
                            if not np.allclose(matched[column], matched[f"{column}_reference"],
                                               rtol=1e-10, atol=1e-6):
                                raise RuntimeError(f"{dataset}/{allocation}/{kpi}: T20 {column} differs.")
                            validation.append({"dataset": dataset, "allocation": allocation,
                                               "kpi": kpi, "field": column,
                                               "max_abs_difference": float(delta.max())})
        print(f"{dataset}: T20 indices matched authoritative K3 results", flush=True)
        del responses, records, cached_frames, mean
    indices = pd.concat(all_indices, ignore_index=True)
    for (dataset, profile, kpi), part in indices.groupby(["dataset", "profile", "kpi"]):
        left = part[part["trajectories"] == 20].set_index("group")
        right = part[part["trajectories"] == 40].set_index("group")
        left_values = left["mu_star"].to_dict()
        right_values = right["mu_star"].to_dict()
        comparison, changed_pairs = compare(left_values, right_values)
        comparisons.append({"dataset": dataset, "profile": profile, "kpi": kpi, **comparison})
        for pair in changed_pairs:
            reversals.append({"dataset": dataset, "profile": profile, "kpi": kpi, **pair})
    indices.to_csv(OUTPUT / "morris_indices.csv", index=False)
    pd.concat(response_rows, ignore_index=True).to_csv(OUTPUT / "mean_responses.csv", index=False)
    pd.DataFrame(comparisons).to_csv(OUTPUT / "ranking_comparisons.csv", index=False)
    pd.DataFrame(reversals, columns=["dataset", "profile", "kpi", "group_a", "group_b",
        "t20_separation", "t40_separation", "t20_higher", "t40_higher"]).to_csv(
            OUTPUT / "ranking_reversals.csv", index=False)
    pd.DataFrame(validation).to_csv(OUTPUT / "t20_reconciliation.csv", index=False)
    manifest = {
        "status": "passed", "plan_sha256": plan_sha,
        "final_verification_sha256": recovery._file_sha256(verification_path),
        "analysis_script_sha256": recovery._file_sha256(Path(__file__)),
        "t20_reference_checks": len(validation), "comparison_count": len(comparisons),
        "files": {p.name: recovery._file_sha256(p) for p in OUTPUT.iterdir() if p.is_file()},
        "method": "Morris on the per-configuration mean of seeds 100, 101 and 102; "
                  "nested T20 and T40; four levels; 100 bootstrap resamples; analysis seed 100.",
        "tie_policy": "Leaders include exact ties; top three includes all groups at rank <= 3; "
                      "pairs tied at either endpoint are excluded from strict comparisons.",
        "tolerances": list(TOLERANCES),
    }
    recovery._atomic_json(OUTPUT / "manifest.json", manifest)
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
