"""
Reusable driver for running ONE BIMP sensitivity-analysis experiment end-to-end
(sampling -> BIMP simulation -> Sobol/Morris analysis) without going through the
Flask API, calling the exact same internal functions app.py's /simulate endpoint
uses (run_simulation_pipeline + run_sensitivity_analysis) so results are fully
consistent with the rest of the project.

Every run writes an `experiment_meta.json` in its own output folder recording the
labels needed later by aggregate_excel.py (experiment id, dataset, seed, method,
setting, cases). This is the only project-specific bookkeeping added; the actual
sampling/simulation/analysis logic is untouched.
"""
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.simulation_pipeline.run_simulation_pipeline import run_simulation_pipeline
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis

KPIS = ["cycle_time", "processing_time", "waiting_time"]
STAT_TYPE = "avg"

BACKEND_DIR = Path(__file__).parent.parent
INPUTS_DIR = BACKEND_DIR.parent / "example_sensitivity_analysis_inputs"

DATASET_PATHS = {
    "BPIC_2012": {
        "bpmn": str(INPUTS_DIR / "BPIC_2012" / "BPIC_2012_train.bpmn"),
        "json": str(INPUTS_DIR / "BPIC_2012" / "BPIC_2012_train.json"),
    },
    "BPIC_2017": {
        "bpmn": str(INPUTS_DIR / "BPIC_2017" / "BPIC_2017_train.bpmn"),
        "json": str(INPUTS_DIR / "BPIC_2017" / "BPIC_2017_train.json"),
    },
}

# Full 6-group between-groups design (Gateways, Tasks & Resources Distributions,
# Arrival Calendar, Resource Calendars, Arrival Distribution, Resource Numbers).
DEFAULT_DIM_FLAGS = {
    "is_gateway": True,
    "is_arrival_distribution": True,
    "is_arrival_calendar": True,
    "is_tasks_resources": True,
    "is_resource_calendars": True,
    "is_resource_numbers": True,
}


def run_one_experiment(
    *,
    experiment_id: str,
    dataset: str,
    seed: int,
    method: str,  # "sobol" or "morris"
    cases_list: list[int],
    output_root: str,
    setting_label: str,
    n_samples: Optional[int] = None,
    calc_second_order: bool = False,
    n_trajectories: Optional[int] = None,
    num_levels: Optional[int] = 6,
    is_groups: bool = True,
    dim_flags: Optional[dict] = None,
    replication_runs: int = 1,
) -> dict:
    """
    Run one BIMP experiment (sampling + simulation + SA for all 3 KPIs, avg stat)
    and return/record a metadata dict describing it.

    Parameters mirror run_simulation_pipeline's; `experiment_id`/`setting_label`
    are free-form labels used only for folder naming and later Excel aggregation
    (e.g. experiment_id="E1_sobolN_stability", setting_label="sobolN1024").
    """
    if dataset not in DATASET_PATHS:
        raise ValueError(f"Unknown dataset {dataset!r}; expected one of {list(DATASET_PATHS)}")
    if method not in ("sobol", "morris"):
        raise ValueError(f"method must be 'sobol' or 'morris', got {method!r}")

    flags = dict(DEFAULT_DIM_FLAGS)
    if dim_flags:
        flags.update(dim_flags)

    cases_tag = "-".join(str(c) for c in cases_list)
    folder_name = (
        f"{experiment_id}__{dataset}__seed{seed}__{setting_label}__cases{cases_tag}_BIMP"
    )
    run_folder = str(Path(output_root) / folder_name)

    print(f"\n{'=' * 100}\n[RUN] {folder_name}\n{'=' * 100}")

    run_simulation_pipeline(
        bpmn_path=DATASET_PATHS[dataset]["bpmn"],
        json_path=DATASET_PATHS[dataset]["json"],
        is_sobol=(method == "sobol"),
        is_groups=is_groups,
        n_samples=n_samples,
        calc_second_order=calc_second_order,
        n_trajectories=n_trajectories,
        num_levels=num_levels,
        seed=seed,
        replication_runs=replication_runs,
        cases_list=cases_list,
        simulation_results_folder=run_folder,
        simulator="bimp",
        **flags,
    )

    # Load sa_config.json + process_kpis (same logic as app.py's /simulate endpoint)
    sa_config_path = Path(run_folder) / "sensitivity_analysis_inputs" / "sa_config.json"
    with open(sa_config_path, "r", encoding="utf-8") as f:
        sa_config = json.load(f)

    import pandas as pd

    kpi_dir = Path(run_folder) / "sensitivity_analysis_inputs"
    parquet_files = sorted(kpi_dir.glob("**/process_kpis_*.parquet"))
    if not parquet_files:
        raise RuntimeError(f"No process_kpis_*.parquet found under {kpi_dir}")

    dfs = []
    for pfile in parquet_files:
        df = pd.read_parquet(pfile)
        import re
        m = re.search(r"process_kpis_(\d+)_cases", pfile.stem)
        df["num_cases"] = int(m.group(1))
        dfs.append(df)
    process_kpis = pd.concat(dfs, ignore_index=True)

    kpi_errors = []
    for kpi in KPIS:
        try:
            run_sensitivity_analysis(
                kpi=kpi,
                stat_type=STAT_TYPE,
                process_kpis=process_kpis,
                sa_config=sa_config,
                output_folder=Path(run_folder) / f"sensitivity_analysis_{kpi}_{STAT_TYPE}",
            )
        except Exception as e:  # noqa: BLE001 - recorded, not swallowed silently
            kpi_errors.append({"kpi": kpi, "error": str(e)})
            print(f"[WARN] SA failed for kpi={kpi}: {e}")

    meta = {
        "experiment_id": experiment_id,
        "dataset": dataset,
        "seed": seed,
        "method": method,
        "setting_label": setting_label,
        "n_samples": n_samples,
        "n_trajectories": n_trajectories,
        "num_levels": num_levels,
        "calc_second_order": calc_second_order,
        "cases_list": cases_list,
        "is_groups": is_groups,
        "dim_flags": flags,
        "run_folder": run_folder,
        "kpi_errors": kpi_errors,
    }
    with open(Path(run_folder) / "experiment_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"[DONE] {folder_name}  (kpi_errors={len(kpi_errors)})")
    return meta
