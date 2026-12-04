import gc
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))

import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA, build_config
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.sampling.run_sampling import run_sampling

RESULT = Path(__file__).with_name("audit_t40_callcenter_diff_result.json")


def differences(a, b, path=()):
    if type(a) is not type(b):
        yield path, "type", a, b
    elif isinstance(a, dict):
        if list(a) != list(b):
            yield path, "keys_or_order", list(a), list(b)
        for key in a.keys() & b.keys():
            yield from differences(a[key], b[key], path + (str(key),))
    elif isinstance(a, list):
        if len(a) != len(b):
            yield path, "length", len(a), len(b)
        for i, (left, right) in enumerate(zip(a, b)):
            yield from differences(left, right, path + (str(i),))
    elif a != b:
        yield path, "value", a, b


def gateway_validation(config):
    results = []
    for gateway in config["gateway_branching_probabilities"]:
        values = [entry["value"] for entry in gateway["probabilities"]]
        if not values or any(not isinstance(v, (int, float)) or not math.isfinite(v)
                             or not 0 <= v <= 1 for v in values):
            raise RuntimeError(f"Invalid probabilities: {gateway}")
        error = abs(math.fsum(values) - 1.0)
        if error > 1e-12:
            raise RuntimeError(f"Gateway probability sum error: {gateway}")
        results.append(error)
    return results


def main():
    plan_path = ORIGINAL / "plan.json"
    if recovery._file_sha256(plan_path) != EXPECTED_PLAN_SHA:
        raise RuntimeError("Original plan changed.")
    extension = campaign.read(plan_path)
    source_ref = extension["source_t20_plans"]["CallCenter"]
    source_path = Path(source_ref["plan_path"])
    if recovery._file_sha256(source_path) != source_ref["plan_sha256"]:
        raise RuntimeError("Source plan changed.")
    source = campaign.read(source_path)
    data = source["datasets"]["CallCenter"]
    for path_key, hash_key in (("baseline_json_path", "baseline_json_sha256"),
                               ("bpmn_path", "bpmn_sha256")):
        if recovery._file_sha256(Path(data[path_key])) != data[hash_key]:
            raise RuntimeError(f"Source input changed: {path_key}")
    base = campaign.read(data["baseline_json_path"])
    tables, task_warning, arrival_warning = extract_parameters(
        base, bpmn_path=data["bpmn_path"], seed=100,
        include_fixed_task_distributions=True,
        include_fixed_arrival_distribution=True, **campaign.FLAGS,
    )
    if task_warning["distributions"] or arrival_warning:
        raise RuntimeError("Unsupported distributions.")
    merged, problem, raw, expanded = run_sampling(
        tables, is_sobol=False, is_groups=True, n_trajectories=20,
        num_levels=4, seed=100, configuration_mode="G",
        configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
        **campaign.FLAGS,
    )
    design = campaign.read(data["design_path"])
    if problem != design["problem"] or not np.array_equal(
        raw, np.asarray(design["samples"][:140], dtype=float)
    ):
        raise RuntimeError("Design mismatch.")
    result = {
        "status": "running", "plan_sha256": EXPECTED_PLAN_SHA,
        "source_plan_sha256": source_ref["plan_sha256"],
        "configurations_checked": 0, "mismatches": [],
        "max_absolute_difference": 0.0, "max_gateway_sum_error": 0.0,
        "gateway_vectors_checked": 0, "affected_paths": {},
        "non_gateway_differences": 0, "structural_differences": 0,
        "started_unix": time.time(),
    }
    counts = Counter()
    try:
        for allocation in source["settings"]["allocation_seeds"]:
            profile = data["profiles"][str(allocation)]
            for path in sorted((Path(profile["folder"]) / "samples").glob("samples_morris_*.json")):
                if recovery._file_sha256(path) != source["files"][str(path)]:
                    raise RuntimeError(f"Chunk changed: {path}")
                saved = campaign.read(path)
                for start in range(min(map(int, saved)), max(map(int, saved)) + 1, 5):
                    sample = start + 4
                    if str(sample) not in saved:
                        raise RuntimeError(f"Incomplete five-row batch: {path}")
                    converted = convert_samples(
                        samples=expanded[start:start + 5], merged_parameters=merged,
                        parameter_tables=tables, configuration_mode="G",
                        configuration_g={**source["settings"]["configuration_g"],
                                         "resource_allocation_seed": allocation},
                        morris_delta=0.6, calendar_rescaling_mode="corrected",
                        calendar_rounding_mode="ceiling", **campaign.FLAGS,
                    )
                    new = build_config(base, tables, converted, 4)
                    old = saved[str(sample)]
                    expected = profile["occurrences"][str(sample)]
                    if recovery._canonical_sha256(old) != expected:
                        raise RuntimeError(f"Saved configuration changed: {allocation}/{sample}")
                    if recovery._canonical_sha256(new) == expected:
                        raise RuntimeError(f"Expected mismatch disappeared: {allocation}/{sample}")
                    details = []
                    for parts, kind, before, after in differences(old, new):
                        path_string = "/" + "/".join(parts)
                        gateway_value = (
                            len(parts) == 5 and parts[0] == "gateway_branching_probabilities"
                            and parts[2] == "probabilities" and parts[4] == "value"
                            and kind == "value" and type(before) is float
                            and type(after) is float
                        )
                        if kind != "value":
                            result["structural_differences"] += 1
                        if not gateway_value:
                            result["non_gateway_differences"] += 1
                        delta = abs(before - after) if gateway_value else None
                        if delta is not None:
                            result["max_absolute_difference"] = max(result["max_absolute_difference"], delta)
                            node = old["gateway_branching_probabilities"][int(parts[1])]
                            branch = node["probabilities"][int(parts[3])]
                            key = f"{node['gateway_id']} | {branch['path_id']}"
                            counts[key] += 1
                        details.append({"path": path_string, "kind": kind, "original": before,
                                        "regenerated": after, "absolute_difference": delta})
                    if not details:
                        raise RuntimeError(f"Hash mismatch without field differences: {allocation}/{sample}")
                    for config in (old, new):
                        errors = gateway_validation(config)
                        result["gateway_vectors_checked"] += len(errors)
                        result["max_gateway_sum_error"] = max(result["max_gateway_sum_error"], *errors)
                    result["mismatches"].append({
                        "allocation": allocation, "sample": sample,
                        "original_sha256": expected,
                        "regenerated_sha256": recovery._canonical_sha256(new),
                        "ordered_original_sha256": range_recovery._ordered_hash(old),
                        "ordered_regenerated_sha256": range_recovery._ordered_hash(new),
                        "differences": details,
                    })
                    result["configurations_checked"] += 1
                    del converted, new, old
                    gc.collect()
                del saved
                gc.collect()
            result["affected_paths"] = dict(sorted(counts.items()))
            result["elapsed_seconds"] = time.time() - result["started_unix"]
            recovery._atomic_json(RESULT, result)
            print(f"CallCenter allocation {allocation}: {result['configurations_checked']} mismatches audited", flush=True)
        if result["configurations_checked"] != 168:
            raise RuntimeError("The audit did not cover all 168 mismatches.")
        result["status"] = "passed"
        result["elapsed_seconds"] = time.time() - result["started_unix"]
        recovery._atomic_json(RESULT, result)
        print(f"Completed all {result['configurations_checked']} field comparisons", flush=True)
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = repr(exc)
        result["affected_paths"] = dict(sorted(counts.items()))
        recovery._atomic_json(RESULT, result)
        raise


if __name__ == "__main__":
    main()
