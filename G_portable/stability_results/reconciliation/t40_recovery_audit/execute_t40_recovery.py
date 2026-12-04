import argparse
import gc
import json
import math
import sys
import time
import traceback
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import reconstruct_configuration_g_kpis as reconstruction
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from prepare_t40_recovery import DESTINATION, ORIGINAL, EXPECTED_PLAN_SHA, check_resources
from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator

HERE = Path(__file__).parent
GUARD = HERE / "t40_recovery_code_guard.json"
SEEDS = (100, 101, 102)


def verify_guard():
    guard = campaign.read(GUARD)
    if guard["mismatches"]:
        raise RuntimeError("The original pipeline fingerprint comparison failed.")
    for path, digest in guard["current_fingerprints"].items():
        if recovery._file_sha256(Path(path)) != digest:
            raise RuntimeError(f"Recovery code changed: {path}")


def load_plan():
    state = campaign.read(DESTINATION / "preflight_progress.json")
    plan_path = DESTINATION / "plan.json"
    if state["status"] != "passed" or state["phase"] != "complete":
        raise RuntimeError("T40 configuration validation is incomplete.")
    if recovery._file_sha256(plan_path) != state["plan_sha256"]:
        raise RuntimeError("Recovery plan changed.")
    if recovery._file_sha256(ORIGINAL / "plan.json") != EXPECTED_PLAN_SHA:
        raise RuntimeError("Original extension plan changed.")
    plan = campaign.read(plan_path)
    if plan["original_plan_sha256"] != EXPECTED_PLAN_SHA:
        raise RuntimeError("Recovery plan references the wrong original plan.")
    if campaign.versions() != plan["versions"]:
        raise RuntimeError("Runtime dependency versions changed.")
    for field, filename in (
        ("reference_audit_sha256", "audit_t40_occurrences_result.json"),
        ("validation_test_sha256", "test_t40_recovery_validation_result.json"),
        ("cache_test_sha256", "test_t40_cache_references_result.json"),
        ("validator_script_sha256", "prepare_t40_recovery.py"),
        ("pipeline_guard_sha256", "t40_recovery_code_guard.json"),
    ):
        expected = state[field]
        if plan[field] != expected or recovery._file_sha256(HERE / filename) != expected:
            raise RuntimeError(f"Recovery preflight evidence changed: {filename}")
    for name in ("BPIC_2012", "Sepsis", "CallCenter"):
        if state["datasets"][name]["t20_configurations_authenticated"] != 840:
            raise RuntimeError(f"{name}: T20 configuration authentication incomplete.")
        if state["datasets"][name]["t40_configurations_validated"] != 840:
            raise RuntimeError(f"{name}: T40 configuration validation incomplete.")
    verify_guard()
    check_resources()
    return plan, state["plan_sha256"]


def get_configuration(data, digest, item):
    chunk = Path(item["chunk"])
    if recovery._file_sha256(chunk) != data["files"][str(chunk)]:
        raise RuntimeError(f"Configuration chunk changed: {chunk}")
    config = campaign.read(chunk)[str(item["sample_id"])]
    if (recovery._canonical_sha256(config) != digest
            or range_recovery._ordered_hash(config) != item["ordered_sha256"]):
        raise RuntimeError(f"Configuration identity mismatch: {digest}")
    return config


def verify_pair(path, data, digest, item, seed, config):
    expected = recovery._pair_input(
        sample_id=item["sample_id"], configuration_sha256=digest, seed=seed,
        bpmn_sha256=data["bpmn_sha256"],
    )
    manifest = range_recovery._verified_existing(path, expected)
    cases = pd.read_parquet(path / "diagnostics" / "cases.parquet")
    events = pd.read_parquet(path / "diagnostics" / "events.parquet")
    process = pd.read_parquet(path / "process.parquet").set_index("metric")
    if set(cases["sample_id"]) != {item["sample_id"]} or set(cases["simulation_seed"]) != {seed}:
        raise RuntimeError(f"Case identifiers mismatch: {path}")
    rebuilt = reconstruction.reconstruct(cases, events, config)
    reconstruction.verify_prior(cases, rebuilt)
    rebuilt = rebuilt.set_index("case_id").loc[cases["case_id"]]
    errors = {}
    for metric in recovery.PROCESS_METRICS:
        values = cases[f"{metric}_s"].to_numpy(dtype=float)
        computed = rebuilt[f"{metric}_s"].to_numpy(dtype=float)
        errors[metric] = float(np.max(np.abs(values - computed)))
        row = process.loc[metric]
        for field, value in (
            ("avg", float(np.mean(values))), ("total", float(np.sum(values))),
            ("min", float(np.min(values))), ("max", float(np.max(values))),
        ):
            if not math.isclose(float(row[field]), value, rel_tol=1e-12, abs_tol=1e-6):
                raise RuntimeError(f"Process {metric}/{field} differs: {path}")
    return {
        "manifest_sha256": recovery._file_sha256(path / "manifest.json"),
        "case_rows": len(cases), "event_rows": len(events),
        "max_case_reconstruction_abs_error_s": errors,
        "process_metrics": list(recovery.PROCESS_METRICS),
    }


