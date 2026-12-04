import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))

import reconstruct_configuration_g_kpis as reconstruction
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery

CAMPAIGN = (
    Path.home()
    / "AppData"
    / "Local"
    / "BPS_Sensitivity_Analysis"
    / "recovery"
    / "exp3_morris_t40_extension_20261202"
)
RESULT = Path(__file__).with_name("audit_t40_bpic2012_result.json")
RESUMED_RESULT = Path(__file__).with_name("audit_t40_bpic2012_resumed_result.json")
EXPECTED_PLAN_SHA = "146a9023e133eeecfc815be39f0c8bc917a9961b4affc9371cda9f8a4c512f44"


def save(payload):
    recovery._atomic_json(RESUMED_RESULT, payload)


def main():
    plan_path = CAMPAIGN / "plan.json"
    if recovery._file_sha256(plan_path) != EXPECTED_PLAN_SHA:
        raise RuntimeError("The original extension plan hash changed.")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    data = plan["datasets"]["BPIC_2012"]
    if len(data["unique"]) != 635 or data["unique_simulations"] != 1905:
        raise RuntimeError("BPIC 2012 unique-pair count differs from the plan.")
    if recovery._file_sha256(Path(data["bpmn_path"])) != data["bpmn_sha256"]:
        raise RuntimeError("BPIC 2012 BPMN changed.")
    expected_names = {
        recovery._pair_key(digest, seed)
        for digest in data["unique"]
        for seed in (100, 101, 102)
    }
    cache = CAMPAIGN / "BPIC_2012" / "cache"
    actual_names = {p.name for p in cache.iterdir() if p.is_dir()}
    if actual_names != expected_names:
        raise RuntimeError("BPIC 2012 cache directory coverage differs from the plan.")
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if result["plan_sha256"] != EXPECTED_PLAN_SHA or result["pairs_verified"] != 1480:
        raise RuntimeError("Unexpected checkpoint; refusing to resume.")
    if result["cases_reconstructed"] != 1480 * 3000:
        raise RuntimeError("Checkpoint case count differs from the verified pair count.")
    skip_pairs = result["pairs_verified"]
    result["status"] = "running"
    result["previous_checkpoint_file_sha256"] = recovery._file_sha256(RESULT)
    result["previous_elapsed_seconds"] = result["elapsed_seconds"]
    result["resume_started_unix"] = time.time()
    result["remaining_pairs_verified"] = 0
    save(result)
    chunk_cache = {}
    pair_index = 0
    try:
        for digest, item in data["unique"].items():
            chunk_path = Path(item["chunk"])
            if str(chunk_path) not in chunk_cache:
                if recovery._file_sha256(chunk_path) != plan["files"][str(chunk_path)]:
                    raise RuntimeError(f"Configuration chunk changed: {chunk_path}")
                chunk_cache = {
                    str(chunk_path): json.loads(chunk_path.read_text(encoding="utf-8"))
                }
            config = chunk_cache[str(chunk_path)][str(item["sample_id"])]
            if recovery._canonical_sha256(config) != digest:
                raise RuntimeError(f"Configuration hash mismatch: {digest}")
            if range_recovery._ordered_hash(config) != item["ordered_sha256"]:
                raise RuntimeError(f"Configuration order mismatch: {digest}")
            for seed in (100, 101, 102):
                pair_index += 1
                if pair_index <= skip_pairs:
                    continue
                path = cache / recovery._pair_key(digest, seed)
                expected = recovery._pair_input(
                    sample_id=item["sample_id"],
                    configuration_sha256=digest,
                    seed=seed,
                    bpmn_sha256=data["bpmn_sha256"],
                )
                manifest = range_recovery._verified_existing(path, expected)
                cases = pd.read_parquet(path / "diagnostics" / "cases.parquet")
                events = pd.read_parquet(path / "diagnostics" / "events.parquet")
                process = pd.read_parquet(path / "process.parquet").set_index("metric")
                if set(cases["sample_id"]) != {item["sample_id"]}:
                    raise RuntimeError(f"Case sample identifiers differ: {path}")
                if set(cases["simulation_seed"]) != {seed}:
                    raise RuntimeError(f"Case seed identifiers differ: {path}")
                reconstructed = reconstruction.reconstruct(cases, events, config)
                reconstruction.verify_prior(cases, reconstructed)
                reconstructed = reconstructed.set_index("case_id").loc[cases["case_id"]]
                for metric in recovery.PROCESS_METRICS:
                    values = cases[f"{metric}_s"].to_numpy(dtype=float)
                    calculated = reconstructed[f"{metric}_s"].to_numpy(dtype=float)
                    error = float(np.max(np.abs(values - calculated)))
                    result["max_case_reconstruction_abs_error_s"][metric] = max(
                        result["max_case_reconstruction_abs_error_s"].get(metric, 0), error
                    )
                    row = process.loc[metric]
                    for field, value in (
                        ("avg", float(np.mean(values))),
                        ("total", float(np.sum(values))),
                        ("min", float(np.min(values))),
                        ("max", float(np.max(values))),
                    ):
                        if not math.isclose(
                            float(row[field]), value, rel_tol=1e-12, abs_tol=1e-6
                        ):
                            raise RuntimeError(f"Process {metric}/{field} differs: {path}")
                    mean_error = abs(float(row["avg"]) - float(np.mean(values)))
                    result["max_process_mean_abs_error_s"][metric] = max(
                        result["max_process_mean_abs_error_s"].get(metric, 0), mean_error
                    )
                result["pairs_verified"] += 1
                result["remaining_pairs_verified"] += 1
                result["cases_reconstructed"] += len(cases)
                result["event_rows"] += manifest["event_rows"]
                if result["pairs_verified"] % 20 == 0:
                    result["resume_elapsed_seconds"] = time.time() - result["resume_started_unix"]
                    save(result)
                    print("Verified BPIC pairs:", result["pairs_verified"], flush=True)
        if pair_index != 1905 or result["remaining_pairs_verified"] != 425:
            raise RuntimeError("Resumed verification coverage is incomplete.")
        result["status"] = "passed"
        result["resume_elapsed_seconds"] = time.time() - result["resume_started_unix"]
        save(result)
        print(json.dumps(result, indent=2), flush=True)
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = repr(exc)
        result["resume_elapsed_seconds"] = time.time() - result["resume_started_unix"]
        save(result)
        raise


if __name__ == "__main__":
    main()
