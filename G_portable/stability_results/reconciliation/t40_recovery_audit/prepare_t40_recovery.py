import gc
import json
import math
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
import run_configuration_g_range_robustness as validation
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA, build_config
from t40_occurrences import occurrence_reference
from src.simulation_pipeline.configuration_g import gateway_probabilities_from_ilr
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.convert_samples.restriction_utils import (
    scale_distribution_params, theta_from_percentile,
)
from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.sampling.run_sampling import run_sampling

DESTINATION = ORIGINAL.parent / "exp3_morris_t40_recovery_20261203_v2"
PILOT = Path(__file__).with_name("preflight_t40_recovery_pilot_result.json")
REFERENCE_AUDIT = Path(__file__).with_name("audit_t40_occurrences_result.json")
VALIDATION_TEST = Path(__file__).with_name("test_t40_recovery_validation_result.json")
CACHE_TEST = Path(__file__).with_name("test_t40_cache_references_result.json")
CODE_GUARD = Path(__file__).with_name("t40_recovery_code_guard.json")
ALLOCATIONS = (1, 7, 13, 29, 53, 97)
SEEDS = (100, 101, 102)


def available_memory():
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
            ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
            ("total_page", ctypes.c_ulonglong), ("available_page", ctypes.c_ulonglong),
            ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
            ("available_extended", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("Unable to query available physical memory.")
    return status.available_physical


def check_resources():
    disk = shutil.disk_usage(DESTINATION.parent).free
    memory = available_memory()
    if disk < 20 * 1024**3:
        raise RuntimeError(f"Insufficient recovery disk headroom: {disk} bytes.")
    if memory < 2 * 1024**3:
        raise RuntimeError(f"Insufficient shared-machine memory headroom: {memory} bytes.")
    return {"free_disk_bytes": disk, "available_memory_bytes": memory}


def distributions(config):
    entries = {}
    for task in config["task_resource_distribution"]:
        for resource in task["resources"]:
            key = (str(task["task_id"]), str(resource["resource_id"]))
            if key in entries:
                raise RuntimeError(f"Duplicate task-resource distribution: {key}")
            entries[key] = resource
    return entries


def create_baseline_validator(base, problem):
    entries = distributions(base)
    baseline = {
        key: (entry["distribution_name"],
              tuple(float(param["value"]) for param in entry["distribution_params"]))
        for key, entry in entries.items()
    }
    gateways = {
        gateway["gateway_id"]: {
            branch["path_id"]: float(branch["value"]) for branch in gateway["probabilities"]
        }
        for gateway in base["gateway_branching_probabilities"]
    }
    if len(gateways) != len(base["gateway_branching_probabilities"]):
        raise RuntimeError("Duplicate baseline gateway IDs.")
    indices = {}
    for group in ("Tasks and Resources Distributions", "Arrival Distribution"):
        columns = [i for i, value in enumerate(problem["groups"]) if value == group]
        if len(columns) != 1:
            raise RuntimeError(f"Unexpected {group} design dimension.")
        indices[group] = columns[0]
    return baseline, gateways, indices


def assert_scaled_distribution(actual, family, expected, context):
    if actual["distribution_name"].lower() != family.lower():
        raise RuntimeError(f"{context}: distribution family changed.")
    values = actual["distribution_params"]
    if len(values) != len(expected):
        raise RuntimeError(f"{context}: distribution parameter count changed.")
    for parameter, required in zip(values, expected):
        actual_value = float(parameter["value"])
        if not math.isfinite(actual_value) or not math.isclose(
            actual_value, required, rel_tol=1e-12, abs_tol=1e-12
        ):
            raise RuntimeError(f"{context}: scaled distribution parameter differs.")


def validate_configuration(config, base, raw_row, baseline, gateways, indices, cache, parser_input):
    theta = float(theta_from_percentile(
        raw_row[indices["Tasks and Resources Distributions"]], theta_lo=.9, theta_hi=1.1
    ))
    if theta not in cache:
        cache[theta] = {
            key: (family, scale_distribution_params(family, list(params), theta))
            for key, (family, params) in baseline.items()
        }
    actual_entries = distributions(config)
    if actual_entries.keys() != baseline.keys():
        raise RuntimeError("Generated task-resource distribution support changed.")
    for key, (family, expected) in cache[theta].items():
        assert_scaled_distribution(actual_entries[key], family, expected, str(key))
    arrival = base["arrival_time_distribution"]
    arrival_theta = float(theta_from_percentile(
        raw_row[indices["Arrival Distribution"]], theta_lo=.9, theta_hi=1.1
    ))
    arrival_expected = scale_distribution_params(
        arrival["distribution_name"],
        [float(p["value"]) for p in arrival["distribution_params"]], arrival_theta,
    )
    assert_scaled_distribution(
        config["arrival_time_distribution"], arrival["distribution_name"],
        arrival_expected, "Arrival distribution",
    )
    actual_gateways = config["gateway_branching_probabilities"]
    if len(actual_gateways) != len(gateways):
        raise RuntimeError("Gateway count changed.")
    seen = set()
    for gateway in actual_gateways:
        gid = gateway["gateway_id"]
        if gid in seen or gid not in gateways:
            raise RuntimeError(f"Unknown or duplicate gateway: {gid}")
        seen.add(gid)
        branches = gateway["probabilities"]
        values = {branch["path_id"]: float(branch["value"]) for branch in branches}
        if len(values) != len(branches) or values.keys() != gateways[gid].keys():
            raise RuntimeError(f"Gateway branch support changed: {gid}")
        if (any(not math.isfinite(v) or not 0 <= v <= 1 for v in values.values())
                or not math.isclose(math.fsum(values.values()), 1.0, rel_tol=0, abs_tol=1e-10)):
            raise RuntimeError(f"Invalid gateway probabilities: {gid}")
        if any(gateways[gid][key] == 0 and value != 0 for key, value in values.items()):
            raise RuntimeError(f"Gateway structural zero changed: {gid}")
    if not config["arrival_time_calendar"]:
        raise RuntimeError("Arrival calendar is empty.")
    calendars = {entry["id"]: entry for entry in config["resource_calendars"]}
    if len(calendars) != len(config["resource_calendars"]):
        raise RuntimeError("Duplicate resource calendar IDs.")
    for profile in config["resource_profiles"]:
        for resource in profile["resource_list"]:
            amount = resource["amount"]
            if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
                raise RuntimeError("Invalid resource amount.")
            calendar = resource["calendar"]
            if calendar not in calendars or not calendars[calendar]["time_periods"]:
                raise RuntimeError(f"Missing or empty referenced resource calendar: {calendar}")
    with parser_input.open("w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    validation.parse_json_sim_parameters(str(parser_input))


def main():
    if DESTINATION.exists():
        raise RuntimeError("Recovery destination exists; refusing to overwrite.")
    if recovery._file_sha256(ORIGINAL / "plan.json") != EXPECTED_PLAN_SHA:
        raise RuntimeError("Original extension plan changed.")
    pilot = campaign.read(PILOT)
    if pilot["status"] != "passed" or pilot["plan_sha256"] != EXPECTED_PLAN_SHA:
        raise RuntimeError("The prerequisite design pilot did not pass.")
    reference_audit = campaign.read(REFERENCE_AUDIT)
    if (reference_audit["status"] != "passed"
            or reference_audit["original_plan_sha256"] != EXPECTED_PLAN_SHA
            or reference_audit["resolver_script_sha256"]
            != recovery._file_sha256(Path(__file__).with_name("t40_occurrences.py"))):
        raise RuntimeError("The prerequisite occurrence reference audit did not pass.")
    validation_test = campaign.read(VALIDATION_TEST)
    if validation_test["status"] != "passed" or len(validation_test["checks"]) != 6:
        raise RuntimeError("The representative recovery validation tests did not pass.")
    cache_test = campaign.read(CACHE_TEST)
    if cache_test["status"] != "passed" or len(cache_test["checks"]) != 8:
        raise RuntimeError("The representative cache identity tests did not pass.")
    guard = campaign.read(CODE_GUARD)
    if guard["mismatches"]:
        raise RuntimeError("The recorded pipeline fingerprint check failed.")
    for path, digest in guard["current_fingerprints"].items():
        if recovery._file_sha256(Path(path)) != digest:
            raise RuntimeError(f"Pipeline code changed: {path}")
    original = campaign.read(ORIGINAL / "plan.json")
    if campaign.versions() != original["versions"]:
        raise RuntimeError("Runtime versions differ from approved plan.")
    DESTINATION.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    state = {"status": "running", "phase": "reference-authentication",
             "original_plan_sha256": EXPECTED_PLAN_SHA, "datasets": {},
             "reference_audit_sha256": recovery._file_sha256(REFERENCE_AUDIT),
             "validation_test_sha256": recovery._file_sha256(VALIDATION_TEST),
             "cache_test_sha256": recovery._file_sha256(CACHE_TEST),
             "validator_script_sha256": recovery._file_sha256(Path(__file__)),
             "pipeline_guard_sha256": recovery._file_sha256(CODE_GUARD),
             "resources_initial": check_resources()}
    recovery._atomic_json(DESTINATION / "preflight_progress.json", state)
    sources = {}
    try:
        for dataset, data in original["datasets"].items():
            ref = original["source_t20_plans"][dataset]
            source_path = Path(ref["plan_path"])
            if recovery._file_sha256(source_path) != ref["plan_sha256"]:
                raise RuntimeError(f"{dataset}: original T20 plan changed.")
            source = campaign.read(source_path)
            source_data = source["datasets"][dataset]
            verified = reference_audit["datasets"][dataset]
            if (verified["source_plan_sha256"] != ref["plan_sha256"]
                    or verified["T20"]["occurrences_verified"] != 840
                    or verified["T40"]["occurrences_verified"] != 840
                    or verified["T20"]["unique_sources_verified"] != len(source_data["unique"])
                    or verified["T40"]["unique_sources_verified"] != len(data["unique"])):
                raise RuntimeError(f"{dataset}: occurrence audit coverage is incomplete.")
            count, hashes = 840, set(source_data["unique"])
            sources[dataset] = (source, source_data, hashes)
            state["datasets"][dataset] = {
                "t20_configurations_authenticated": count,
                "t20_unique_configurations": len(hashes),
                "t40_configurations_validated": 0,
            }
            state["elapsed_seconds"] = time.monotonic() - started
            recovery._atomic_json(DESTINATION / "preflight_progress.json", state)
            print(f"{dataset}: reusing reference audit for {count} original T20 configurations", flush=True)

        state["phase"] = "t40-configuration-validation"
        result = {
            "schema_version": 1, "original_plan_path": str(ORIGINAL / "plan.json"),
            "original_plan_sha256": EXPECTED_PLAN_SHA, "settings": original["settings"],
            "versions": original["versions"], "source_t20_plans": original["source_t20_plans"],
            "reference_audit_sha256": recovery._file_sha256(REFERENCE_AUDIT),
            "validation_test_sha256": state["validation_test_sha256"],
            "cache_test_sha256": state["cache_test_sha256"],
            "validator_script_sha256": state["validator_script_sha256"],
            "pipeline_guard_sha256": state["pipeline_guard_sha256"],
            "datasets": {},
        }
        with tempfile.TemporaryDirectory(prefix="t40_recovery_preflight_") as temporary:
            parser_input = Path(temporary) / "configuration.json"
            for dataset, data in original["datasets"].items():
                source, source_data, prefix_hashes = sources[dataset]
                base = campaign.read(data["baseline_json_path"])
                if (recovery._file_sha256(Path(data["baseline_json_path"])) != data["baseline_json_sha256"]
                        or recovery._file_sha256(Path(data["bpmn_path"])) != data["bpmn_sha256"]):
                    raise RuntimeError(f"{dataset}: baseline or BPMN changed.")
                tables, task_warning, arrival_warning = extract_parameters(
                    base, bpmn_path=data["bpmn_path"], seed=100,
                    include_fixed_task_distributions=True,
                    include_fixed_arrival_distribution=True, **campaign.FLAGS,
                )
                if task_warning["distributions"] or arrival_warning:
                    raise RuntimeError(f"{dataset}: unsupported distributions.")
                merged, problem, raw, expanded = run_sampling(
                    tables, is_sobol=False, is_groups=True, n_trajectories=40,
                    num_levels=4, seed=100, configuration_mode="G",
                    configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
                    **campaign.FLAGS,
                )
                design_path = Path(data["design_path"])
                source_design = Path(source_data["design_path"])
                if (recovery._file_sha256(design_path) != original["files"][str(design_path)]
                        or recovery._file_sha256(source_design) != source["files"][str(source_design)]):
                    raise RuntimeError(f"{dataset}: persisted design changed.")
                saved40 = campaign.read(design_path)
                saved20 = campaign.read(source_design)
                if (problem != saved40["problem"] or problem != saved20["problem"]
                        or not np.array_equal(raw, np.asarray(saved40["samples"], dtype=float))
                        or not np.array_equal(raw[:140], np.asarray(saved20["samples"][:140], dtype=float))):
                    raise RuntimeError(f"{dataset}: design prefix or T40 differs.")
                validation.parse_simulation_model(str(data["bpmn_path"]))
                baseline, gateways, indices = create_baseline_validator(base, problem)
                scale_cache = {}
                gateway_full = gateway_probabilities_from_ilr(
                    samples=expanded[140:280], merged_parameters=merged, gateways=tables["gateways"],
                    aitchison_step=campaign.MEDIUM["gateway_aitchison_step"], morris_delta=.6,
                )
                prepared = {
                    "bpmn_path": data["bpmn_path"], "bpmn_sha256": data["bpmn_sha256"],
                    "baseline_json_path": data["baseline_json_path"],
                    "baseline_json_sha256": data["baseline_json_sha256"],
                    "design_path": data["design_path"],
                    "design_sha256": original["files"][data["design_path"]],
                    "profiles": {}, "unique": {}, "prefix_reused": {}, "files": {},
                }
                for allocation in ALLOCATIONS:
                    profile = data["profiles"][str(allocation)]
                    occurrences = {}
                    folder = DESTINATION / dataset / "profiles" / f"seed_{allocation}"
                    if dataset == "Sepsis":
                        (folder / "samples").mkdir(parents=True, exist_ok=False)
                        converted_full = convert_samples(
                            samples=expanded[140:280], merged_parameters=merged, parameter_tables=tables,
                            configuration_mode="G",
                            configuration_g={**campaign.MEDIUM, "resource_allocation_seed": allocation},
                            morris_delta=.6, calendar_rescaling_mode="corrected",
                            calendar_rounding_mode="ceiling", **campaign.FLAGS,
                        )
                    else:
                        converted_full = None
                    for low in range(140, 280, 20):
                        state["resources_latest"] = check_resources()
                        if dataset == "Sepsis":
                            new_chunk = {}
                        for batch in range(low, low + 20, 5):
                            if dataset != "Sepsis":
                                converted = convert_samples(
                                    samples=expanded[batch:batch+5], merged_parameters=merged, parameter_tables=tables,
                                    configuration_mode="G",
                                    configuration_g={**campaign.MEDIUM, "resource_allocation_seed": allocation},
                                    morris_delta=.6, calendar_rescaling_mode="corrected",
                                    calendar_rounding_mode="ceiling", **campaign.FLAGS,
                                )
                                for local in range(5):
                                    rows = converted["gateways"]["sample"] == local
                                    if converted["gateways"].loc[rows, "name"].tolist() != tables["gateways"]["name"].tolist():
                                        raise RuntimeError(f"{dataset}: gateway order changed.")
                                    converted["gateways"].loc[rows, "probability"] = gateway_full[batch - 140 + local]
                            else:
                                converted = converted_full
                            for sample in range(batch, batch + 5):
                                local = sample - 140 if dataset == "Sepsis" else sample - batch
                                generated = build_config(base, tables, converted, local)
                                digest = recovery._canonical_sha256(generated)
                                ordered = range_recovery._ordered_hash(generated)
                                if dataset != "Sepsis":
                                    expected_digest, source_item, source_kind = occurrence_reference(
                                        data, allocation, sample
                                    )
                                    if (source_kind != "unique" or digest != expected_digest
                                            or ordered != source_item["ordered_sha256"]):
                                        raise RuntimeError(f"{dataset}: T40 configuration identity mismatch {allocation}/{sample}.")
                                    chunk_path = Path(source_item["chunk"])
                                    audited_chunks = reference_audit["datasets"][dataset]["T40"]["source_chunk_sha256"]
                                    if audited_chunks.get(str(chunk_path)) != original["files"][str(chunk_path)]:
                                        raise RuntimeError(f"{dataset}: source chunk was not authenticated.")
                                    prepared["files"][str(chunk_path)] = original["files"][str(chunk_path)]
                                validate_configuration(generated, base, raw[sample], baseline,
                                                       gateways, indices, scale_cache, parser_input)
                                if dataset == "Sepsis":
                                    new_chunk[str(sample)] = generated
                                    chunk_path = folder / "samples" / f"samples_morris_{low:05d}_{low + 19:05d}.json"
                                occurrences[str(sample)] = digest
                                candidate = {"chunk": str(chunk_path), "sample_id": sample, "ordered_sha256": ordered}
                                if digest in prefix_hashes:
                                    prefix_item = source_data["unique"][digest]
                                    if prefix_item["ordered_sha256"] != ordered:
                                        raise RuntimeError(f"{dataset}: prefix duplicate has different ordering.")
                                    prepared["prefix_reused"].setdefault(digest, prefix_item)
                                else:
                                    if dataset != "Sepsis":
                                        candidate = data["unique"].get(digest)
                                        if candidate is None or candidate["ordered_sha256"] != ordered:
                                            raise RuntimeError(f"{dataset}: original unique-cache identity differs.")
                                    previous = prepared["unique"].get(digest)
                                    if previous and previous["ordered_sha256"] != ordered:
                                        raise RuntimeError(f"{dataset}: duplicate hash has different ordering.")
                                    prepared["unique"].setdefault(digest, candidate)
                                state["datasets"][dataset]["t40_configurations_validated"] += 1
                                if dataset != "Sepsis":
                                    del generated
                            if dataset != "Sepsis":
                                del converted
                            gc.collect()
                        if dataset == "Sepsis":
                            recovery._atomic_json(chunk_path, new_chunk)
                            del new_chunk
                            prepared["files"][str(chunk_path)] = recovery._file_sha256(chunk_path)
                        gc.collect()
                        state["elapsed_seconds"] = time.monotonic() - started
                        recovery._atomic_json(DESTINATION / "preflight_progress.json", state)
                        print(f"{dataset} allocation {allocation}: validated through sample {low + 19}", flush=True)
                    if set(occurrences) != {str(i) for i in range(140, 280)}:
                        raise RuntimeError(f"{dataset}: suffix coverage incomplete.")
                    prepared["profiles"][str(allocation)] = {"occurrences": occurrences}
                    del converted_full
                    gc.collect()
                if state["datasets"][dataset]["t40_configurations_validated"] != 840:
                    raise RuntimeError(f"{dataset}: not every T40 suffix configuration passed.")
                prepared["unique_configurations"] = len(prepared["unique"])
                prepared["unique_simulations"] = len(prepared["unique"]) * len(SEEDS)
                if dataset != "Sepsis" and set(prepared["unique"]) != set(data["unique"]):
                    raise RuntimeError(f"{dataset}: extension cache identities differ.")
                result["datasets"][dataset] = prepared
                del tables, expanded, baseline, scale_cache
                gc.collect()
        if recovery._file_sha256(ORIGINAL / "plan.json") != EXPECTED_PLAN_SHA:
            raise RuntimeError("Original extension plan changed during preflight.")
        if recovery._file_sha256(REFERENCE_AUDIT) != result["reference_audit_sha256"]:
            raise RuntimeError("Occurrence audit changed during preflight.")
        if (recovery._file_sha256(Path(__file__)) != state["validator_script_sha256"]
                or recovery._file_sha256(CODE_GUARD) != state["pipeline_guard_sha256"]
                or recovery._file_sha256(VALIDATION_TEST) != state["validation_test_sha256"]
                or recovery._file_sha256(CACHE_TEST) != state["cache_test_sha256"]):
            raise RuntimeError("A preflight verification artifact or script changed.")
        for path, digest in guard["current_fingerprints"].items():
            if recovery._file_sha256(Path(path)) != digest:
                raise RuntimeError(f"Pipeline code changed during preflight: {path}")
        for dataset, audited in reference_audit["datasets"].items():
            ref = original["source_t20_plans"][dataset]
            if recovery._file_sha256(Path(ref["plan_path"])) != ref["plan_sha256"]:
                raise RuntimeError(f"{dataset}: T20 source plan changed during preflight.")
            for label in ("T20", "T40"):
                for path, digest in audited[label]["source_chunk_sha256"].items():
                    if recovery._file_sha256(Path(path)) != digest:
                        raise RuntimeError(f"{dataset}: audited {label} chunk changed: {path}")
        recovery._atomic_json(DESTINATION / "plan.json", result)
        state["plan_sha256"] = recovery._file_sha256(DESTINATION / "plan.json")
        state["phase"] = "complete"
        state["status"] = "passed"
        state["elapsed_seconds"] = time.monotonic() - started
        state["resources_final"] = check_resources()
        recovery._atomic_json(DESTINATION / "preflight_progress.json", state)
        print(json.dumps(state, indent=2), flush=True)
    except Exception:
        state["status"] = "failed"
        state["error_traceback"] = traceback.format_exc()
        state["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(DESTINATION / "preflight_progress.json", state)
        raise


if __name__ == "__main__":
    main()