def run_new_pair(dataset, data, digest, item, seed, config):
    check_resources()
    target = DESTINATION / dataset / "cache" / recovery._pair_key(digest, seed)
    if target.exists():
        raise RuntimeError(f"Refusing to overwrite an existing cache pair: {target}")
    stage = DESTINATION / dataset / "staging" / f"seed_{seed}" / f"sample_{item['sample_id']:05d}_{uuid.uuid4().hex}"
    result = range_recovery._safe_run_pair(
        sample_id=item["sample_id"], sample_data=config, configuration_sha256=digest,
        seed=seed, bpmn_path=Path(data["bpmn_path"]), simulator=ProsimosSimulator(),
        staging_path=stage,
    )
    if result["error"]:
        raise RuntimeError(f"{dataset} sample {item['sample_id']} seed {seed} failed: "
                           f"{result['error']}; staging={stage}; traceback={result.get('traceback')}")
    verified = verify_pair(stage, data, digest, item, seed, config)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise RuntimeError(f"Cache pair appeared during execution: {target}")
    stage.replace(target)
    if recovery._file_sha256(target / "manifest.json") != verified["manifest_sha256"]:
        raise RuntimeError(f"Cache manifest changed after publishing: {target}")
    verified.update({"dataset": dataset, "sample_id": item["sample_id"],
                     "configuration_sha256": digest, "seed": seed, "path": str(target)})
    return verified


def smoke(dataset):
    plan, plan_sha = load_plan()
    path = DESTINATION / f"smoke_{dataset}.json"
    if path.exists():
        raise RuntimeError(f"Smoke result already exists: {path}")
    data = plan["datasets"][dataset]
    if recovery._file_sha256(Path(data["bpmn_path"])) != data["bpmn_sha256"]:
        raise RuntimeError(f"{dataset}: BPMN changed.")
    digest, item = next(iter(data["unique"].items()))
    config = get_configuration(data, digest, item)
    started = time.monotonic()
    try:
        verified = run_new_pair(dataset, data, digest, item, SEEDS[0], config)
        result = {"status": "passed", "plan_sha256": plan_sha,
                  "elapsed_seconds": time.monotonic() - started, **verified}
        recovery._atomic_json(path, result)
        print(json.dumps(result, indent=2), flush=True)
    except Exception:
        recovery._atomic_json(path, {
            "status": "failed", "plan_sha256": plan_sha, "dataset": dataset,
            "elapsed_seconds": time.monotonic() - started,
            "error_traceback": traceback.format_exc(),
        })
        raise


def verify_smokes(plan, plan_sha):
    for dataset in ("Sepsis", "CallCenter"):
        smoke = campaign.read(DESTINATION / f"smoke_{dataset}.json")
        if smoke["status"] != "passed" or smoke["plan_sha256"] != plan_sha:
            raise RuntimeError(f"{dataset}: smoke test did not pass.")
        item = plan["datasets"][dataset]["unique"][smoke["configuration_sha256"]]
        expected = recovery._pair_input(
            sample_id=item["sample_id"], configuration_sha256=smoke["configuration_sha256"],
            seed=smoke["seed"], bpmn_sha256=plan["datasets"][dataset]["bpmn_sha256"],
        )
        path = Path(smoke["path"])
        range_recovery._verified_existing(path, expected)
        if recovery._file_sha256(path / "manifest.json") != smoke["manifest_sha256"]:
            raise RuntimeError(f"{dataset}: verified smoke cache changed.")


