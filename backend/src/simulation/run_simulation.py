from prosimos.simulation_engine import run_simulation as _run_simulation
from src.convert_samples.write_converted_samples import joblib_tqdm
from typing import Dict, Any, Iterable, List
from joblib import Parallel, delayed
from pathlib import Path
import pandas as pd
import numpy as np
import tempfile
import shutil
import json
import time
import glob
import gc
import os


def run_simulation(
    is_sobol: bool,
    problem: Dict[str, Any],
    bpmn_path: str,
    cases_list: list[int],
    mc_runs: int,
    start_iso="2023-01-01T00:00:00+02:00",
    disk_format="parquet",  # or "csv"

):
    """
    Discover sample-chunk JSON files and run Prosimos simulations for all
    TOTAL_CASES values in cases_list, using simulate_all_samples().
    """

    # --- 1) Find chunk JSON files ---
    input_folder = "samples/sobol" if is_sobol else "samples/morris"

    chunk_files = sorted(glob.glob(os.path.join(input_folder, "*.json")))
    if not chunk_files:
        raise FileNotFoundError("❌ No chunk files found in the expected samples folder.")

    print(f"Found {len(chunk_files)} chunks.")
    print("First/last:", chunk_files[0], "…", chunk_files[-1])

    # --- 2) Resolve paths for BPMN + OUT_DIR ---
    output_folder = "simulation_results/sobol" if is_sobol else "simulation_results/morris"

    OUT_DIR = Path(output_folder)
    BPMN_PATH = Path(bpmn_path)

    # --- 3) Clean and recreate OUT_DIR ---
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # --- 4) Check problem dict sanity ---
    try:
        assert isinstance(problem, dict) and "num_vars" in problem and "names" in problem
    except Exception:
        raise RuntimeError(
            "Please define `problem = {'num_vars': D, 'names': names, 'bounds': [[0,1]]*D, 'groups': groups}` before running."
        )

    # --- 5) Run for each TOTAL_CASES ---
    for total_cases in cases_list:
        simulate_all_samples(
            total_cases=total_cases,
            bpmn_path=BPMN_PATH,
            start_iso=start_iso,
            base_out_dir=OUT_DIR,
            problem=problem,
            chunk_files=chunk_files,
            mc_runs=mc_runs,
            disk_format=disk_format,
        )


