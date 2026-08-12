"""
BIMP calibration pre-study, Part B: Sobol base-sample-size (N) stability check.

Runs Sobol N = 128, 512, 1024 at cases=1000, seed=100, for BOTH datasets
(BPIC_2012 and BPIC_2017), using the full 6-group between-groups design
(Gateways, Tasks & Resources Distributions, Arrival Calendar, Resource
Calendars, Arrival Distribution, Resource Numbers) - same design used
throughout this project. Purpose: determine the smallest Sobol N at which
S1/ST group rankings stabilize for BIMP (per the pre-registered plan: try
512 and 1024, escalate to 2048 only if 1024 has not stabilized).

Part A (BIMP's 1095-day max-cycle-time cap forcing 1000 cases instead of
3000) is NOT re-run here - it was already established with hard evidence in
a prior session (see /memories/repo/bimp-sample-failure-bug.md) and is only
cited in the written pre-study report, not repeated.

Output root: C:\\Users\\Samira\\Desktop\\Sensitivity analysis results\\BIMP_CAMPAIGN
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bimp_experiments.runner import run_one_experiment

OUTPUT_ROOT = r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CAMPAIGN"
SEED = 100
CASES_LIST = [1000]
N_VALUES = [128, 512, 1024]
DATASETS = ["BPIC_2012", "BPIC_2017"]

if __name__ == "__main__":
    Path(OUTPUT_ROOT).mkdir(parents=True, exist_ok=True)
    total = len(N_VALUES) * len(DATASETS)
    done = 0
    for dataset in DATASETS:
        for n in N_VALUES:
            done += 1
            print(f"\n### [{done}/{total}] dataset={dataset} N={n} seed={SEED} cases={CASES_LIST} ###")
            run_one_experiment(
                experiment_id="E1_sobolN_stability",
                dataset=dataset,
                seed=SEED,
                method="sobol",
                cases_list=CASES_LIST,
                output_root=OUTPUT_ROOT,
                setting_label=f"sobolN{n}",
                n_samples=n,
                calc_second_order=False,
            )
    print("\n\nALL CALIBRATION RUNS COMPLETE.")
