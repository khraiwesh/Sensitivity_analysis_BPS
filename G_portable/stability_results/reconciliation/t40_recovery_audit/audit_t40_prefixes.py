import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))

import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from src.simulation_pipeline.convert_samples.convert_samples import convert_samples
from src.simulation_pipeline.convert_samples.write_converted_samples import (
    apply_sampled_values,
    make_json_safe,
)
from src.simulation_pipeline.extract_parameters.build_base_calendar import (
    infer_calendar_resolution_minutes,
)
from src.simulation_pipeline.extract_parameters.extract_parameters import extract_parameters
from src.simulation_pipeline.sampling.run_sampling import run_sampling

RECOVERY = Path.home() / "AppData" / "Local" / "BPS_Sensitivity_Analysis" / "recovery"
ORIGINAL = RECOVERY / "exp3_morris_t40_extension_20261202"
RESULT = Path(__file__).with_name("audit_t40_prefixes_result.json")
EXPECTED_PLAN_SHA = "146a9023e133eeecfc815be39f0c8bc917a9961b4affc9371cda9f8a4c512f44"


def build_config(base, tables, converted, sample):
    return make_json_safe(
        apply_sampled_values(
            base,
            **campaign.FLAGS,
            gateways=tables["gateways"],
            gateways_converted=converted["gateways"],
            tasks_resources=tables["tasks_resources"],
            tasks_resources_converted=converted["tasks_resources"],
            base_calendar=tables["base_calendar"],
            arrival_calendar_converted=converted["arrival_calendar"],
            resource_calendars=tables["resource_calendars"],
            resource_calendars_converted=converted["resource_calendars"],
            arrival_distribution=tables["arrival_distribution"],
            arrival_distribution_converted=converted["arrival_distribution"],
            resource_numbers=tables["resource_numbers"],
            resource_numbers_converted=converted["resource_numbers"],
            duration_distribution_mode="scale",
            sample=sample,
        )
    )


