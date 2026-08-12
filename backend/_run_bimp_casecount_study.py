"""
BIMP case-count convergence/stability study.

Runs the SAME 1024 Sobol samples (N=128, seed=100, same problem/bounds/groups
as BIMP_REPTEST_sobol128_2012_BIMP - samples copied verbatim, not resampled)
through BIMP at case counts 500, 1000, 1500, 2000, then merges KPI outputs
and writes sa_config.json - using the full production pipeline
(simulate_samples) so results are directly comparable/reusable with
run_sensitivity_analysis().

Output folder: BIMP_CASECOUNT_STUDY_sobol128_2012 (samples/ pre-populated
with copies of the original run's chunk files).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.simulation_pipeline.simulation.simulate_samples import simulate_samples

RUN_FOLDER = r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_CASECOUNT_STUDY_sobol128_2012"
BPMN_PATH = str(Path(__file__).parent.parent / "example_sensitivity_analysis_inputs" / "BPIC_2012" / "BPIC_2012_train.bpmn")

with open(
    r"C:\Users\Samira\Desktop\Sensitivity analysis results\BIMP_REPTEST_sobol128_2012_BIMP\sensitivity_analysis_inputs\sa_config.json",
    "r", encoding="utf-8"
) as f:
    orig_sa_config = json.load(f)

problem = orig_sa_config["problem"]

if __name__ == "__main__":
    print("Starting BIMP case-count convergence study")
    print(f"Run folder: {RUN_FOLDER}")
    print(f"BPMN: {BPMN_PATH}")
    print(f"Cases list: [500, 1000, 1500, 2000]")
    print(f"Problem num_vars: {problem['num_vars']}, seed=100, calc_second_order=False, is_groups=True\n")

    simulate_samples(
        is_sobol=True,
        is_groups=True,
        problem=problem,
        bpmn_path=BPMN_PATH,
        cases_list=[500, 1000, 1500, 2000],
        replication_runs=1,
        simulation_results_folder=RUN_FOLDER,
        samples=None,
        calc_second_order=False,
        num_levels=None,
        seed=100,
        disk_format="parquet",
        simulator="bimp",
    )

    print("\n\nDONE - all case counts simulated and merged.")
