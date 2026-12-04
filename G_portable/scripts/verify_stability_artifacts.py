#!/usr/bin/env python
"""Verify packaged stability tables, model hashes, and local Markdown links."""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote


SELECTED_DATASETS = ["ACR", "BPIC_2017", "BPIC_2012", "Sepsis", "CallCenter"]
SUPPLEMENTARY_DATASETS = ["BPIC_2013", "Production"]
INDEX_SOURCES = {
    "ACR": "selected/ACR_ConsultaDataMining201618/allocation_aware_indices.csv",
    "BPIC_2017": "selected/BPIC_2017/allocation_aware_indices.csv",
    "BPIC_2012": "selected/BPIC_2012/allocation_aware_indices.csv",
    "Sepsis": "selected/Sepsis/allocation_aware_indices.csv",
    "CallCenter": "selected/CallCenter/allocation_aware_indices.csv",
    "BPIC_2013": "supplementary/BPIC_2013/allocation_aware_indices.csv",
    "Production": "supplementary/Production/allocation_aware_indices.csv",
}
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_index(path: Path, datasets: list[str], expected_rows: int) -> list[str]:
    errors = []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != expected_rows:
        errors.append(f"{path}: expected {expected_rows} rows, found {len(rows)}")
    for dataset in datasets:
        subset = [row for row in rows if row.get("dataset") == dataset]
        if len(subset) != 18:
            errors.append(f"{path}: {dataset} expected 18 rows, found {len(subset)}")
            continue
        if len({(row.get("kpi"), row.get("group")) for row in subset}) != 18:
            errors.append(f"{path}: {dataset} contains duplicate KPI/group rows")
        kpi_counts = Counter(row.get("kpi") for row in subset)
        if set(kpi_counts) != {"ACT", "APT", "AWT"} or any(
            count != 6 for count in kpi_counts.values()
        ):
            errors.append(f"{path}: {dataset} must contain six rows for each of ACT/APT/AWT")
        if any(row.get("allocation_count") != "6" for row in subset):
            errors.append(f"{path}: {dataset} has an unexpected allocation count")
    return errors


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to the standalone Configuration_G folder",
    )
    args = parser.parse_args()
    root = args.package_root.resolve()
    results = root / "stability_results"
    errors = []

    errors.extend(
        verify_index(results / "selected/five_dataset_indices.csv", SELECTED_DATASETS, 90)
    )
    errors.extend(
        verify_index(
            results / "supplementary/supplementary_final_indices.csv",
            SUPPLEMENTARY_DATASETS,
            36,
        )
    )
    for consolidated_path, datasets in (
        (results / "selected/five_dataset_indices.csv", SELECTED_DATASETS),
        (results / "supplementary/supplementary_final_indices.csv", SUPPLEMENTARY_DATASETS),
    ):
        consolidated = {
            (row["dataset"], row["kpi"], row["group"]): row
            for row in read_rows(consolidated_path)
        }
        for dataset in datasets:
            source = results / INDEX_SOURCES[dataset]
            source_rows = {
                (row["dataset"], row["kpi"], row["group"]): row
                for row in read_rows(source)
            }
            for key, source_row in source_rows.items():
                result_row = consolidated.get(key)
                if result_row is None:
                    errors.append(f"{consolidated_path}: missing source row {key}")
                    continue
                for field in (
                    "mean_conditional_mu_star",
                    "min_conditional_mu_star",
                    "max_conditional_mu_star",
                    "rank",
                ):
                    source_value = source_row.get(field, "")
                    result_value = result_row.get(field, "")
                    if source_value in ("", "nan") and result_value in ("", "nan"):
                        continue
                    try:
                        if abs(float(source_value) - float(result_value)) > 1e-9:
                            errors.append(f"{consolidated_path}: source mismatch for {key} {field}")
                    except ValueError:
                        errors.append(f"{consolidated_path}: invalid numeric value for {key} {field}")
    legacy_index = results / "supplementary/superseded/previous_five_dataset_indices.csv"
    if not legacy_index.is_file():
        errors.append("Missing preserved legacy five-dataset table")
    else:
        with legacy_index.open(newline="", encoding="utf-8-sig") as stream:
            if len(list(csv.DictReader(stream))) != 5886:
                errors.append("Preserved legacy index no longer has its verified 5,886 rows")

    expected_folders = [
        results / "selected/ACR_ConsultaDataMining201618",
        *(results / f"selected/{dataset}" for dataset in SELECTED_DATASETS[1:]),
        *(results / f"supplementary/{dataset}" for dataset in SUPPLEMENTARY_DATASETS),
        results / "selected/Academic_Credentials_NOT_EVALUATED",
    ]
    for folder in expected_folders:
        if not folder.is_dir():
            errors.append(f"Missing dataset folder: {folder.relative_to(root)}")
    for folder in expected_folders[:-1]:
        for filename in ("experiment_settings.json", "allocation_aware_indices.csv", "analysis_provenance.json"):
            if not (folder / filename).is_file():
                errors.append(f"Missing dataset artifact: {(folder / filename).relative_to(root)}")

    manifest_path = root / "models/model_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for dataset in manifest.get("datasets", []):
        for relative in dataset.get("files", {}).values():
            model_path = root / "models" / relative
            if not model_path.is_file():
                errors.append(f"Missing bundled model: {model_path.relative_to(root)}")
        if dataset.get("dataset") == "CallCenter":
            for key, relative in dataset.get("files", {}).items():
                actual = digest(root / "models" / relative)
                expected = dataset["sha256"][key]
                if actual != expected:
                    errors.append(f"CallCenter {key} checksum mismatch")

    package_manifest_path = root / "package_manifest.json"
    if not package_manifest_path.is_file():
        errors.append("Missing package_manifest.json")
    else:
        package_manifest = json.loads(package_manifest_path.read_text(encoding="utf-8"))
        for entry in package_manifest.get("files", []):
            artifact = root / entry["path"]
            if not artifact.is_file():
                errors.append(f"Missing package file: {entry['path']}")
            elif artifact.stat().st_size != entry["size_bytes"] or digest(artifact) != entry["sha256"]:
                errors.append(f"Package manifest mismatch: {entry['path']}")

    for provenance in (
        *results.glob("selected/*/analysis_provenance.json"),
        *results.glob("supplementary/*/analysis_provenance.json"),
    ):
        records = json.loads(provenance.read_text(encoding="utf-8")).get("sources", [])
        for record in records:
            relative = record.get("path")
            if not relative:
                continue
            artifact = results / relative
            if not artifact.is_file():
                errors.append(f"Missing packaged provenance artifact: {relative}")
            elif digest(artifact) != record.get("packaged_sha256"):
                errors.append(f"Packaged artifact checksum mismatch: {relative}")

    for markdown in root.rglob("*.md"):
        if any(part in {"node_modules", "dist", ".venv"} for part in markdown.parts):
            continue
        text = markdown.read_text(encoding="utf-8", errors="replace")
        private_markers = ("OneDrive" + " - GJU", "AppData" + chr(92) + "Local", "Users" + chr(92))
        if any(marker.casefold() in text.casefold() for marker in private_markers):
            errors.append(f"Machine-specific path found in {markdown.relative_to(root)}")
        for raw_target in MARKDOWN_LINK.findall(text):
            target = unquote(raw_target.strip().split("#", 1)[0])
            if not target or target.startswith(("http://", "https://", "mailto:", "file:")):
                continue
            linked = (markdown.parent / target).resolve()
            if not linked.is_relative_to(root.resolve()):
                errors.append(
                    f"Markdown link leaves package in {markdown.relative_to(root)}: {raw_target}"
                )
            elif not linked.exists():
                errors.append(
                    f"Broken local Markdown link in {markdown.relative_to(root)}: {raw_target}"
                )

    for must_exist in (
        root / "stability_results/standalone_verification.md",
        root / "scripts/build_stability_indexes.py",
        root / "scripts/verify_stability_artifacts.py",
    ):
        if not must_exist.is_file():
            errors.append(f"Missing required verification artifact: {must_exist.relative_to(root)}")

    if errors:
        print("\n".join(f"FAIL: {error}" for error in errors))
        return 1
    print("PASS: dataset index shapes, model checksums, local Markdown links, and portable-path scan.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
