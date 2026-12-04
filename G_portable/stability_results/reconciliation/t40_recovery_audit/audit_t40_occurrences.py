import gc
import sys
import time
import traceback
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "backend"))
import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign
from audit_t40_prefixes import ORIGINAL, EXPECTED_PLAN_SHA
from prepare_t40_recovery import ALLOCATIONS, check_resources
from t40_occurrences import occurrence_reference

HERE = Path(__file__).parent
RESULT = HERE / "audit_t40_occurrences_result.json"


def audit_design(dataset, label, data, files, sample_range):
    seen_sources = set()
    referenced = set()
    chunk_hashes = {}
    count = 0
    cross_profile = 0
    different_sample = 0
    stored = 0
    for allocation in ALLOCATIONS:
        profile = data["profiles"][str(allocation)]
        if set(profile["occurrences"]) != {str(sample) for sample in sample_range}:
            raise RuntimeError(f"{dataset}/{label}/{allocation}: incomplete occurrence IDs.")
        for sample in sample_range:
            digest, item, kind = occurrence_reference(data, allocation, sample)
            if kind != "unique":
                raise RuntimeError(f"{dataset}/{label}: original reference has unexpected source kind.")
            referenced.add(digest)
            count += 1
            cross_profile += Path(item["chunk"]).parent.parent != Path(profile["folder"])
            different_sample += item["sample_id"] != sample
        folder = Path(profile["folder"]) / "samples"
        chunks = sorted(folder.glob("samples_morris_*.json"))
        if len(chunks) != 7:
            raise RuntimeError(f"{dataset}/{label}/{allocation}: expected seven source chunks.")
        for path in chunks:
            check_resources()
            expected_hash = files[str(path)]
            if recovery._file_sha256(path) != expected_hash:
                raise RuntimeError(f"{dataset}/{label}: source chunk changed: {path}")
            chunk_hashes[str(path)] = expected_hash
            chunk = campaign.read(path)
            for sid, config in chunk.items():
                sample = int(sid)
                if sample not in sample_range:
                    raise RuntimeError(f"{dataset}/{label}: unexpected stored sample: {sample}")
                digest, item, _ = occurrence_reference(data, allocation, sample)
                if (recovery._canonical_sha256(config) != digest
                        or range_recovery._ordered_hash(config) != item["ordered_sha256"]):
                    raise RuntimeError(f"{dataset}/{label}: stored configuration differs: {allocation}/{sample}")
                if Path(item["chunk"]) == path and item["sample_id"] == sample:
                    seen_sources.add(digest)
                stored += 1
            del chunk
            gc.collect()
    if count != 840 or referenced != set(data["unique"]) or seen_sources != referenced:
        raise RuntimeError(f"{dataset}/{label}: references or source locations are incomplete.")
    if label == "T20" and stored != 840:
        raise RuntimeError(f"{dataset}/{label}: original profile samples are incomplete.")
    return {
        "occurrences_verified": count, "unique_sources_verified": len(seen_sources),
        "stored_configurations_checked": stored, "cross_profile_references": cross_profile,
        "different_source_sample_ids": different_sample, "source_chunk_sha256": chunk_hashes,
    }


def main():
    if RESULT.exists():
        raise RuntimeError("Reference audit result already exists; refusing to overwrite.")
    plan_path = ORIGINAL / "plan.json"
    if recovery._file_sha256(plan_path) != EXPECTED_PLAN_SHA:
        raise RuntimeError("Original extension plan changed.")
    tests = campaign.read(HERE / "test_t40_occurrences_result.json")
    if tests["status"] != "passed" or len(tests["checks"]) != 12:
        raise RuntimeError("Representative occurrence tests are incomplete.")
    plan = campaign.read(plan_path)
    if campaign.versions() != plan["versions"]:
        raise RuntimeError("Approved runtime versions changed.")
    result = {
        "status": "running", "original_plan_sha256": EXPECTED_PLAN_SHA,
        "test_result_sha256": recovery._file_sha256(HERE / "test_t40_occurrences_result.json"),
        "audit_script_sha256": recovery._file_sha256(Path(__file__)),
        "resolver_script_sha256": recovery._file_sha256(HERE / "t40_occurrences.py"),
        "datasets": {},
    }
    started = time.monotonic()
    recovery._atomic_json(RESULT, result)
    try:
        for dataset, extension in plan["datasets"].items():
            ref = plan["source_t20_plans"][dataset]
            source_path = Path(ref["plan_path"])
            if recovery._file_sha256(source_path) != ref["plan_sha256"]:
                raise RuntimeError(f"{dataset}: T20 source plan changed.")
            source = campaign.read(source_path)
            result["datasets"][dataset] = {"source_plan_sha256": ref["plan_sha256"]}
            for label, data, files, sample_range in (
                ("T20", source["datasets"][dataset], source["files"], range(140)),
                ("T40", extension, plan["files"], range(140, 280)),
            ):
                result["datasets"][dataset][label] = audit_design(
                    dataset, label, data, files, sample_range
                )
                result["elapsed_seconds"] = time.monotonic() - started
                recovery._atomic_json(RESULT, result)
                print(f"{dataset}/{label}: all 840 references resolved", flush=True)
        if recovery._file_sha256(plan_path) != EXPECTED_PLAN_SHA:
            raise RuntimeError("Original extension plan changed during reference audit.")
        result["status"] = "passed"
        result["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(RESULT, result)
        print(f"All 5,040 original occurrences resolved in {result['elapsed_seconds']:.1f} seconds.", flush=True)
    except Exception:
        result["status"] = "failed"
        result["error_traceback"] = traceback.format_exc()
        result["elapsed_seconds"] = time.monotonic() - started
        recovery._atomic_json(RESULT, result)
        raise


if __name__ == "__main__":
    main()
