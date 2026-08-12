"""
Extended analysis: ST stability, S1 vs ST rank correlations, and confidence-interval
overlap examination for the BIMP case-count convergence study (500 vs 1000 cases,
the only two complete Sobol designs). 1500/2000 remain INVALID/INCOMPLETE (missing
samples - not dropped, not imputed, indices simply not computed for them).
"""
import json
from pathlib import Path

import pandas as pd
from scipy.stats import spearmanr

import sys
sys.path.insert(0, str(Path(__file__).parent))

from src.sensitivity_analysis.sobol_analysis import sobol_analysis

RUN_FOLDER = Path(r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CASECOUNT_STUDY_sobol128_2012")
SA_INPUT_DIR = RUN_FOLDER / "sensitivity_analysis_inputs"
SIM_RESULTS_DIR = RUN_FOLDER / "simulation_results"
CASES_LIST = [500, 1000, 1500, 2000]
VALID_CASES = [500, 1000]  # only complete designs
METRICS = ["cycle_time", "processing_time", "waiting_time"]
STAT_TYPE = "avg"

with open(SA_INPUT_DIR / "sa_config.json", "r", encoding="utf-8") as f:
    sa_config = json.load(f)

problem = sa_config["problem"]
expected_total_samples = sa_config["expected_total_samples"]
seed = sa_config["seed"]
calc_second_order = sa_config["calc_second_order"]

# ---- Completeness re-check (for the record, not recomputed logic) ----
failed_ids_by_cases = {}
for cases in CASES_LIST:
    run1_dir = SIM_RESULTS_DIR / f"sim_results_{cases}_cases" / "run_1"
    error_files = sorted(run1_dir.glob("errors_chunk_*.parquet"))
    failed_ids = set()
    for ef in error_files:
        df_err = pd.read_parquet(ef)
        failed_ids.update(int(x) for x in df_err["sample_id"].tolist())
    failed_ids_by_cases[cases] = failed_ids

print("Completeness check (unchanged from prior run):")
for cases in CASES_LIST:
    completeness = expected_total_samples - len(failed_ids_by_cases[cases])
    status = "COMPLETE" if completeness == expected_total_samples else f"INVALID/INCOMPLETE ({len(failed_ids_by_cases[cases])} missing: {sorted(failed_ids_by_cases[cases])})"
    print(f"  cases={cases}: {completeness}/{expected_total_samples}  [{status}]")

# ---- Load process_kpis ----
parquet_files_processed = []
for cases in CASES_LIST:
    pfile = SA_INPUT_DIR / f"run_avg_{cases}_cases" / f"process_kpis_{cases}_cases.parquet"
    df = pd.read_parquet(pfile)
    df["num_cases"] = cases
    parquet_files_processed.append(df)
process_kpis = pd.concat(parquet_files_processed, ignore_index=True)

# ---- Recompute Sobol S1/ST (with conf intervals) for the 2 valid case counts ----
sobol_full: dict[int, dict[str, pd.DataFrame]] = {}
for cases in VALID_CASES:
    sobol_full[cases] = {}
    for metric in METRICS:
        df_metric = process_kpis[process_kpis["metric"] == metric][["num_cases", "sample_id", STAT_TYPE]].copy()
        first_total, _ = sobol_analysis(
            stat_type=STAT_TYPE,
            df_output_metric=df_metric,
            problem=problem,
            calc_second_order=calc_second_order,
            seed=seed,
            cases_list=[cases],
            expected_total_samples=expected_total_samples,
        )
        sobol_full[cases][metric] = first_total.set_index("group")

print("\n" + "=" * 110)
print("### 1) FULL S1 / ST TABLE WITH CONFIDENCE INTERVALS (500 vs 1000 cases) ###")
print("=" * 110)

for metric in METRICS:
    print(f"\n--- metric: {metric} ---")
    for cases in VALID_CASES:
        df = sobol_full[cases][metric]
        print(f"\n  cases={cases}:")
        for g, row in df.iterrows():
            print(
                f"    {g:38s} S1={row['S1']:+.4f} (±{row['S1_conf']:.4f})   "
                f"ST={row['ST']:+.4f} (±{row['ST_conf']:.4f})"
            )

# ---------------------------------------------------------------------------
# 2) S1 and ST rank correlations separately
# ---------------------------------------------------------------------------
print("\n" + "=" * 110)
print("### 2) S1 vs ST RANK STABILITY (500 vs 1000 cases) ###")
print("=" * 110)

rank_corr_summary = {}
for metric in METRICS:
    print(f"\n--- metric: {metric} ---")
    s1_ranks = {}
    st_ranks = {}
    for cases in VALID_CASES:
        df = sobol_full[cases][metric]
        s1_ranks[cases] = df["S1"].rank(ascending=False)
        st_ranks[cases] = df["ST"].rank(ascending=False)

    s1_combined = pd.DataFrame(s1_ranks)
    st_combined = pd.DataFrame(st_ranks)

    print("  S1 ranks:")
    print(s1_combined.to_string())
    print("  ST ranks:")
    print(st_combined.to_string())

    rho_s1, p_s1 = spearmanr(s1_combined[VALID_CASES[0]], s1_combined[VALID_CASES[1]])
    rho_st, p_st = spearmanr(st_combined[VALID_CASES[0]], st_combined[VALID_CASES[1]])
    print(f"  Spearman rho (S1 ranking, 500 vs 1000) = {rho_s1:.4f}  (p={p_s1:.4f})")
    print(f"  Spearman rho (ST ranking, 500 vs 1000) = {rho_st:.4f}  (p={p_st:.4f})")

    top_500_s1 = sobol_full[500][metric]["S1"].idxmax()
    top_1000_s1 = sobol_full[1000][metric]["S1"].idxmax()
    top_500_st = sobol_full[500][metric]["ST"].idxmax()
    top_1000_st = sobol_full[1000][metric]["ST"].idxmax()

    rank_corr_summary[metric] = {
        "rho_S1": rho_s1,
        "rho_ST": rho_st,
        "top_group_500_S1": top_500_s1,
        "top_group_1000_S1": top_1000_s1,
        "top_group_500_ST": top_500_st,
        "top_group_1000_ST": top_1000_st,
    }

# ---------------------------------------------------------------------------
# 3) Confidence-interval overlap examination
# ---------------------------------------------------------------------------
print("\n" + "=" * 110)
print("### 3) CONFIDENCE-INTERVAL OVERLAP BETWEEN ADJACENT-RANKED GROUPS ###")
print("=" * 110)


def _ci_overlap(lo1, hi1, lo2, hi2):
    return max(lo1, lo2) <= min(hi1, hi2)


for metric in METRICS:
    print(f"\n--- metric: {metric} ---")
    for cases in VALID_CASES:
        df = sobol_full[cases][metric]
        print(f"\n  cases={cases} (sorted by ST, checking overlap between adjacent groups):")
        df_sorted = df.sort_values("ST", ascending=False)
        rows = list(df_sorted.iterrows())
        for i in range(len(rows) - 1):
            g1, r1 = rows[i]
            g2, r2 = rows[i + 1]
            lo1, hi1 = r1["ST"] - r1["ST_conf"], r1["ST"] + r1["ST_conf"]
            lo2, hi2 = r2["ST"] - r2["ST_conf"], r2["ST"] + r2["ST_conf"]
            overlap = _ci_overlap(lo1, hi1, lo2, hi2)
            flag = "OVERLAP (not distinguishable)" if overlap else "separated (distinguishable)"
            print(
                f"    {g1:38s} ST=[{lo1:+.4f},{hi1:+.4f}]  vs  "
                f"{g2:38s} ST=[{lo2:+.4f},{hi2:+.4f}]  -> {flag}"
            )

# ---------------------------------------------------------------------------
# 4) Final summary table
# ---------------------------------------------------------------------------
print("\n" + "=" * 110)
print("### 4) FINAL SUMMARY TABLE ###")
print("=" * 110)

summary_rows = []
for metric in METRICS:
    s = rank_corr_summary[metric]
    stable = (s["rho_S1"] >= 0.8) and (s["rho_ST"] >= 0.8)
    summary_rows.append(
        {
            "KPI": metric,
            "S1_rank_corr(500v1000)": round(s["rho_S1"], 4),
            "ST_rank_corr(500v1000)": round(s["rho_ST"], 4),
            "top_group_500(S1)": s["top_group_500_S1"],
            "top_group_1000(S1)": s["top_group_1000_S1"],
            "top_group_500(ST)": s["top_group_500_ST"],
            "top_group_1000(ST)": s["top_group_1000_ST"],
            "ranking_stable?": "YES" if stable else "NO",
        }
    )

summary_df = pd.DataFrame(summary_rows)
print(summary_df.to_string(index=False))

print("\nNOTE: This table concerns RANKING stability only (relative importance of")
print("parameter groups). It does NOT imply KPI convergence - absolute KPI means")
print("(cycle_time, waiting_time) are still increasing substantially from 500->2000")
print("cases with no plateau observed (see prior completeness/KPI report). 1500 and")
print("2000-case Sobol designs remain INVALID/INCOMPLETE (1 and 3 missing samples")
print("respectively, due to the BIMP 1095-day limit) - not dropped, not imputed,")
print("simply not computed, per instructions.")

print("\nDONE - extended ST/CI analysis complete.")
