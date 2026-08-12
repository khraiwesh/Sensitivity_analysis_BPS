"""
Analysis driver for the BIMP case-count convergence/stability study.
Reads the already-completed simulation outputs under
BIMP_CASECOUNT_STUDY_sobol128_2012 and produces:
  1. Completeness table per case count (failed sample_ids + reason)
  2. KPI descriptive stats per case count (full-available-sample + common-subset)
  3. Sobol S1/ST indices per case count where design is complete (1024/1024)
  4. Group ranking comparison + Spearman rank correlation between valid case counts
  5. A stabilization verdict
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import sys
sys.path.insert(0, str(Path(__file__).parent))

from src.sensitivity_analysis.sobol_analysis import sobol_analysis

RUN_FOLDER = Path(r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CASECOUNT_STUDY_sobol128_2012")
SA_INPUT_DIR = RUN_FOLDER / "sensitivity_analysis_inputs"
SIM_RESULTS_DIR = RUN_FOLDER / "simulation_results"
CASES_LIST = [500, 1000, 1500, 2000]
METRICS = ["cycle_time", "processing_time", "waiting_time"]
STAT_TYPE = "avg"

with open(SA_INPUT_DIR / "sa_config.json", "r", encoding="utf-8") as f:
    sa_config = json.load(f)

problem = sa_config["problem"]
expected_total_samples = sa_config["expected_total_samples"]
seed = sa_config["seed"]
calc_second_order = sa_config["calc_second_order"]

print(f"Expected total samples: {expected_total_samples}")
print("=" * 100)

# ---------------------------------------------------------------------------
# 1) Completeness per case count
# ---------------------------------------------------------------------------
print("\n### 1) COMPLETENESS PER CASE COUNT ###\n")
failed_ids_by_cases: dict[int, set[int]] = {}
for cases in CASES_LIST:
    run1_dir = SIM_RESULTS_DIR / f"sim_results_{cases}_cases" / "run_1"
    error_files = sorted(run1_dir.glob("errors_chunk_*.parquet"))
    failed_ids = set()
    error_types = {}
    for ef in error_files:
        df_err = pd.read_parquet(ef)
        for _, row in df_err.iterrows():
            sid = int(row["sample_id"])
            failed_ids.add(sid)
            err_msg = str(row["error"])
            if "BIMP_MAX_CYCLE_TIME_EXCEEDED" in err_msg:
                error_types[sid] = "MAX_CYCLE_TIME_EXCEEDED (1095-day limit)"
            else:
                error_types[sid] = err_msg[:80]
    failed_ids_by_cases[cases] = failed_ids
    completeness = expected_total_samples - len(failed_ids)
    status = "COMPLETE" if completeness == expected_total_samples else "INCOMPLETE"
    print(f"cases={cases:5d}: {completeness}/{expected_total_samples} samples OK  [{status}]")
    if failed_ids:
        for sid in sorted(failed_ids):
            print(f"    sample {sid}: {error_types[sid]}")

# common subset of samples that succeeded at ALL case counts
all_failed_union = set().union(*failed_ids_by_cases.values())
common_ok_ids = set(range(expected_total_samples)) - all_failed_union
print(f"\nSamples that failed at ANY case count (union): {sorted(all_failed_union)}")
print(f"Common successful subset across ALL 4 case counts: {len(common_ok_ids)}/{expected_total_samples}")

# ---------------------------------------------------------------------------
# 2) Load & concat process_kpis for all case counts
# ---------------------------------------------------------------------------
print("\n" + "=" * 100)
print("\n### 2) KPI DESCRIPTIVE STATS PER CASE COUNT ###\n")

parquet_files_processed = []
for cases in CASES_LIST:
    pfile = SA_INPUT_DIR / f"run_avg_{cases}_cases" / f"process_kpis_{cases}_cases.parquet"
    df = pd.read_parquet(pfile)
    df["num_cases"] = cases
    parquet_files_processed.append(df)
process_kpis = pd.concat(parquet_files_processed, ignore_index=True)

for metric in METRICS:
    print(f"\n--- KPI: {metric} ({STAT_TYPE}) ---")
    df_metric = process_kpis[process_kpis["metric"] == metric]
    print(f"{'cases':>8} | {'n (all avail.)':>15} | {'mean':>10} | {'median':>10} | {'std':>10} || {'n (common)':>10} | {'mean(common)':>13} | {'median(common)':>15}")
    for cases in CASES_LIST:
        sub_all = df_metric[df_metric["num_cases"] == cases]
        vals_all = sub_all[STAT_TYPE].astype(float)
        sub_common = sub_all[sub_all["sample_id"].astype(int).isin(common_ok_ids)]
        vals_common = sub_common[STAT_TYPE].astype(float)
        print(
            f"{cases:8d} | {len(vals_all):15d} | {vals_all.mean():10.2f} | {vals_all.median():10.2f} | {vals_all.std():10.2f} "
            f"|| {len(vals_common):10d} | {vals_common.mean():13.2f} | {vals_common.median():15.2f}"
        )

# ---------------------------------------------------------------------------
# 3) Sobol S1/ST per case count (only where complete)
# ---------------------------------------------------------------------------
print("\n" + "=" * 100)
print("\n### 3) SOBOL S1/ST PER CASE COUNT (only complete designs) ###\n")

sobol_results: dict[int, dict[str, pd.DataFrame]] = {}
for cases in CASES_LIST:
    completeness = expected_total_samples - len(failed_ids_by_cases[cases])
    if completeness != expected_total_samples:
        print(f"cases={cases}: INVALID/INCOMPLETE - {len(failed_ids_by_cases[cases])} missing samples, Sobol indices NOT computed.")
        continue

    sobol_results[cases] = {}
    for metric in METRICS:
        df_metric = process_kpis[process_kpis["metric"] == metric][["num_cases", "sample_id", STAT_TYPE]].copy()
        try:
            first_total, _ = sobol_analysis(
                stat_type=STAT_TYPE,
                df_output_metric=df_metric,
                problem=problem,
                calc_second_order=calc_second_order,
                seed=seed,
                cases_list=[cases],
                expected_total_samples=expected_total_samples,
            )
            sobol_results[cases][metric] = first_total
            print(f"\ncases={cases}, metric={metric}: Sobol OK")
            print(first_total[["group", "S1", "ST"]].to_string(index=False))
        except Exception as e:
            print(f"cases={cases}, metric={metric}: Sobol FAILED - {e}")

# ---------------------------------------------------------------------------
# 4) Rank comparison + Spearman correlation between valid case counts
# ---------------------------------------------------------------------------
print("\n" + "=" * 100)
print("\n### 4) GROUP RANKING COMPARISON + SPEARMAN CORRELATION ###\n")

valid_cases = sorted(sobol_results.keys())
print(f"Valid (complete) case counts available for Sobol comparison: {valid_cases}")

for metric in METRICS:
    print(f"\n--- metric: {metric} ---")
    rank_tables = {}
    for cases in valid_cases:
        df = sobol_results[cases][metric][["group", "ST"]].copy()
        df = df.sort_values("ST", ascending=False).reset_index(drop=True)
        df["rank"] = range(1, len(df) + 1)
        rank_tables[cases] = df.set_index("group")["rank"]

    if len(valid_cases) >= 2:
        combined = pd.DataFrame(rank_tables)
        print(combined)
        for i in range(len(valid_cases) - 1):
            c1, c2 = valid_cases[i], valid_cases[i + 1]
            rho, pval = spearmanr(combined[c1], combined[c2])
            print(f"Spearman rank correlation (ST ranking) between cases={c1} and cases={c2}: rho={rho:.4f}, p={pval:.4f}")
    else:
        print("Not enough valid case counts (need >= 2) to compute rank correlation.")

print("\n" + "=" * 100)
print("\nDONE - analysis complete.")
