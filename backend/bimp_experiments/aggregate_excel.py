"""
Scans a BIMP experiment campaign root folder for `experiment_meta.json` files
(written by bimp_experiments/runner.py) and compiles ALL results into a single
Excel workbook - rebuilt from scratch on every call (idempotent, safe to re-run
after each small batch).

Usage:
    python aggregate_excel.py "<root_folder>" "<output_xlsx_path>"
"""
import json
import sys
from pathlib import Path

import pandas as pd


def _load_sobol_rows(meta: dict) -> list[dict]:
    rows = []
    for kpi in ["cycle_time", "processing_time", "waiting_time"]:
        sa_folder = Path(meta["run_folder"]) / f"sensitivity_analysis_{kpi}_avg"
        json_path = sa_folder / "sobol_first_and_total_order.json"
        if not json_path.exists():
            continue
        with open(json_path, "r", encoding="utf-8") as f:
            records = json.load(f)
        for r in records:
            rows.append({
                "experiment_id": meta["experiment_id"],
                "dataset": meta["dataset"],
                "seed": meta["seed"],
                "method": "sobol",
                "setting_label": meta["setting_label"],
                "n_samples": meta.get("n_samples"),
                "cases": r.get("cases"),
                "kpi": kpi,
                "group": r.get("group"),
                "S1": r.get("S1"),
                "S1_conf": r.get("S1_conf"),
                "ST": r.get("ST"),
                "ST_conf": r.get("ST_conf"),
                "mu_star": None,
                "mu_star_conf": None,
                "sigma": None,
            })
    return rows


def _load_morris_rows(meta: dict) -> list[dict]:
    rows = []
    for kpi in ["cycle_time", "processing_time", "waiting_time"]:
        sa_folder = Path(meta["run_folder"]) / f"sensitivity_analysis_{kpi}_avg"
        json_path = sa_folder / "morris_first_order.json"
        if not json_path.exists():
            continue
        with open(json_path, "r", encoding="utf-8") as f:
            records = json.load(f)
        for r in records:
            rows.append({
                "experiment_id": meta["experiment_id"],
                "dataset": meta["dataset"],
                "seed": meta["seed"],
                "method": "morris",
                "setting_label": meta["setting_label"],
                "n_samples": meta.get("n_trajectories"),
                "cases": r.get("cases"),
                "kpi": kpi,
                "group": r.get("name"),
                "S1": None,
                "S1_conf": None,
                "ST": None,
                "ST_conf": None,
                "mu_star": r.get("mu_star"),
                "mu_star_conf": r.get("mu_star_conf"),
                "sigma": r.get("sigma"),
            })
    return rows


def aggregate(root_folder: str, output_xlsx: str) -> pd.DataFrame:
    root = Path(root_folder)
    meta_files = sorted(root.glob("**/experiment_meta.json"))
    if not meta_files:
        raise FileNotFoundError(f"No experiment_meta.json found under {root}")

    all_rows = []
    for mf in meta_files:
        with open(mf, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if meta["method"] == "sobol":
            all_rows.extend(_load_sobol_rows(meta))
        else:
            all_rows.extend(_load_morris_rows(meta))

    df = pd.DataFrame(all_rows)
    df = df.sort_values(["experiment_id", "dataset", "kpi", "seed", "setting_label", "cases"]).reset_index(drop=True)

    with pd.ExcelWriter(output_xlsx, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="all_results_long", index=False)

        for exp_id, df_exp in df.groupby("experiment_id"):
            sheet_name = str(exp_id)[:31]  # Excel sheet name limit
            df_exp.to_excel(writer, sheet_name=sheet_name, index=False)

    print(f"Wrote {len(df)} rows from {len(meta_files)} experiment runs to {output_xlsx}")
    print(f"Experiments found: {sorted(df['experiment_id'].unique().tolist())}")
    return df


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python aggregate_excel.py <root_folder> <output_xlsx_path>")
        sys.exit(1)
    aggregate(sys.argv[1], sys.argv[2])
