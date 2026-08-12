"""
Compare BIMP Sobol results at cases=1000 between N=128 (original study) and
N=512 (new run requested by user). Computes S1/ST with confidence intervals
for both, checks completeness, and compares group rankings (S1 and ST
separately) via Spearman rank correlation.

No changes to bounds/limits/etc - purely a read + sobol_analysis() + compare
script. Both designs use the SAME 6 groups (Gateways, Tasks and Resources
Distributions, Arrival Calendar, Resource Calendars, Arrival Distribution,
Resource Numbers), calc_second_order=False, seed=100.
"""
import json
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).parent))

from src.sensitivity_analysis.sobol_analysis import sobol_analysis

N128_ROOT = Path(r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CASECOUNT_STUDY_sobol128_2012")
N512_ROOT = Path(r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_N512_1000cases_sobol512_2012")

METRICS = ["cycle_time", "processing_time", "waiting_time"]
STAT_TYPE = "avg"
CASES = 1000


def load_config_and_kpis(root: Path, cases: int):
    sa_config_path = root / "sensitivity_analysis_inputs" / "sa_config.json"
    with open(sa_config_path, "r", encoding="utf-8") as f:
        sa_config = json.load(f)
    problem = sa_config["problem"]
    expected_total_samples = sa_config["expected_total_samples"]
    seed = sa_config.get("seed", 100)
    calc_second_order = sa_config.get("calc_second_order", False)

    kpi_path = root / "sensitivity_analysis_inputs" / f"run_avg_{cases}_cases" / f"process_kpis_{cases}_cases.parquet"
    df = pd.read_parquet(kpi_path)
    df["num_cases"] = cases
    return problem, expected_total_samples, seed, calc_second_order, df


def check_completeness(df: pd.DataFrame, expected_total_samples: int, label: str):
    present_ids = set(df["sample_id"].astype(int).unique().tolist())
    expected_ids = set(range(expected_total_samples))
    missing = sorted(expected_ids - present_ids)
    unexpected = sorted(present_ids - expected_ids)
    print(f"[{label}] expected_total_samples={expected_total_samples}, "
          f"present_unique_sample_ids={len(present_ids)}, missing={len(missing)}, "
          f"unexpected={len(unexpected)}")
    if missing:
        print(f"    missing sample_ids (first 20): {missing[:20]}")
    return len(missing) == 0 and len(unexpected) == 0


if __name__ == "__main__":
    print("=" * 90)
    print(f"BIMP Sobol comparison at cases={CASES}: N=128 vs N=512")
    print("=" * 90)

    problem_128, exp_128, seed_128, cso_128, df_128 = load_config_and_kpis(N128_ROOT, CASES)
    problem_512, exp_512, seed_512, cso_512, df_512 = load_config_and_kpis(N512_ROOT, CASES)

    print(f"\nN=128 study: seed={seed_128}, calc_second_order={cso_128}, expected_total_samples={exp_128}")
    print(f"N=512 study: seed={seed_512}, calc_second_order={cso_512}, expected_total_samples={exp_512}")

    print(f"\nGroups match: {problem_128.get('groups') == problem_512.get('groups')}")
    print(f"Bounds match: {problem_128.get('bounds') == problem_512.get('bounds')}")

    print("\n--- Section 1: Completeness ---")
    ok_128 = check_completeness(df_128, exp_128, "N=128, cases=1000")
    ok_512 = check_completeness(df_512, exp_512, "N=512, cases=1000")

    if not (ok_128 and ok_512):
        print("\n[ABORT] One of the two designs is incomplete - cannot safely run Sobol analysis.")
        sys.exit(1)

    sobol_128 = {}
    sobol_512 = {}

    print("\n--- Section 2: Sobol S1/ST with confidence intervals ---")
    for metric in METRICS:
        df_metric_128 = df_128[df_128["metric"] == metric][["num_cases", "sample_id", STAT_TYPE]]
        df_metric_512 = df_512[df_512["metric"] == metric][["num_cases", "sample_id", STAT_TYPE]]

        res_128, _ = sobol_analysis(
            stat_type=STAT_TYPE, df_output_metric=df_metric_128, problem=problem_128,
            calc_second_order=False, seed=seed_128, cases_list=[CASES],
            expected_total_samples=exp_128,
        )
        res_512, _ = sobol_analysis(
            stat_type=STAT_TYPE, df_output_metric=df_metric_512, problem=problem_512,
            calc_second_order=False, seed=seed_512, cases_list=[CASES],
            expected_total_samples=exp_512,
        )

        sobol_128[metric] = res_128.set_index("group")
        sobol_512[metric] = res_512.set_index("group")

        print(f"\n=== {metric} ===")
        print(f"-- N=128 (cases={CASES}) --")
        for g, row in sobol_128[metric].sort_values("ST", ascending=False).iterrows():
            print(f"  {g:40s} S1={row['S1']:+.4f} (+/-{row['S1_conf']:.4f})   "
                  f"ST={row['ST']:+.4f} (+/-{row['ST_conf']:.4f})")
        print(f"-- N=512 (cases={CASES}) --")
        for g, row in sobol_512[metric].sort_values("ST", ascending=False).iterrows():
            print(f"  {g:40s} S1={row['S1']:+.4f} (+/-{row['S1_conf']:.4f})   "
                  f"ST={row['ST']:+.4f} (+/-{row['ST_conf']:.4f})")

    print("\n--- Section 3: Rank comparison (N=128 vs N=512, at cases=1000) ---")
    summary_rows = []
    for metric in METRICS:
        df128 = sobol_128[metric].copy()
        df512 = sobol_512[metric].copy()

        df128["S1_rank"] = df128["S1"].rank(ascending=False)
        df128["ST_rank"] = df128["ST"].rank(ascending=False)
        df512["S1_rank"] = df512["S1"].rank(ascending=False)
        df512["ST_rank"] = df512["ST"].rank(ascending=False)

        groups = df128.index.tolist()
        s1_rho, s1_p = spearmanr(df128.loc[groups, "S1_rank"], df512.loc[groups, "S1_rank"])
        st_rho, st_p = spearmanr(df128.loc[groups, "ST_rank"], df512.loc[groups, "ST_rank"])

        top_s1_128 = df128["S1"].idxmax()
        top_s1_512 = df512["S1"].idxmax()
        top_st_128 = df128["ST"].idxmax()
        top_st_512 = df512["ST"].idxmax()

        print(f"\n{metric}:")
        print(f"  S1 rank corr (N=128 vs N=512) = {s1_rho:.4f} (p={s1_p:.4f})")
        print(f"  ST rank corr (N=128 vs N=512) = {st_rho:.4f} (p={st_p:.4f})")
        print(f"  Top group by S1: N=128={top_s1_128!r}  N=512={top_s1_512!r}")
        print(f"  Top group by ST: N=128={top_st_128!r}  N=512={top_st_512!r}")

        print(f"  Rank table (group, S1_rank@128, S1_rank@512, ST_rank@128, ST_rank@512):")
        for g in groups:
            print(f"    {g:40s} S1: {df128.loc[g,'S1_rank']:.0f} -> {df512.loc[g,'S1_rank']:.0f}   "
                  f"ST: {df128.loc[g,'ST_rank']:.0f} -> {df512.loc[g,'ST_rank']:.0f}")

        summary_rows.append({
            "KPI": metric,
            "S1_rank_corr(128v512)": round(s1_rho, 4),
            "ST_rank_corr(128v512)": round(st_rho, 4),
            "top_group_N128(S1)": top_s1_128,
            "top_group_N512(S1)": top_s1_512,
            "top_group_N128(ST)": top_st_128,
            "top_group_N512(ST)": top_st_512,
            "ranking_stable?": "YES" if (s1_rho >= 0.8 and st_rho >= 0.8) else "NO",
        })

    print("\n--- Section 4: Final summary table ---")
    summary_df = pd.DataFrame(summary_rows)
    print(summary_df.to_string(index=False))

    print("\n--- Section 5: CI width comparison (does N=512 tighten the CIs?) ---")
    for metric in METRICS:
        df128 = sobol_128[metric]
        df512 = sobol_512[metric]
        mean_st_conf_128 = df128["ST_conf"].mean()
        mean_st_conf_512 = df512["ST_conf"].mean()
        mean_s1_conf_128 = df128["S1_conf"].mean()
        mean_s1_conf_512 = df512["S1_conf"].mean()
        print(f"{metric}: mean S1_conf N=128={mean_s1_conf_128:.4f} -> N=512={mean_s1_conf_512:.4f}   "
              f"mean ST_conf N=128={mean_st_conf_128:.4f} -> N=512={mean_st_conf_512:.4f}")

    print("\nDONE - comparison complete.")
