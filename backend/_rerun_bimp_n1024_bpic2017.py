"""
Standalone rerun of ONE calibration run that failed in _bimp_calibration_prestudy.py:
BPIC_2017, N=1024, seed=100, cases=1000 -- 8/8192 samples hit
"BIMP simulation timeout after 5 minutes" (transient, not the 1095-day cap),
which correctly aborted Sobol analysis for all 3 KPIs. Rerunning fresh with the
identical params (same seed -> same deterministic Sobol design matrix) to get
a clean, complete run. Writes into the SAME output folder (overwrites files).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from bimp_experiments.runner import run_one_experiment

OUTPUT_ROOT = r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CAMPAIGN"

if __name__ == "__main__":
    print("### RERUN dataset=BPIC_2017 N=1024 seed=100 cases=[1000] ###")
    run_one_experiment(
        experiment_id="E1_sobolN_stability",
        dataset="BPIC_2017",
        seed=100,
        method="sobol",
        cases_list=[1000],
        output_root=OUTPUT_ROOT,
        setting_label="sobolN1024",
        n_samples=1024,
        calc_second_order=False,
    )
    print("\n\nRERUN COMPLETE.")
