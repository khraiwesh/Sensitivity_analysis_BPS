"""Reanalyze corrected saved Configuration G outputs across seed subsets."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
from src.sensitivity_analysis.morris_analysis import morris_analysis  # noqa: E402


RECOVERY = Path(os.environ["LOCALAPPDATA"]) / "BPS_Sensitivity_Analysis" / "recovery"
OUTPUT = Path(__file__).resolve().parent / "data"
KPI_METRICS = {
    "ACT": "cycle_time",
    "APT": "processing_time",
    "AWT": "waiting_time",
}
REQUESTED_K = (1, 2, 3, 5, 8)
SAMPLES_PER_DESIGN = 140
CASES = 3000
NUM_LEVELS = 4
ANALYSIS_SEED = 100
ZERO_TOLERANCE = 1e-12


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def register_source(sources: dict, label: str, path: Path, expected: str | None = None) -> str:
    if not path.is_file():
        raise FileNotFoundError(path)
    digest = file_hash(path)
    if expected is not None and digest != expected:
        raise RuntimeError(f"Hash mismatch for {label}: {path}")
    sources[label] = {"path": str(path), "sha256": digest}
    return digest


def normpath(path: str | Path) -> str:
    return os.path.normcase(str(Path(path)))


def add_observation(
    observations: list,
    pair_fingerprints: dict,
    *,
    dataset: str,
    profile: str,
    sample_id: int,
    seed: int,
    configuration_sha256: str,
    pair_path: Path,
    manifest_sha256: str | None,
    source_kind: str,
    corrected_values: dict | None = None,
    expected_saved_means: dict | None = None,
) -> None:
    manifest_path = pair_path / "manifest.json"
    actual_manifest_hash = file_hash(manifest_path)
    if manifest_sha256 is not None and actual_manifest_hash != manifest_sha256:
        raise RuntimeError(f"Pair manifest hash mismatch: {pair_path}")
    manifest = read_json(manifest_path)
    pair_input = manifest["input"]
    if (manifest["validation_errors"]
            or int(pair_input["total_cases"]) != CASES
            or pair_input["configuration_sha256"] != configuration_sha256
            or int(pair_input["simulation_seed"]) != seed):
        raise RuntimeError(f"Pair inputs or validation status mismatch: {pair_path}")

    process_path = pair_path / "process.parquet"
    process_info = manifest["files"]["process.parquet"]
    process_hash = file_hash(process_path)
    if process_hash != process_info["sha256"] or process_path.stat().st_size != process_info["bytes"]:
        raise RuntimeError(f"Process KPI output hash mismatch: {process_path}")
    process = pd.read_parquet(process_path)
    if process.metric.duplicated().any():
        raise RuntimeError(f"Duplicate process metrics: {process_path}")

    values = {}
    saved_means = {}
    for kpi, metric in KPI_METRICS.items():
        rows = process.loc[process.metric == metric]
        if len(rows) != 1:
            raise RuntimeError(f"Missing process metric {metric}: {process_path}")
        row = rows.iloc[0]
        if int(row["count"]) != CASES or not np.isfinite(float(row["avg"])):
            raise RuntimeError(f"Incomplete or invalid {metric} output: {process_path}")
        saved = float(row["avg"])
        saved_means[kpi] = saved
        if expected_saved_means is not None and not np.isclose(
            saved, expected_saved_means[kpi], rtol=0.0, atol=1e-7
        ):
            raise RuntimeError(f"Audit mean does not reproduce saved {metric}: {pair_path}")
        values[kpi] = (
            float(corrected_values[kpi]) if corrected_values is not None else saved
        )
        if not np.isfinite(values[kpi]):
            raise RuntimeError(f"Invalid corrected {kpi} value: {pair_path}")

    fingerprint = {
        "dataset": dataset,
        "profile": profile,
        "sample_id": sample_id,
        "simulation_seed": seed,
        "configuration_sha256": configuration_sha256,
        "source_kind": source_kind,
        "pair_path": str(pair_path),
        "pair_manifest_sha256": actual_manifest_hash,
        "process_sha256": process_hash,
    }
    key = normpath(pair_path)
    prior = pair_fingerprints.get(key)
    if prior is not None and prior != fingerprint | {
        "dataset": prior["dataset"],
        "profile": prior["profile"],
        "sample_id": prior["sample_id"],
        "simulation_seed": prior["simulation_seed"],
        "configuration_sha256": prior["configuration_sha256"],
        "source_kind": prior["source_kind"],
    }:
        # A pair may occupy multiple design slots; its immutable files and input
        # identity must still match, while slot identity is recorded separately.
        immutable = ("pair_path", "pair_manifest_sha256", "process_sha256", "configuration_sha256",
                     "simulation_seed")
        if any(prior[field] != fingerprint[field] for field in immutable):
            raise RuntimeError(f"Conflicting pair identity: {pair_path}")
    else:
        pair_fingerprints[key] = fingerprint

    observations.append({
        **fingerprint,
        **{f"saved_{key.lower()}": saved_means[key] for key in KPI_METRICS},
        **{f"analysis_{key.lower()}": values[key] for key in KPI_METRICS},
    })


def load_corrected_audit(needed_paths: set[str], sources: dict) -> dict:
    audit_dir = RECOVERY / "working_time_offline_audit"
    corrected_dir = audit_dir / "corrected_robustness_analysis"
    provenance_path = corrected_dir / "provenance.json"
    provenance = read_json(provenance_path)
    plan_path = audit_dir / "plan.json"
    register_source(sources, "calendar_audit_plan", plan_path, provenance["audit_plan_sha256"])
    register_source(sources, "calendar_audit_provenance", provenance_path)

    expected_checkpoint_hashes = provenance["checkpoint_hashes"]
    found = {}
    for checkpoint_string, expected_hash in expected_checkpoint_hashes.items():
        checkpoint = Path(checkpoint_string)
        register_source(sources, f"audit_checkpoint_{checkpoint.stem}", checkpoint, expected_hash)
        payload = read_json(checkpoint)
        for pair in payload["pairs"]:
            key = normpath(pair["path"])
            if key in needed_paths:
                if key in found:
                    raise RuntimeError(f"Duplicate corrected audit pair: {pair['path']}")
                found[key] = pair
    missing = needed_paths - set(found)
    if missing:
        raise RuntimeError(f"Corrected audit missing {len(missing)} required pairs")
    return found


def load_all_observations(sources: dict) -> tuple[pd.DataFrame, dict]:
    records = []
    pair_fingerprints = {}

    allocation_root = RECOVERY / "allocation_replication_t20"
    allocation_plan_path = allocation_root / "plan.json"
    allocation_plan = read_json(allocation_plan_path)
    register_source(sources, "ACR_BPIC2017_allocation_plan", allocation_plan_path)
    allocation_provenance_path = allocation_root / "analysis" / "provenance.csv"
    allocation_provenance = pd.read_csv(allocation_provenance_path)
    register_source(sources, "ACR_BPIC2017_allocation_provenance", allocation_provenance_path)
    corrected_needed = {
        normpath(path) for path in allocation_provenance["source_pair_path"].unique()
    }
    corrected_pairs = load_corrected_audit(corrected_needed, sources)

    for row in allocation_provenance.itertuples(index=False):
        dataset = row.dataset
        if row.profile == "seed13_reference" or row.profile == "extra5":
            profile = "allocation_13"
        else:
            profile = f"allocation_{int(row.profile.split('_')[-1])}"
        corrected = corrected_pairs[normpath(row.source_pair_path)]
        if (corrected["manifest_sha256"] != row.source_manifest_sha256
                or corrected["configuration_sha256"] != row.configuration_sha256
                or corrected["seed"] != int(row.simulation_seed)):
            raise RuntimeError(f"Corrected audit provenance mismatch: {row.source_pair_path}")
        corrected_values = {
            "ACT": corrected["metric_values"]["cycle_time"]["candidate_mean"],
            "APT": corrected["metric_values"]["processing_time"]["candidate_mean"],
            "AWT": corrected["metric_values"]["waiting_time"]["candidate_mean"],
        }
        saved_means = {
            "ACT": corrected["metric_values"]["cycle_time"]["saved_mean"],
            "APT": corrected["metric_values"]["processing_time"]["saved_mean"],
            "AWT": corrected["metric_values"]["waiting_time"]["saved_mean"],
        }
        add_observation(
            records, pair_fingerprints, dataset=dataset, profile=profile,
            sample_id=int(row.sample_id), seed=int(row.simulation_seed),
            configuration_sha256=row.configuration_sha256,
            pair_path=Path(row.source_pair_path),
            manifest_sha256=row.source_manifest_sha256,
            source_kind="final-calendar corrected reconstruction",
            corrected_values=corrected_values, expected_saved_means=saved_means,
        )

    bpic_root = RECOVERY / "independent_validation_t20_k5_v4"
    bpic_plan_path = bpic_root / "plan.json"
    bpic_plan = read_json(bpic_plan_path)
    register_source(sources, "BPIC2012_K5_plan", bpic_plan_path)
    bpic_provenance_path = bpic_root / "analysis" / "provenance.csv"
    bpic_provenance = pd.read_csv(bpic_provenance_path)
    register_source(sources, "BPIC2012_K5_provenance", bpic_provenance_path)
    bpic_summary_path = bpic_root / "analysis" / "summary.json"
    bpic_summary = read_json(bpic_summary_path)
    if bpic_summary.get("status") != "completed":
        raise RuntimeError("BPIC2012 K5 campaign is not complete")
    register_source(sources, "BPIC2012_K5_analysis_summary", bpic_summary_path)
    for row in bpic_provenance.loc[bpic_provenance.dataset == "BPIC_2012"].itertuples(index=False):
        add_observation(
            records, pair_fingerprints, dataset="BPIC_2012",
            profile=f"allocation_{int(row.allocation_seed)}", sample_id=int(row.sample_id),
            seed=int(row.simulation_seed), configuration_sha256=row.configuration_sha256,
            pair_path=Path(row.pair_path), manifest_sha256=row.pair_manifest_sha256,
            source_kind="corrected BPIC2012 K3/K5 saved output",
        )

    sepsis_k3_root = RECOVERY / "sepsis_stage1_t20_k3_20261129"
    sepsis_k3_plan_path = sepsis_k3_root / "plan.json"
    sepsis_k3_plan = read_json(sepsis_k3_plan_path)
    register_source(sources, "Sepsis_K3_plan", sepsis_k3_plan_path)
    sepsis_k3_provenance_path = sepsis_k3_root / "analysis" / "provenance.csv"
    sepsis_k3_provenance = pd.read_csv(sepsis_k3_provenance_path)
    register_source(sources, "Sepsis_K3_provenance", sepsis_k3_provenance_path)
    sepsis_k3_summary_path = sepsis_k3_root / "analysis" / "summary.json"
    sepsis_k3_summary = read_json(sepsis_k3_summary_path)
    if sepsis_k3_summary.get("status") != "completed":
        raise RuntimeError("Sepsis K3 campaign is not complete")
    register_source(sources, "Sepsis_K3_analysis_summary", sepsis_k3_summary_path)
    for row in sepsis_k3_provenance.itertuples(index=False):
        add_observation(
            records, pair_fingerprints, dataset="Sepsis",
            profile=f"allocation_{int(row.allocation_seed)}", sample_id=int(row.sample_id),
            seed=int(row.simulation_seed), configuration_sha256=row.configuration_sha256,
            pair_path=Path(row.pair_path), manifest_sha256=row.pair_manifest_sha256,
            source_kind="corrected Sepsis K3 saved output",
        )

    sepsis_k5_root = RECOVERY / "sepsis_stage1_t20_k5_extension_20261130"
    sepsis_k5_plan_path = sepsis_k5_root / "plan.json"
    sepsis_k5_plan = read_json(sepsis_k5_plan_path)
    register_source(sources, "Sepsis_K5_extension_plan", sepsis_k5_plan_path)
    sepsis_k5_summary_path = sepsis_k5_root / "analysis_k3_k5" / "summary.json"
    sepsis_k5_summary = read_json(sepsis_k5_summary_path)
    if sepsis_k5_summary.get("status") != "completed":
        raise RuntimeError("Sepsis K5 extension is not complete")
    register_source(sources, "Sepsis_K5_analysis_summary", sepsis_k5_summary_path)
    sepsis_k5_data = sepsis_k5_plan["datasets"]["Sepsis"]
    for allocation_seed, profile_data in sepsis_k5_data["profiles"].items():
        occurrences = profile_data["occurrences"]
        for sample_key, digest in occurrences.items():
            sample_id = int(sample_key)
            parent_rows = sepsis_k3_provenance.loc[
                (sepsis_k3_provenance.allocation_seed == int(allocation_seed))
                & (sepsis_k3_provenance.sample_id == sample_id)
            ]
            if len(parent_rows) != 3 or set(parent_rows.configuration_sha256) != {digest}:
                raise RuntimeError("Sepsis K5 configuration differs from its verified K3 parent")
            for seed in sepsis_k5_plan["settings"]["simulation_seeds"]:
                pair_path = (
                    sepsis_k5_root / "Sepsis" / "cache" / f"{digest}_seed_{seed}"
                )
                add_observation(
                    records, pair_fingerprints, dataset="Sepsis",
                    profile=f"allocation_{int(allocation_seed)}", sample_id=sample_id,
                    seed=int(seed), configuration_sha256=digest, pair_path=pair_path,
                    manifest_sha256=None,
                    source_kind="corrected Sepsis K5 extension saved output",
                )

    call_root = RECOVERY / "callcenter_configuration_g_t20_k3_20261130"
    call_plan_path = call_root / "plan.json"
    call_plan = read_json(call_plan_path)
    register_source(sources, "CallCenter_K3_plan", call_plan_path)
    call_provenance_path = call_root / "analysis" / "provenance.csv"
    call_provenance = pd.read_csv(call_provenance_path)
    register_source(sources, "CallCenter_K3_provenance", call_provenance_path)
    call_summary_path = call_root / "analysis" / "summary.json"
    call_summary = read_json(call_summary_path)
    if call_summary.get("status") != "completed":
        raise RuntimeError("CallCenter K3 campaign is not complete")
    register_source(sources, "CallCenter_K3_analysis_summary", call_summary_path)
    for row in call_provenance.itertuples(index=False):
        add_observation(
            records, pair_fingerprints, dataset="CallCenter",
            profile=f"allocation_{int(row.allocation_seed)}", sample_id=int(row.sample_id),
            seed=int(row.simulation_seed), configuration_sha256=row.configuration_sha256,
            pair_path=Path(row.pair_path), manifest_sha256=row.pair_manifest_sha256,
            source_kind="corrected CallCenter K3 saved output",
        )

    frame = pd.DataFrame(records)
    if frame.duplicated(["dataset", "profile", "sample_id", "simulation_seed"]).any():
        raise RuntimeError("Duplicate dataset/profile/sample/seed observation")
    for (dataset, profile, seed), group in frame.groupby(
        ["dataset", "profile", "simulation_seed"], sort=False
    ):
        expected = set(range(SAMPLES_PER_DESIGN))
        if set(group.sample_id.astype(int)) != expected or len(group) != SAMPLES_PER_DESIGN:
            raise RuntimeError(f"Incomplete 140-sample seed vector: {dataset}/{profile}/{seed}")
    return frame, pair_fingerprints


def design_for(dataset: str, sources: dict) -> tuple[dict, np.ndarray]:
    if dataset in ("ACR", "BPIC_2017"):
        plan = read_json(RECOVERY / "allocation_replication_t20" / "plan.json")
        path = Path(plan["datasets"][dataset]["reference_design_path"])
    elif dataset == "BPIC_2012":
        plan = read_json(RECOVERY / "independent_validation_t20_k5_v4" / "plan.json")
        path = Path(plan["datasets"][dataset]["design_path"])
    elif dataset == "Sepsis":
        plan = read_json(RECOVERY / "sepsis_stage1_t20_k3_20261129" / "plan.json")
        path = Path(plan["datasets"][dataset]["design_path"])
    elif dataset == "CallCenter":
        plan = read_json(RECOVERY / "callcenter_configuration_g_t20_k3_20261130" / "plan.json")
        path = Path(plan["datasets"][dataset]["design_path"])
    else:
        raise ValueError(f"Unexpected dataset: {dataset}")
    expected_hash = plan.get("files", {}).get(str(path))
    digest = register_source(sources, f"{dataset}_Morris_design", path, expected_hash)
    design = read_json(path)
    samples = np.asarray(design["samples"][:SAMPLES_PER_DESIGN], dtype=float)
    problem = design["problem"]
    if samples.shape[0] != SAMPLES_PER_DESIGN or samples.shape[1] != int(problem["num_vars"]):
        raise RuntimeError(f"Unexpected Morris design shape for {dataset}: {samples.shape}")
    if len(dict.fromkeys(problem.get("groups", problem["names"]))) != 6:
        raise RuntimeError(f"Expected six Configuration G groups for {dataset}")
    return problem, samples


def morris_scores(problem: dict, samples: np.ndarray, response: np.ndarray) -> pd.DataFrame:
    data = pd.DataFrame({
        "sample_id": np.arange(SAMPLES_PER_DESIGN),
        "num_cases": np.full(SAMPLES_PER_DESIGN, CASES),
        "avg": response,
    })
    scores = morris_analysis(
        stat_type="avg",
        df_output_metric=data,
        problem=problem,
        samples=samples,
        conf_level=0.95,
        num_levels=NUM_LEVELS,
        seed=ANALYSIS_SEED,
        cases_list=[CASES],
        expected_total_samples=SAMPLES_PER_DESIGN,
    )
    scores["rank"] = scores.mu_star.rank(method="min", ascending=False)
    return scores.set_index("name")


def top_set(scores: pd.DataFrame, k: int) -> set[str]:
    ordered = scores.mu_star.sort_values(ascending=False)
    threshold = float(ordered.iloc[min(k - 1, len(ordered) - 1)])
    return set(ordered.index[ordered.to_numpy() >= threshold - ZERO_TOLERANCE])


def compare_scores(reference: pd.DataFrame, current: pd.DataFrame) -> dict:
    ref = reference.reindex(sorted(reference.index))
    cur = current.reindex(ref.index)
    ref_values = ref.mu_star.to_numpy(dtype=float)
    cur_values = cur.mu_star.to_numpy(dtype=float)
    comparable = []
    for i, j in itertools.combinations(range(len(ref_values)), 2):
        ref_sign = np.sign(ref_values[i] - ref_values[j])
        cur_sign = np.sign(cur_values[i] - cur_values[j])
        if ref_sign != 0 and cur_sign != 0:
            comparable.append(ref_sign == cur_sign)
    total_reference = float(np.abs(ref_values).sum())
    rank_reference = ref["rank"].to_numpy(dtype=float)
    rank_current = cur["rank"].to_numpy(dtype=float)
    rank_spearman = (
        float(np.corrcoef(rank_reference, rank_current)[0, 1])
        if np.std(rank_reference) > 0 and np.std(rank_current) > 0
        else float("nan")
    )
    informative = (
        float(np.max(ref_values) - np.min(ref_values)) > ZERO_TOLERANCE
        and float(np.max(np.abs(ref_values))) > ZERO_TOLERANCE
    )
    unique_leader = len(top_set(ref, 1)) == 1
    reference_has_ties = any(
        abs(ref_values[i] - ref_values[j]) <= ZERO_TOLERANCE
        for i, j in itertools.combinations(range(len(ref_values)), 2)
    )
    subset_has_ties = any(
        abs(cur_values[i] - cur_values[j]) <= ZERO_TOLERANCE
        for i, j in itertools.combinations(range(len(cur_values)), 2)
    )
    rank_pattern_match = bool(np.array_equal(rank_reference, rank_current))
    return {
        "reference_informative": informative,
        "unique_reference_leader": unique_leader,
        "reference_has_ties": reference_has_ties,
        "subset_has_ties": subset_has_ties,
        "full_rank_comparable": not (reference_has_ties or subset_has_ties),
        "leader_set_match": top_set(ref, 1) == top_set(cur, 1),
        "top3_set_match": top_set(ref, 3) == top_set(cur, 3),
        "top3_overlap": len(top_set(ref, 3) & top_set(cur, 3)),
        "full_rank_match": rank_pattern_match if not (
            reference_has_ties or subset_has_ties
        ) else float("nan"),
        "rank_tie_pattern_match": rank_pattern_match,
        "rank_spearman": rank_spearman,
        "pairwise_order_agreement": float(np.mean(comparable)) if comparable else float("nan"),
        "comparable_group_pairs": len(comparable),
        "relative_mu_star_l1_error": (
            float(np.abs(cur_values - ref_values).sum() / total_reference)
            if total_reference > ZERO_TOLERANCE else float("nan")
        ),
        "reference_leader_groups": "|".join(sorted(top_set(ref, 1))),
        "subset_leader_groups": "|".join(sorted(top_set(cur, 1))),
        "reference_top3_groups": "|".join(sorted(top_set(ref, 3))),
        "subset_top3_groups": "|".join(sorted(top_set(cur, 3))),
    }


def analyze_subsets(frame: pd.DataFrame, sources: dict) -> tuple[pd.DataFrame, ...]:
    subset_rows = []
    index_rows = []
    reference_rows = []
    datasets = sorted(frame.dataset.unique())
    for dataset in datasets:
        problem, samples = design_for(dataset, sources)
        profiles = sorted(frame.loc[frame.dataset == dataset, "profile"].unique())
        for profile in profiles:
            group = frame.loc[(frame.dataset == dataset) & (frame.profile == profile)]
            seeds = sorted(group.simulation_seed.astype(int).unique())
            vectors = {}
            for kpi in KPI_METRICS:
                vectors[kpi] = {
                    seed: (
                        group.loc[group.simulation_seed == seed]
                        .set_index("sample_id")
                        .loc[range(SAMPLES_PER_DESIGN), f"analysis_{kpi.lower()}"]
                        .to_numpy(dtype=float)
                    )
                    for seed in seeds
                }
                reference_response = np.mean(
                    np.stack([vectors[kpi][seed] for seed in seeds]), axis=0
                )
                reference_scores = morris_scores(problem, samples, reference_response)
                reference_rows.extend(
                    {
                        "dataset": dataset,
                        "profile": profile,
                        "kpi": kpi,
                        "available_seed_count": len(seeds),
                        "available_seeds": "+".join(map(str, seeds)),
                        "group": group_name,
                        "reference_mu_star": float(row.mu_star),
                        "reference_mu_star_conf": float(row.mu_star_conf),
                        "reference_rank": float(row["rank"]),
                    }
                    for group_name, row in reference_scores.iterrows()
                )
                reference_scale = float(reference_scores.mu_star.abs().sum())
                reference_informative = (
                    float(reference_scores.mu_star.max() - reference_scores.mu_star.min())
                    > ZERO_TOLERANCE
                    and float(reference_scores.mu_star.abs().max()) > ZERO_TOLERANCE
                )
                response_scale = float(np.mean(np.abs(reference_response)))
                subset_sizes = [k for k in REQUESTED_K if k <= len(seeds)]
                for k in subset_sizes:
                    for subset_number, seed_subset in enumerate(itertools.combinations(seeds, k), 1):
                        response = np.mean(
                            np.stack([vectors[kpi][seed] for seed in seed_subset]), axis=0
                        )
                        errors = response - reference_response
                        abs_errors = np.abs(errors)
                        rmse = float(np.sqrt(np.mean(np.square(errors))))
                        scores = morris_scores(problem, samples, response)
                        comparison = compare_scores(reference_scores, scores)
                        subset_id = f"{k}-" + "-".join(map(str, seed_subset))
                        is_prefix = tuple(seed_subset) == tuple(seeds[:k])
                        subset_rows.append({
                            "dataset": dataset,
                            "profile": profile,
                            "kpi": kpi,
                            "available_seed_count": len(seeds),
                            "available_seeds": "+".join(map(str, seeds)),
                            "replication_count": k,
                            "subset_id": subset_id,
                            "subset_seeds": "+".join(map(str, seed_subset)),
                            "subset_count_for_k": len(list(itertools.combinations(seeds, k))),
                            "is_nested_low_seed_prefix": is_prefix,
                            "is_full_available_seed_reference": k == len(seeds),
                            "mean_bias": float(np.mean(errors)),
                            "mean_absolute_error": float(np.mean(abs_errors)),
                            "median_absolute_error": float(np.median(abs_errors)),
                            "p90_absolute_error": float(np.quantile(abs_errors, 0.90)),
                            "rmse": rmse,
                            "normalized_rmse": (
                                rmse / response_scale if response_scale > ZERO_TOLERANCE
                                else float("nan")
                            ),
                            "reference_mean_absolute_response": response_scale,
                            "reference_mu_star_l1": reference_scale,
                            **comparison,
                        })
                        for group_name, row in scores.iterrows():
                            reference_index = reference_scores.loc[group_name]
                            index_rows.append({
                                "dataset": dataset,
                                "profile": profile,
                                "kpi": kpi,
                                "available_seed_count": len(seeds),
                                "replication_count": k,
                                "subset_id": subset_id,
                                "subset_seeds": "+".join(map(str, seed_subset)),
                                "is_nested_low_seed_prefix": is_prefix,
                                "is_full_available_seed_reference": k == len(seeds),
                                "reference_informative": reference_informative,
                                "group": group_name,
                                "mu_star": float(row.mu_star),
                                "mu_star_conf_95": float(row.mu_star_conf),
                                "rank": float(row["rank"]),
                                "reference_mu_star": float(reference_index.mu_star),
                                "reference_mu_star_conf_95": float(reference_index.mu_star_conf),
                                "reference_rank": float(reference_index["rank"]),
                                "absolute_mu_star_error": abs(
                                    float(row.mu_star) - float(reference_index.mu_star)
                                ),
                                "relative_mu_star_error": (
                                    abs(float(row.mu_star) - float(reference_index.mu_star))
                                    / abs(float(reference_index.mu_star))
                                    if abs(float(reference_index.mu_star)) > ZERO_TOLERANCE
                                    else float("nan")
                                ),
                                "mu_star_conf_95_over_index": (
                                    float(row.mu_star_conf) / abs(float(row.mu_star))
                                    if abs(float(row.mu_star)) > ZERO_TOLERANCE
                                    else float("nan")
                                ),
                            })

    subsets = pd.DataFrame(subset_rows)
    indices = pd.DataFrame(index_rows)
    references = pd.DataFrame(reference_rows)
    profile_summary = subsets.groupby(
        ["dataset", "profile", "kpi", "available_seed_count", "replication_count"],
        as_index=False,
    ).agg(
        subset_count=("subset_id", "nunique"),
        nested_prefix_rows=("is_nested_low_seed_prefix", "sum"),
        informative_reference=("reference_informative", "first"),
        unique_leader_reference=("unique_reference_leader", "first"),
        leader_set_match_rate=("leader_set_match", "mean"),
        top3_set_match_rate=("top3_set_match", "mean"),
        median_top3_overlap=("top3_overlap", "median"),
        full_rank_match_rate=("full_rank_match", "mean"),
        comparable_full_rank_subsets=("full_rank_comparable", "sum"),
        tie_pattern_match_rate=("rank_tie_pattern_match", "mean"),
        median_pairwise_order_agreement=("pairwise_order_agreement", "median"),
        median_rank_spearman=("rank_spearman", "median"),
        median_kpi_nrmse=("normalized_rmse", "median"),
        p90_kpi_nrmse=("normalized_rmse", lambda x: float(x.quantile(0.90))),
        median_kpi_mae=("mean_absolute_error", "median"),
        median_kpi_p90_abs_error=("p90_absolute_error", "median"),
        median_relative_mu_star_l1_error=("relative_mu_star_l1_error", "median"),
    )
    profile_summary["informative_leader_match_rate"] = profile_summary.apply(
        lambda row: (
            row.leader_set_match_rate if row.informative_reference
            and row.unique_leader_reference else float("nan")
        ), axis=1
    )
    comparison_profiles = profile_summary.loc[
        profile_summary.replication_count < profile_summary.available_seed_count
    ].copy()
    dataset_summary = comparison_profiles.groupby(
        ["dataset", "kpi", "replication_count"], as_index=False
    ).agg(
        comparison_profiles=("profile", "nunique"),
        total_seed_subsets=("subset_count", "sum"),
        informative_profiles=("informative_reference", "sum"),
        median_profile_leader_match=("informative_leader_match_rate", "median"),
        min_profile_leader_match=("informative_leader_match_rate", "min"),
        max_profile_leader_match=("informative_leader_match_rate", "max"),
        median_profile_top3_match=("top3_set_match_rate", "median"),
        min_profile_top3_match=("top3_set_match_rate", "min"),
        max_profile_top3_match=("top3_set_match_rate", "max"),
        median_profile_full_rank_match=("full_rank_match_rate", "median"),
        min_profile_full_rank_match=("full_rank_match_rate", "min"),
        max_profile_full_rank_match=("full_rank_match_rate", "max"),
        median_profile_kpi_nrmse=("median_kpi_nrmse", "median"),
        p90_profile_kpi_nrmse=("p90_kpi_nrmse", "median"),
        median_profile_kpi_mae=("median_kpi_mae", "median"),
        median_profile_relative_mu_star_l1_error=(
            "median_relative_mu_star_l1_error", "median"
        ),
    )
    reference_only = profile_summary.loc[
        profile_summary.replication_count == profile_summary.available_seed_count
    ].groupby(["dataset", "kpi", "replication_count"]).profile.nunique()
    dataset_summary["reference_only_profiles"] = [
        int(reference_only.get((row.dataset, row.kpi, row.replication_count), 0))
        for row in dataset_summary.itertuples(index=False)
    ]
    group_summary = indices.groupby(
        ["dataset", "profile", "kpi", "replication_count", "group"],
        as_index=False,
    ).agg(
        subset_count=("subset_id", "nunique"),
        reference_informative=("reference_informative", "first"),
        reference_mu_star=("reference_mu_star", "first"),
        reference_mu_star_conf_95=("reference_mu_star_conf_95", "first"),
        reference_rank=("reference_rank", "first"),
        mu_star_median=("mu_star", "median"),
        mu_star_p10=("mu_star", lambda x: float(x.quantile(0.10))),
        mu_star_p90=("mu_star", lambda x: float(x.quantile(0.90))),
        mu_star_min=("mu_star", "min"),
        mu_star_max=("mu_star", "max"),
        mu_star_conf_95_median=("mu_star_conf_95", "median"),
        mu_star_conf_95_over_index_median=("mu_star_conf_95_over_index", "median"),
        relative_mu_star_error_median=("relative_mu_star_error", "median"),
    )
    return subsets, indices, references, profile_summary, dataset_summary, group_summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty output: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    sources = {}
    frame, pair_fingerprints = load_all_observations(sources)

    for dataset in sorted(frame.dataset.unique()):
        per_profile = frame.loc[frame.dataset == dataset].groupby("profile").agg(
            slots=("sample_id", "size"),
            configurations=("configuration_sha256", "nunique"),
            seeds=("simulation_seed", "nunique"),
        )
        if len(per_profile) != 6:
            raise RuntimeError(f"Expected six fixed allocation profiles for {dataset}")

    outputs = analyze_subsets(frame, sources)
    names = (
        "seed_subset_kpi_and_ranking_metrics.csv",
        "seed_subset_morris_indices.csv",
        "full_available_seed_reference_indices.csv",
        "profile_level_stability_summary.csv",
        "dataset_level_stability_summary.csv",
        "group_level_index_summary.csv",
        "input_pair_mapping.csv",
    )
    tables = dict(zip(names[:6], outputs))
    # Keep one row per actual provenance slot in the mapping, not only one per
    # unique pair: this preserves duplicate-configuration/allocation reuse.
    tables["input_pair_mapping.csv"] = frame[[
        "dataset", "profile", "sample_id", "simulation_seed",
        "configuration_sha256", "source_kind", "pair_path",
        "pair_manifest_sha256", "process_sha256",
    ]].drop_duplicates().sort_values(
        ["dataset", "profile", "sample_id", "simulation_seed"]
    )

    file_records = {}
    for name, table in tables.items():
        path = output_dir / name
        table.to_csv(path, index=False)
        file_records[name] = {
            "rows": len(table),
            "sha256": file_hash(path),
            "bytes": path.stat().st_size,
        }

    coverage = {}
    for (dataset, profile), group in frame.groupby(["dataset", "profile"], sort=True):
        coverage.setdefault(dataset, {})[profile] = {
            "slots": len(group),
            "samples_per_seed": int(group.groupby("simulation_seed").sample_id.nunique().min()),
            "simulation_seeds": sorted(group.simulation_seed.astype(int).unique().tolist()),
            "unique_pairs": int(group.pair_path.nunique()),
            "source_kpi_semantics": sorted(group.source_kind.unique().tolist()),
        }
    pair_fingerprint_text = "\n".join(
        "|".join(str(item[key]) for key in (
            "pair_path", "pair_manifest_sha256", "process_sha256",
            "configuration_sha256", "simulation_seed",
        ))
        for _, item in sorted(pair_fingerprints.items())
    )
    input_manifest = {
        "status": "completed",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "analysis_script": str(Path(__file__).resolve()),
        "analysis_script_sha256": file_hash(Path(__file__)),
        "settings": {
            "cases_per_simulation": CASES,
            "morris_trajectories": 20,
            "morris_levels": NUM_LEVELS,
            "morris_analysis_seed": ANALYSIS_SEED,
            "seed_subset_sizes": list(REQUESTED_K),
            "subset_method": "all combinations of available simulation seeds within each fixed allocation profile",
            "kpi_reference": "configuration-wise mean over all available seeds in the same profile",
            "kpi_error_scale": "RMSE divided by mean absolute reference response across the 140 configurations",
            "ranking_reference": "Morris indices computed from the same profile's all-available-seed mean response",
            "index_uncertainty": "SALib 95% bootstrap half-width across the 20 Morris trajectories; separate from seed-subset variability",
            "simulations_launched": 0,
            "configuration_g_modified": False,
        },
        "dataset_coverage": coverage,
        "unique_pair_count": len(pair_fingerprints),
        "pair_fingerprint_sha256": hashlib.sha256(pair_fingerprint_text.encode("utf-8")).hexdigest(),
        "input_sources": sources,
        "output_files": file_records,
        "analysis_runtime_seconds": round(time.monotonic() - started, 3),
    }
    manifest_path = output_dir / "provenance.json"
    manifest_path.write_text(json.dumps(input_manifest, indent=2), encoding="utf-8")
    print(json.dumps({
        "status": "completed",
        "output_dir": str(output_dir),
        "input_slots": len(frame),
        "unique_pairs": len(pair_fingerprints),
        "dataset_profile_counts": {
            key: len(value) for key, value in coverage.items()
        },
        "outputs": file_records,
        "analysis_runtime_seconds": input_manifest["analysis_runtime_seconds"],
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