def run():
    plan, plan_sha = load_plan()
    verify_smokes(plan, plan_sha)
    state_path = DESTINATION / "campaign_progress.json"
    if state_path.exists():
        raise RuntimeError("Campaign progress exists; refusing an implicit restart.")
    started = time.monotonic()
    state = {
        "status": "running", "plan_sha256": plan_sha, "new_pairs": 0,
        "smoke_pairs_reused": 0, "bpic_pairs_reused": 0, "datasets": {},
        "executor_script_sha256": recovery._file_sha256(Path(__file__)),
    }
    recovery._atomic_json(state_path, state)
    try:
        bpic = plan["datasets"]["BPIC_2012"]
        old = campaign.read(ORIGINAL / "plan.json")["datasets"]["BPIC_2012"]
        if bpic["unique"] != old["unique"] or len(bpic["unique"]) * len(SEEDS) != 1905:
            raise RuntimeError("The verified BPIC 2012 cache mapping changed.")
        for digest, item in bpic["unique"].items():
            for seed in SEEDS:
                path = ORIGINAL / "BPIC_2012" / "cache" / recovery._pair_key(digest, seed)
                expected = recovery._pair_input(sample_id=item["sample_id"],
                    configuration_sha256=digest, seed=seed, bpmn_sha256=bpic["bpmn_sha256"])
                range_recovery._verified_existing(path, expected)
                state["bpic_pairs_reused"] += 1
        if state["bpic_pairs_reused"] != 1905:
            raise RuntimeError("Not all BPIC 2012 cache pairs were reverified.")
        state["datasets"]["BPIC_2012"] = {"verified_cached_pairs": 1905}
        recovery._atomic_json(state_path, state)
        print("BPIC_2012: all 1,905 original extension caches verified", flush=True)
        for dataset in ("Sepsis", "CallCenter"):
            data = plan["datasets"][dataset]
            if recovery._file_sha256(Path(data["bpmn_path"])) != data["bpmn_sha256"]:
                raise RuntimeError(f"{dataset}: BPMN changed.")
            state["datasets"][dataset] = {"new_pairs": 0, "smoke_pairs_reused": 0}
            current_chunk = None
            chunk = None
            for digest, item in data["unique"].items():
                chunk_path = Path(item["chunk"])
                if current_chunk != str(chunk_path):
                    check_resources()
                    if recovery._file_sha256(chunk_path) != data["files"][str(chunk_path)]:
                        raise RuntimeError(f"Configuration chunk changed: {chunk_path}")
                    chunk = campaign.read(chunk_path)
                    current_chunk = str(chunk_path)
                config = chunk[str(item["sample_id"])]
                if (recovery._canonical_sha256(config) != digest
                        or range_recovery._ordered_hash(config) != item["ordered_sha256"]):
                    raise RuntimeError(f"Configuration identity mismatch: {dataset}/{digest}")
                for seed in SEEDS:
                    check_resources()
                    if (state["new_pairs"] + state["smoke_pairs_reused"]) % 20 == 0:
                        verify_guard()
                        if recovery._file_sha256(Path(__file__)) != state["executor_script_sha256"]:
                            raise RuntimeError("Recovery executor changed during the campaign.")
                    target = DESTINATION / dataset / "cache" / recovery._pair_key(digest, seed)
                    if target.exists():
                        smoke = campaign.read(DESTINATION / f"smoke_{dataset}.json")
                        if (digest != smoke["configuration_sha256"] or seed != smoke["seed"]
                                or recovery._file_sha256(target / "manifest.json") != smoke["manifest_sha256"]):
                            raise RuntimeError(f"Unexpected preexisting cache pair: {target}")
                        state["smoke_pairs_reused"] += 1
                        state["datasets"][dataset]["smoke_pairs_reused"] += 1
                    else:
                        evidence = run_new_pair(dataset, data, digest, item, seed, config)
                        state["new_pairs"] += 1
                        state["datasets"][dataset]["new_pairs"] += 1
                        with (DESTINATION / "verified_pairs.jsonl").open("a", encoding="utf-8") as file:
                            file.write(json.dumps(evidence, ensure_ascii=False) + "\n")
                    state["elapsed_seconds"] = time.monotonic() - started
                    recovery._atomic_json(state_path, state)
                    if (state["new_pairs"] + state["smoke_pairs_reused"]) % 20 == 0:
                        print(f"{dataset}: {state['datasets'][dataset]}", flush=True)
                    gc.collect()
            if (state["datasets"][dataset]["new_pairs"] + state["datasets"][dataset]["smoke_pairs_reused"]
                    != data["unique_simulations"]):
                raise RuntimeError(f"{dataset}: suffix cache coverage incomplete.")
            del chunk
            gc.collect()
        verify_guard()
        state["status"] = "passed"
        state["elapsed_seconds"] = time.monotonic() - started
        state["resources_final"] = check_resources()
        recovery._atomic_json(state_path, state)
        print(json.dumps(state, indent=2), flush=True)
    except Exception:
        state["status"] = "failed"
        state["error_traceback"] = traceback.format_exc()
        state["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(state_path, state)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("smoke", "run"))
    parser.add_argument("--dataset", choices=("Sepsis", "CallCenter"))
    args = parser.parse_args()
    if args.command == "smoke":
        if not args.dataset:
            parser.error("--dataset is required for a smoke test")
        smoke(args.dataset)
    elif args.dataset:
        parser.error("--dataset is only valid for a smoke test")
    else:
        run()