def simulate_all_samples(
    total_cases: int,
    bpmn_path: str | Path,
    start_iso: str,
    base_out_dir: str | Path,
    problem: Dict[str, Any],
    chunk_files: Iterable[str | Path],
    mc_runs: int,
    disk_format: str = "parquet",
) -> None:
    """
    Run all JSON chunks for a given total_cases and write KPI results.

    Results are written under:
        <base_out_dir>/sim_results_<total_cases>_cases/run_<i>/

    For each run:
      - saves problem.json in the root folder
      - iterates over all chunk_files
      - simulates each sample in the chunk with joblib Parallel
      - writes process/tasks/resources/cases/errors files per chunk
    """
    base_out_dir = Path(base_out_dir)
    chunk_files = [Path(cf) for cf in chunk_files]

    root_dir = base_out_dir / f"sim_results_{total_cases}_cases"
    root_dir.mkdir(parents=True, exist_ok=True)

    # Save / overwrite problem.json
    (root_dir / "problem.json").write_text(
        json.dumps(problem, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    for run_idx in range(1, mc_runs + 1):
        start_time = time.perf_counter()
        results_dir = root_dir / f"run_{run_idx}"
        results_dir.mkdir(parents=True, exist_ok=True)

        total_proc = total_task = total_res = total_case = 0

        for i, chunk_file in enumerate(chunk_files, start=1):
            with open(chunk_file, "r", encoding="utf-8") as f:
                all_samples = json.load(f)

            sample_ids = sorted(all_samples.keys(), key=lambda x: int(x))

            print(
                f"\n▶️ Running chunk {i}/{len(chunk_files)} — "
                f"{chunk_file} ({len(sample_ids)} samples) — "
                f"TOTAL_CASES={total_cases} — RUN={run_idx}"
            )

            # Per-chunk progress bar
            with joblib_tqdm(
                total=len(sample_ids),
                desc=(
                    f"Simulating chunk {i}/{len(chunk_files)} "
                    f"@ {total_cases} cases (run {run_idx})"
                ),
                position=1,
                leave=False,
            ):
                outs = Parallel(
                    n_jobs=-2,
                    backend="loky",
                    prefer="processes",
                    verbose=0,
                )(
                    delayed(simulate_sample)(
                        sample_id=int(sample_id),
                        sample_data=all_samples[sample_id],
                        bpmn_path=bpmn_path,
                        total_cases=total_cases,
                        start_iso=start_iso,
                    )
                    for sample_id in sample_ids
                )

            # ---- aggregate this chunk & write to disk ----
            err_rows = [
                {"sample_id": o["sample_id"], "error": o["error"]}
                for o in outs
                if o["error"]
            ]

            proc_rows = [r for o in outs for r in o["process_rows"]]
            task_rows = [r for o in outs for r in o["task_rows"]]
            res_rows = [r for o in outs for r in o["resource_rows"]]
            case_rows = [r for o in outs for r in o["case_rows"]]

            df_proc = pd.DataFrame(proc_rows)
            df_task = pd.DataFrame(task_rows)
            df_res = pd.DataFrame(res_rows)
            df_case = pd.DataFrame(case_rows)
            df_err = pd.DataFrame(err_rows)

            # write to disk for this run & chunk
            write_dataframe_chunk(df_proc, "process", i, results_dir, disk_format=disk_format)
            write_dataframe_chunk(df_task, "tasks", i, results_dir, disk_format=disk_format)
            write_dataframe_chunk(df_res, "resources", i, results_dir, disk_format=disk_format)
            write_dataframe_chunk(df_case, "cases", i, results_dir, disk_format=disk_format)
            if not df_err.empty:
                write_dataframe_chunk(df_err, "errors", i, results_dir, disk_format=disk_format)

            total_proc += len(df_proc)
            total_task += len(df_task)
            total_res += len(df_res)
            total_case += len(df_case)

            print(f"✅ Finished chunk {i}/{len(chunk_files)} → [{results_dir.name}]")
            print(
                f" process_chunk_{i:05d}.{disk_format}: +{len(df_proc)} rows\n"
                f" Totals so far → process:{total_proc:,} "
                f"tasks:{total_task:,} resources:{total_res:,} cases:{total_case:,}"
            )

            # free memory
            del (
                all_samples,
                outs,
                df_proc,
                df_task,
                df_res,
                df_case,
                df_err,
                proc_rows,
                task_rows,
                res_rows,
                case_rows,
            )
            gc.collect()

        total_time = time.perf_counter() - start_time
        print(
            f"\n⏱ TOTAL_CASES={total_cases} RUN={run_idx} "
            f"finished in {total_time/60:.2f} min ({total_time:.1f} s)"
        )
        print(f"All chunks written to: {results_dir}")

    print(f"\nAll runs complete for TOTAL_CASES={total_cases}. Root: {root_dir}")


# ---- worker: simulate ONE sample and return row lists ----
def simulate_sample(
    sample_id: int,
    sample_data: Dict[str, Any],
    bpmn_path: str | Path,
    total_cases: int,
    start_iso: str,
) -> Dict[str, Any]:
    """
    Simulate one parameter sample with Prosimos and return all KPI rows.

    Returns a dict with keys:
      - 'sample_id'            : int
      - 'process_rows'   : list[dict]
      - 'task_rows'      : list[dict]
      - 'resource_rows'  : list[dict]
      - 'case_rows'      : list[dict]
      - 'error'          : str | None
    """

    tmp_path = None

    try:
        # Write this sample's JSON config to a temp file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tmp:
            json.dump(sample_data, tmp, ensure_ascii=False, indent=2)
            tmp_path = Path(tmp.name)

        res = _run_simulation(
            bpmn_path=str(bpmn_path),
            json_path=str(tmp_path),
            total_cases=total_cases,
            starting_at=start_iso,
            stat_out_path=None,
            log_out_path=None,
        )

        # Basic shape check
        if not (
            isinstance(res, tuple)
            and len(res) == 2
            and isinstance(res[0], (list, tuple))
            and len(res[0]) >= 5
        ):
            raise RuntimeError(
                f"Unexpected return shape from _run_simulation for sample {sample_id}"
            )

        process_kpi, task_kpi, resource_kpi, started, ended = res[0][:5]
        log_info = res[1]

        bpmn_graph = getattr(getattr(log_info, "sim_setup", None), "bpmn_graph", None)
        element_info = getattr(bpmn_graph, "element_info", {}) if bpmn_graph else {}

        # ---------- process-level rows ----------
        proc_rows = [
            {"sample_id": sample_id, "metric": "cycle_time",           **kpi_to_dict(process_kpi.cycle_time)},
            {"sample_id": sample_id, "metric": "processing_time",      **kpi_to_dict(process_kpi.processing_time)},
            {"sample_id": sample_id, "metric": "waiting_time",         **kpi_to_dict(process_kpi.waiting_time)},
            {"sample_id": sample_id, "metric": "idle_cycle_time",      **kpi_to_dict(process_kpi.idle_cycle_time)},
            {"sample_id": sample_id, "metric": "idle_processing_time", **kpi_to_dict(process_kpi.idle_processing_time)},
            {"sample_id": sample_id, "metric": "idle_time",            **kpi_to_dict(process_kpi.idle_time)},
        ]

        # ---------- task-level rows ----------
        task_rows: List[Dict[str, Any]] = []
        for task_id, kmap in task_kpi.items():
            task_name = None
            if element_info and task_id in element_info:
                try:
                    task_name = element_info[task_id].name
                except Exception:
                    task_name = None

            task_rows.append(
                {
                    "sample_id": sample_id,
                    "task_id": task_id,
                    "task_name": task_name,
                    "count": getattr(getattr(kmap, "cycle_time", None), "count", None),

                    "duration_min":   getattr(getattr(kmap, "duration", None), "min", None),
                    "duration_max":   getattr(getattr(kmap, "duration", None), "max", None),
                    "duration_avg":   getattr(getattr(kmap, "duration", None), "avg", None),
                    "duration_total": getattr(getattr(kmap, "duration", None), "total", None),

                    "waiting_min":    getattr(getattr(kmap, "waiting_time", None), "min", None),
                    "waiting_max":    getattr(getattr(kmap, "waiting_time", None), "max", None),
                    "waiting_avg":    getattr(getattr(kmap, "waiting_time", None), "avg", None),
                    "waiting_total":  getattr(getattr(kmap, "waiting_time", None), "total", None),

                    "processing_min":   getattr(getattr(kmap, "processing_time", None), "min", None),
                    "processing_max":   getattr(getattr(kmap, "processing_time", None), "max", None),
                    "processing_avg":   getattr(getattr(kmap, "processing_time", None), "avg", None),
                    "processing_total": getattr(getattr(kmap, "processing_time", None), "total", None),

                    "cycle_min":      getattr(getattr(kmap, "cycle_time", None), "min", None),
                    "cycle_max":      getattr(getattr(kmap, "cycle_time", None), "max", None),
                    "cycle_avg":      getattr(getattr(kmap, "cycle_time", None), "avg", None),
                    "cycle_total":    getattr(getattr(kmap, "cycle_time", None), "total", None),

                    "idle_min":       getattr(getattr(kmap, "idle_time", None), "min", None),
                    "idle_max":       getattr(getattr(kmap, "idle_time", None), "max", None),
                    "idle_avg":       getattr(getattr(kmap, "idle_time", None), "avg", None),
                    "idle_total":     getattr(getattr(kmap, "idle_time", None), "total", None),

                    "idle_cycle_min":    getattr(getattr(kmap, "idle_cycle_time", None), "min", None),
                    "idle_cycle_max":    getattr(getattr(kmap, "idle_cycle_time", None), "max", None),
                    "idle_cycle_avg":    getattr(getattr(kmap, "idle_cycle_time", None), "avg", None),
                    "idle_cycle_total":  getattr(getattr(kmap, "idle_cycle_time", None), "total", None),

                    "idle_proc_min":     getattr(getattr(kmap, "idle_processing_time", None), "min", None),
                    "idle_proc_max":     getattr(getattr(kmap, "idle_processing_time", None), "max", None),
                    "idle_proc_avg":     getattr(getattr(kmap, "idle_processing_time", None), "avg", None),
                    "idle_proc_total":   getattr(getattr(kmap, "idle_processing_time", None), "total", None),

                    "cost_min":       getattr(getattr(kmap, "cost", None), "min", None),
                    "cost_max":       getattr(getattr(kmap, "cost", None), "max", None),
                    "cost_avg":       getattr(getattr(kmap, "cost", None), "avg", None),
                    "cost_total":     getattr(getattr(kmap, "cost", None), "total", None),
                }
            )

        # ---------- resource-level rows ----------
        resource_rows: List[Dict[str, Any]] = []
        for rid, rinfo in resource_kpi.items():
            resource_rows.append(
                {
                    "sample_id": sample_id,
                    "resource_id": rid,
                    "resource_name": getattr(
                        getattr(rinfo, "r_profile", None), "resource_name", None
                    ),
                    "tasks_allocated": getattr(rinfo, "task_allocated", None),
                    "worked_time_s": getattr(rinfo, "worked_time", None),
                    "available_time_s": getattr(rinfo, "available_time", None),
                    "utilization": getattr(rinfo, "utilization", None),
                }
            )

        # ---------- case rows ----------
        case_rows: List[Dict[str, Any]] = []
        for tr in getattr(log_info, "trace_list", []):
            try:
                dur_s = (tr.completed_at - tr.started_at).total_seconds()
            except Exception:
                dur_s = None
            case_rows.append(
                {
                    "sample_id": sample_id,
                    "case_id": getattr(tr, "p_case", None),
                    "started_at": getattr(tr, "started_at", None),
                    "completed_at": getattr(tr, "completed_at", None),
                    "cycle_time_s": dur_s,
                }
            )

        return {
            "sample_id": sample_id,
            "process_rows": proc_rows,
            "task_rows": task_rows,
            "resource_rows": resource_rows,
            "case_rows": case_rows,
            "error": None,
        }

    except Exception as e:
        return {
            "sample_id": sample_id,
            "process_rows": [],
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": str(e),
        }
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def write_dataframe_chunk(
    simulated_chunk: pd.DataFrame,
    metric_type: str,
    chunk_idx: int,
    results_dir: Path,
    disk_format: str,
) -> Path:
    """
    Write a DataFrame chunk to disk as parquet or CSV, depending on DISK_FORMAT
    or the optional disk_format override.

    Parameters
    ----------
    simulated_chunk : pd.DataFrame
        The DataFrame to write.
    metric_type : str
        e.g. "process", "tasks", "cases", "resources"
    chunk_idx : int
        Chunk index used for numbering the output file.
    results_dir : Path
        Output directory where the file will be written.
    disk_format : {"parquet", "csv"}, optional

    Returns
    -------
    Path
        Full path to the written file.

    Raises
    ------
    RuntimeError
        If writing parquet fails because pyarrow/fastparquet is not available.
    """

    ext = "parquet" if disk_format == "parquet" else "csv"
    out = results_dir / f"{metric_type}_chunk_{chunk_idx:05d}.{ext}"

    if simulated_chunk.empty:
        # Still write an empty file so schemas stay consistent
        if disk_format == "parquet":
            try:
                simulated_chunk.to_parquet(out, index=False)
            except Exception as e:
                raise RuntimeError(
                    f"Parquet write failed for {metric_type} (install pyarrow or use CSV): {e}"
                )
        else:
            simulated_chunk.to_csv(out, index=False)
        return out

    # Non-empty simulated_chunk
    if disk_format == "parquet":
        try:
            simulated_chunk.to_parquet(out, index=False)
        except Exception as e:
            raise RuntimeError(
                f"Parquet write failed for {metric_type} (install pyarrow or use CSV): {e}"
            )
    else:
        simulated_chunk.to_csv(out, index=False)

    return None


def kpi_to_dict(kpi) -> dict:
    """
    Convert a KPI-like object into a plain dictionary containing:
    'min', 'max', 'avg', 'total', 'count'.

    The function uses getattr() so missing attributes return None
    instead of raising an error.

    Parameters
    ----------
    kpi : object
        Any object that may have attributes: min, max, avg, total, count.

    Returns
    -------
    dict
        Dictionary with KPI values or None for missing attributes.
    """
    return {
        "min": getattr(kpi, "min", None),
        "max": getattr(kpi, "max", None),
        "avg": getattr(kpi, "avg", None),
        "total": getattr(kpi, "total", None),
        "count": getattr(kpi, "count", None),
    }