def main():
    plan_path = ORIGINAL / "plan.json"
    if recovery._file_sha256(plan_path) != EXPECTED_PLAN_SHA:
        raise RuntimeError("The original extension plan hash changed.")
    extension = campaign.read(plan_path)
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    if result["plan_sha256"] != EXPECTED_PLAN_SHA:
        raise RuntimeError("The previous prefix audit used a different plan.")
    if result["datasets"].get("Sepsis", {}).get("configurations_checked") != 840:
        raise RuntimeError("The preceding Sepsis prefix audit is incomplete.")
    if result["datasets"]["Sepsis"]["hash_mismatches"]:
        raise RuntimeError("The preceding Sepsis prefix audit found mismatches.")
    result["status"] = "running"
    recovery._atomic_json(RESULT, result)
    try:
        for dataset in ("CallCenter",):
            started = time.monotonic()
            source_ref = extension["source_t20_plans"][dataset]
            source_path = Path(source_ref["plan_path"])
            if recovery._file_sha256(source_path) != source_ref["plan_sha256"]:
                raise RuntimeError(f"Source plan changed for {dataset}.")
            source = campaign.read(source_path)
            data = source["datasets"][dataset]
            base = campaign.read(data["baseline_json_path"])
            if recovery._file_sha256(Path(data["baseline_json_path"])) != data["baseline_json_sha256"]:
                raise RuntimeError(f"Baseline changed for {dataset}.")
            if recovery._file_sha256(Path(data["bpmn_path"])) != data["bpmn_sha256"]:
                raise RuntimeError(f"BPMN changed for {dataset}.")
            tables, task_warning, arrival_warning = extract_parameters(
                base,
                bpmn_path=data["bpmn_path"],
                seed=100,
                include_fixed_task_distributions=True,
                include_fixed_arrival_distribution=True,
                **campaign.FLAGS,
            )
            if task_warning["distributions"] or arrival_warning:
                raise RuntimeError(f"Unsupported distributions for {dataset}.")
            merged, problem, raw, expanded = run_sampling(
                tables,
                is_sobol=False,
                is_groups=True,
                n_trajectories=20,
                num_levels=4,
                seed=100,
                configuration_mode="G",
                configuration_g={**campaign.MEDIUM, "resource_allocation_seed": 13},
                **campaign.FLAGS,
            )
            saved_design = campaign.read(data["design_path"])
            if problem != saved_design["problem"] or not np.array_equal(
                raw, np.asarray(saved_design["samples"][:140], dtype=float)
            ):
                raise RuntimeError(f"Morris design mismatch for {dataset}.")
            record = {
                "calendar_resolution_minutes": infer_calendar_resolution_minutes(base),
                "design_rows_verified": len(raw),
                "configurations_checked": 0,
                "hash_mismatches": 0,
                "ordered_hash_mismatches": 0,
                "mismatch_examples": [],
            }
            result["datasets"][dataset] = record
            for allocation in source["settings"]["allocation_seeds"]:
                profile = data["profiles"][str(allocation)]
                observed = set()
                chunk_paths = sorted(
                    (Path(profile["folder"]) / "samples").glob("samples_morris_*.json")
                )
                for chunk_path in chunk_paths:
                    if recovery._file_sha256(chunk_path) != source["files"][str(chunk_path)]:
                        raise RuntimeError(f"Source sample chunk changed: {chunk_path}")
                    saved = campaign.read(chunk_path)
                    for batch_start in range(min(map(int, saved)), max(map(int, saved)) + 1, 5):
                        batch_ids = list(range(batch_start, min(batch_start + 5, max(map(int, saved)) + 1)))
                        if any(str(sample) not in saved for sample in batch_ids):
                            raise RuntimeError(f"Noncontiguous sample chunk: {chunk_path}")
                        converted = convert_samples(
                            samples=expanded[batch_start : batch_start + len(batch_ids)],
                            merged_parameters=merged,
                            parameter_tables=tables,
                            configuration_mode="G",
                            configuration_g={
                                **source["settings"]["configuration_g"],
                                "resource_allocation_seed": allocation,
                            },
                            morris_delta=0.6,
                            calendar_rescaling_mode="corrected",
                            calendar_rounding_mode="ceiling",
                            **campaign.FLAGS,
                        )
                        for sample in batch_ids:
                            if sample in observed:
                                raise RuntimeError(f"Duplicate sample: {dataset}/{allocation}/{sample}")
                            observed.add(sample)
                            config = build_config(base, tables, converted, sample - batch_start)
                            original = saved[str(sample)]
                            expected = profile["occurrences"][str(sample)]
                            if recovery._canonical_sha256(original) != expected:
                                raise RuntimeError(
                                    f"Stored configuration differs from source plan: {dataset}/{allocation}/{sample}"
                                )
                            actual = recovery._canonical_sha256(config)
                            ordered_matches = (
                                range_recovery._ordered_hash(config)
                                == range_recovery._ordered_hash(original)
                            )
                            record["configurations_checked"] += 1
                            if actual != expected:
                                record["hash_mismatches"] += 1
                                if len(record["mismatch_examples"]) < 10:
                                    record["mismatch_examples"].append(
                                        {
                                            "allocation": allocation,
                                            "sample": sample,
                                            "expected": expected,
                                            "actual": actual,
                                        }
                                    )
                            if not ordered_matches:
                                record["ordered_hash_mismatches"] += 1
                        del converted
                        gc.collect()
                    del saved
                    gc.collect()
                if observed != set(range(140)):
                    raise RuntimeError(f"Source profile is incomplete: {dataset}/{allocation}")
                gc.collect()
                record["elapsed_seconds"] = time.monotonic() - started
                recovery._atomic_json(RESULT, result)
                print(dataset, "allocation", allocation, "complete", flush=True)
            if record["configurations_checked"] != 840:
                raise RuntimeError(f"Not all source configurations checked for {dataset}.")
            if record["hash_mismatches"] or record["ordered_hash_mismatches"]:
                raise RuntimeError(f"Regenerated source configurations differ for {dataset}.")
        result["status"] = "passed"
        recovery._atomic_json(RESULT, result)
        print(json.dumps(result, indent=2), flush=True)
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = repr(exc)
        recovery._atomic_json(RESULT, result)
        raise


if __name__ == "__main__":
    main()
