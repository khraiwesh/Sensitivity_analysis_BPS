"""
BIMP N=512 Sobol experiment at cases=1000 (fresh sampling).

Uses the FULL production pipeline (run_simulation_pipeline - same entry point
as the Flask /simulate endpoint), because N=512 requires a brand-new Sobol
design (not reusable from the N=128 study). Same problem/bounds/groups/seed
strategy as the N=128 studies (BIMP_REPTEST_sobol128_2012_BIMP /
BIMP_CASECOUNT_STUDY_sobol128_2012):
  - seed=100
  - calc_second_order=False
  - is_groups=True, all 6 dimension flags True (Gateways, Arrival
    Distribution, Arrival Calendar, Tasks/Resources Distributions, Resource
    Calendars, Resource Numbers)
  - simulator="bimp"
  - Same BPIC_2012_train.bpmn/.json inputs -> same extracted bounds.

ONLY change vs the N=128 study: n_samples=512 (base Sobol sample size) and
cases_list=[1000] only (single case count, per this specific request).
Expected total samples = 512 * (6 groups + 2) = 4096.

No changes to the 1095-day BIMP limit, sampling bounds, arrival
distributions, or case counts beyond what is explicitly requested here.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.simulation_pipeline.run_simulation_pipeline import run_simulation_pipeline

BASE_OUTPUT = r"C:\Users\Samira\Desktop\Sensitivity analysis results"
RUN_FOLDER = str(Path(BASE_OUTPUT) / "BIMP_N512_1000cases_sobol512_2012")

BACKEND_DIR = Path(__file__).parent
BPMN_PATH = str(BACKEND_DIR.parent / "example_sensitivity_analysis_inputs" / "BPIC_2012" / "BPIC_2012_train.bpmn")
JSON_PATH = str(BACKEND_DIR.parent / "example_sensitivity_analysis_inputs" / "BPIC_2012" / "BPIC_2012_train.json")

if __name__ == "__main__":
    print("Starting BIMP N=512 Sobol experiment, cases=[1000]")
    print(f"Run folder: {RUN_FOLDER}")
    print(f"BPMN: {BPMN_PATH}")
    print(f"JSON: {JSON_PATH}")
    print("n_samples=512, seed=100, calc_second_order=False, is_groups=True, "
          "all 6 dims=True, simulator=bimp")
    print("Expected total samples = 512 * 8 = 4096\n")

    result = run_simulation_pipeline(
        bpmn_path=BPMN_PATH,
        json_path=JSON_PATH,
        is_sobol=True,
        is_groups=True,
        is_gateway=True,
        is_arrival_distribution=True,
        is_arrival_calendar=True,
        is_tasks_resources=True,
        is_resource_calendars=True,
        is_resource_numbers=True,
        n_samples=512,
        calc_second_order=False,
        n_trajectories=None,
        num_levels=None,
        replication_runs=1,
        cases_list=[1000],
        simulation_results_folder=RUN_FOLDER,
        seed=100,
        simulator="bimp",
    )

    print("\n\nDONE - N=512, cases=1000 simulated and merged.")
    print("Result:", result)
