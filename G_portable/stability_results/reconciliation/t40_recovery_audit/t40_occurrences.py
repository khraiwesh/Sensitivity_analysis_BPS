from pathlib import Path

import pandas as pd

import recover_configuration_g_acr_seed200_t80 as recovery
import recover_configuration_g_range as range_recovery
import run_configuration_g_independent_validation as campaign


def occurrence_reference(data, allocation, sample):
    profile = data["profiles"][str(allocation)]
    digest = profile["occurrences"][str(sample)]
    if digest in data["unique"]:
        item = data["unique"][digest]
        kind = "unique"
    elif digest in data.get("prefix_reused", {}):
        item = data["prefix_reused"][digest]
        kind = "prefix_reused"
    else:
        raise RuntimeError(f"Unresolved occurrence {allocation}/{sample}: {digest}")
    if not isinstance(item["sample_id"], int) or "ordered_sha256" not in item:
        raise RuntimeError(f"Invalid source record for {allocation}/{sample}: {digest}")
    return digest, item, kind


def load_verified_configuration(data, file_hashes, allocation, sample):
    digest, item, kind = occurrence_reference(data, allocation, sample)
    path = Path(item["chunk"])
    if recovery._file_sha256(path) != file_hashes[str(path)]:
        raise RuntimeError(f"Source chunk changed: {path}")
    chunk = campaign.read(path)
    config = chunk[str(item["sample_id"])]
    if (recovery._canonical_sha256(config) != digest
            or range_recovery._ordered_hash(config) != item["ordered_sha256"]):
        raise RuntimeError(f"Source configuration identity differs: {allocation}/{sample}")
    return digest, item, kind, config


def remap_process_frame(frame, source_sample, occurrence_sample):
    if frame.empty or set(frame["sample_id"].astype(int)) != {source_sample}:
        raise RuntimeError("Cached process sample identity differs from its manifest.")
    if frame["metric"].duplicated().any():
        raise RuntimeError("Cached process frame has duplicate metrics.")
    remapped = frame.copy()
    remapped["sample_id"] = int(occurrence_sample)
    return remapped
