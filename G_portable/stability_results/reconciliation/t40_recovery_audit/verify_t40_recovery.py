import gc
import json
import math
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from execute_t40_recovery import DESTINATION, ORIGINAL, load_plan, verify_guard, verify_smokes
from t40_occurrences import occurrence_reference, remap_process_frame

ALLOCATIONS = (1, 7, 13, 29, 53, 97)
SEEDS = (100, 101, 102)


def verified_frame(path, data, digest, item, seed):
    expected = recovery._pair_input(
        sample_id=item["sample_id"], configuration_sha256=digest, seed=seed,
        bpmn_sha256=data["bpmn_sha256"],
    )
    range_recovery._verified_existing(path, expected)
    cases = pd.read_parquet(path / "diagnostics" / "cases.parquet")
    frame = pd.read_parquet(path / "process.parquet")
    process = frame.set_index("metric")
    for metric in recovery.PROCESS_METRICS:
        values = cases[f"{metric}_s"].to_numpy(dtype=float)
        row = process.loc[metric]
        for field, value in (
            ("avg", float(np.mean(values))), ("total", float(np.sum(values))),
            ("min", float(np.min(values))), ("max", float(np.max(values))),
        ):
            if not math.isclose(float(row[field]), value, rel_tol=1e-12, abs_tol=1e-6):
                raise RuntimeError(f"Cached process {metric}/{field} differs: {path}")
    return frame, recovery._file_sha256(path / "manifest.json")


def main():
    plan, plan_sha = load_plan()
    verify_smokes(plan, plan_sha)
    progress = campaign.read(DESTINATION / "campaign_progress.json")
    if progress["status"] != "passed" or progress["plan_sha256"] != plan_sha:
        raise RuntimeError("The simulation campaign is incomplete or has failed.")
    if progress["bpic_pairs_reused"] != 1905:
        raise RuntimeError("The expected BPIC 2012 cache reuse did not occur.")
    result_path = DESTINATION / "final_verification.json"
    if result_path.exists():
        raise RuntimeError("Final verification already exists; refusing to overwrite.")
    started = time.monotonic()
    result = {
        "status": "running", "plan_sha256": plan_sha,
        "campaign_progress_sha256": recovery._file_sha256(DESTINATION / "campaign_progress.json"),
        "verification_script_sha256": recovery._file_sha256(Path(__file__)),
        "datasets": {},
    }
    recovery._atomic_json(result_path, result)
    try:
        for dataset, data in plan["datasets"].items():
            ref = plan["source_t20_plans"][dataset]
            source_path = Path(ref["plan_path"])
            if recovery._file_sha256(source_path) != ref["plan_sha256"]:
                raise RuntimeError(f"{dataset}: T20 source plan changed.")
            source = campaign.read(source_path)["datasets"][dataset]
            design = campaign.read(data["design_path"])
            if (recovery._file_sha256(Path(data["design_path"])) != data["design_sha256"]
                    or len(design["samples"]) != 280):
                raise RuntimeError(f"{dataset}: T40 design identity changed.")
            t20_cache = source_path.parent / dataset / "cache"
            t40_cache = (ORIGINAL if dataset == "BPIC_2012" else DESTINATION) / dataset / "cache"
            provenance_path = DESTINATION / dataset / "t40_provenance.jsonl"
            provenance_path.parent.mkdir(parents=True, exist_ok=True)
            if provenance_path.exists():
                raise RuntimeError(f"Provenance output already exists: {provenance_path}")
            cache = {}
            source_counts = {"T20": 0, "T40": 0, "T20_suffix_reuse": 0}
            slots = 0
            with provenance_path.open("x", encoding="utf-8") as provenance:
                for allocation in ALLOCATIONS:
                    run_frames = []
                    for seed in SEEDS:
                        pieces = []
                        for sample in range(280):
                            if sample < 140:
                                source_data = source
                                digest, item, kind = occurrence_reference(source, allocation, sample)
                                pair_root = t20_cache
                                origin = "T20"
                            else:
                                source_data = data
                                digest, item, kind = occurrence_reference(data, allocation, sample)
                                pair_root = t20_cache if kind == "prefix_reused" else t40_cache
                                origin = "T20_suffix_reuse" if kind == "prefix_reused" else "T40"
                            key = (str(pair_root), digest, seed)
                            if key not in cache:
                                path = pair_root / recovery._pair_key(digest, seed)
                                cache[key] = verified_frame(path, source_data, digest, item, seed)
                            frame, manifest_sha = cache[key]
                            remapped = remap_process_frame(frame, item["sample_id"], sample)
                            pieces.append(remapped)
                            provenance.write(json.dumps({
                                "dataset": dataset, "allocation_seed": allocation,
                                "sample_id": sample, "simulation_seed": seed,
                                "configuration_sha256": digest, "source_kind": origin,
                                "source_sample_id": item["sample_id"],
                                "pair_path": str(pair_root / recovery._pair_key(digest, seed)),
                                "pair_manifest_sha256": manifest_sha,
                            }) + "\n")
                            source_counts[origin] += 1
                            slots += 1
                        combined = pd.concat(pieces, ignore_index=True)
                        recovery._validate_process_frame(combined, set(range(280)))
                        if not (combined["count"].astype(int) == 3000).all():
                            raise RuntimeError(f"{dataset}/{allocation}/{seed}: case count mismatch.")
                        run_frames.append(combined)
                    combined = pd.concat(run_frames, ignore_index=True)
                    counts = combined.groupby(["sample_id", "metric"]).size()
                    means = combined.groupby(["sample_id", "metric"])["avg"].mean()
                    if (len(counts) != 280 * len(recovery.PROCESS_METRICS)
                            or not (counts == 3).all() or not np.isfinite(means).all()):
                        raise RuntimeError(f"{dataset}/{allocation}: incomplete K3 mean-response grid.")
                    print(f"{dataset} allocation {allocation}: verified T40 occurrence grid", flush=True)
                    del run_frames, combined
                    gc.collect()
            if slots != 280 * len(ALLOCATIONS) * len(SEEDS):
                raise RuntimeError(f"{dataset}: occurrence coverage differs.")
            expected_unique = (
                len(source["unique"]) * len(SEEDS) + data["unique_simulations"]
            )
            if len(cache) != expected_unique:
                raise RuntimeError(f"{dataset}: unique cache coverage differs.")
            result["datasets"][dataset] = {
                "occurrence_seed_slots_verified": slots,
                "unique_pairs_verified": len(cache),
                "source_slot_counts": source_counts,
                "provenance_sha256": recovery._file_sha256(provenance_path),
                "mean_response_grid": "passed",
            }
            result["elapsed_seconds"] = time.monotonic() - started
            recovery._atomic_json(result_path, result)
            print(f"{dataset}: all {slots} slots and {len(cache)} unique pairs verified", flush=True)
            del cache
            gc.collect()
        verify_guard()
        if recovery._file_sha256(Path(__file__)) != result["verification_script_sha256"]:
            raise RuntimeError("Final verifier changed during execution.")
        if recovery._file_sha256(DESTINATION / "campaign_progress.json") != result["campaign_progress_sha256"]:
            raise RuntimeError("Campaign progress changed during final verification.")
        result["status"] = "passed"
        result["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(result_path, result)
        print(json.dumps(result, indent=2), flush=True)
    except Exception:
        result["status"] = "failed"
        result["error_traceback"] = traceback.format_exc()
        result["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(result_path, result)
        raise


if __name__ == "__main__":
    main()
