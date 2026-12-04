#!/usr/bin/env python
"""Rebuild the package's selected and supplementary allocation-index tables."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


SELECTED = {
    "ACR": "selected/ACR_ConsultaDataMining201618/allocation_aware_indices.csv",
    "BPIC_2017": "selected/BPIC_2017/allocation_aware_indices.csv",
    "BPIC_2012": "selected/BPIC_2012/allocation_aware_indices.csv",
    "Sepsis": "selected/Sepsis/allocation_aware_indices.csv",
    "CallCenter": "selected/CallCenter/allocation_aware_indices.csv",
}
SUPPLEMENTARY = {
    "BPIC_2013": "supplementary/BPIC_2013/allocation_aware_indices.csv",
    "Production": "supplementary/Production/allocation_aware_indices.csv",
}
OUTPUT_FIELDS = [
    "dataset",
    "kpi",
    "group",
    "mean_conditional_mu_star",
    "median_conditional_mu_star",
    "min_conditional_mu_star",
    "max_conditional_mu_star",
    "rank",
    "allocation_count",
    "analysis_basis",
    "source_artifact",
]
EXPECTED_KPIS = {"ACT", "APT", "AWT"}


def read_index(root: Path, dataset: str, relative_path: str) -> list[dict[str, str]]:
    source = root / relative_path
    with source.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    expected_groups = set()
    for row in rows:
        if row.get("dataset") != dataset:
            raise ValueError(f"{source}: unexpected dataset {row.get('dataset')!r}")
        if row.get("kpi") not in EXPECTED_KPIS:
            raise ValueError(f"{source}: unexpected KPI {row.get('kpi')!r}")
        expected_groups.add(row.get("group"))
    if (
        len(rows) != 18
        or len(expected_groups) != 6
        or set(Counter(row["kpi"] for row in rows)) != EXPECTED_KPIS
        or any(count != 6 for count in Counter(row["kpi"] for row in rows).values())
    ):
        raise ValueError(f"{source}: expected 18 rows for 3 KPIs x 6 groups, got {len(rows)}")
    if len({(row["kpi"], row["group"]) for row in rows}) != 18:
        raise ValueError(f"{source}: duplicate KPI/group rows")
    for row in rows:
        row["rank"] = str(int(float(row["rank"])))
        row["allocation_count"] = "6"
        row["analysis_basis"] = "T20/K3; equal-weight allocation-conditional mu* over six allocation seeds"
        row["source_artifact"] = Path(relative_path).as_posix()
    return rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results-root",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "stability_results",
        help="Path to the package's stability_results folder",
    )
    args = parser.parse_args()
    root = args.results_root.resolve()

    selected_rows = []
    for dataset, relative in SELECTED.items():
        selected_rows.extend(read_index(root, dataset, relative))
    supplementary_rows = []
    for dataset, relative in SUPPLEMENTARY.items():
        supplementary_rows.extend(read_index(root, dataset, relative))

    dataset_order = {name: index for index, name in enumerate(SELECTED, 1)}
    selected_rows.sort(key=lambda row: (dataset_order[row["dataset"]], row["kpi"], int(row["rank"])))
    supplementary_rows.sort(key=lambda row: (row["dataset"], row["kpi"], int(row["rank"])))
    selected_path = root / "selected/five_dataset_indices.csv"
    supplementary_path = root / "supplementary/supplementary_final_indices.csv"
    write_csv(selected_path, selected_rows)
    write_csv(supplementary_path, supplementary_rows)

    source_paths = [root / path for path in (*SELECTED.values(), *SUPPLEMENTARY.values())]
    provenance = {
        "scope": "Final allocation-aware T20/K3 indices; K5 and other robustness analyses are stored in dataset-specific analysis folders.",
        "selection": list(SELECTED),
        "supplementary": list(SUPPLEMENTARY),
        "sources": [
            {"path": path.relative_to(root).as_posix(), "sha256": sha256(path)}
            for path in source_paths
        ],
        "generated_files": {
            "selected/five_dataset_indices.csv": {
                "rows": len(selected_rows),
                "sha256": sha256(selected_path),
            },
            "supplementary/supplementary_final_indices.csv": {
                "rows": len(supplementary_rows),
                "sha256": sha256(supplementary_path),
            },
        },
        "limitations": [
            "The table summarizes allocation-conditional mu* values; its min/max are observed ranges, not confidence intervals.",
            "Raw historical configurations, simulation traces, and pair caches are external and are not regenerated by this script.",
        ],
    }
    (root / "selected/analysis_provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Wrote {len(selected_rows)} selected and {len(supplementary_rows)} supplementary rows."
    )


if __name__ == "__main__":
    main()
