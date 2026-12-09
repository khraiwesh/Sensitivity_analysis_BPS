from src.simulation_pipeline.convert_samples.write_converted_samples import joblib_tqdm
from src.simulation_pipeline.simulation.base_simulator import BaseSimulator
from src.simulation_pipeline.simulation.prosimos_simulator import ProsimosSimulator
from src.simulation_pipeline.simulation.recovery_records import digest, execute_or_reuse, atomic_json, sample_identity
from typing import Dict, Any, Iterable, List
from joblib import Parallel, delayed
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import pandas as pd
import numpy as np
import tempfile
import shutil
import json
import time
import glob
import gc
import os
import re


def simulate_samples(
    is_sobol: bool,
    is_groups: bool,
    problem: Dict[str, Any],
    bpmn_path: str,
    cases_list: list[int],
    replication_runs: int,
    simulation_results_folder: str,
    samples: np.ndarray | None = None,
    calc_second_order: bool | None = None,
    num_levels: int | None = None,
    seed: int | None = None,
    simulation_seed: int | None = None,
    start_iso="2023-01-01T00:00:00+02:00",
    disk_format="parquet",  # or "csv"
    simulator: str = "prosimos",  # "prosimos", "scylla", or "bimp"
    resume_completed_chunks: bool = False,
    completion_diagnostics: bool = False,
    n_jobs: int = 1,
    recovery_context: Dict[str, Any] | None = None,

):
    """
    Run Prosimos simulations for all sampled JSON chunks and prepare
    inputs for sensitivity analysis.

    The function:
      1. Discovers all sample chunk JSON files under
         `<simulation_results_folder>/samples/`.
      2. For each value in `cases_list`, simulates every sample (with
         `replication_runs` replication runs) and stores raw KPIs under
         `simulation_results/`.
      3. Merges per-run KPI chunks and computes averaged KPIs using
         `merge_parquet_chunks`.
      4. Builds and saves `sa_config.json` with the information needed
         for Sobol or Morris sensitivity analysis.

    Parameters
    ----------
    is_sobol : bool
        If True, configure SA for Sobol (global) analysis; otherwise
        for Morris (local) analysis.
    is_groups : bool
        If True, configure visualization for between groups; otherwise
        for within group.
    problem : dict
        SALib-style problem definition with at least "num_vars" and "names".
    bpmn_path : str
        Path to the BPMN model used in simulations.
    cases_list : list[int]
        List of total case counts to simulate (e.g. [100, 500, 1000]).
    replication_runs : int
        Number of replication runs per `total_cases`.
    simulation_results_folder : str
        Root folder where samples, simulation outputs and SA inputs live.
    samples : numpy.ndarray or None, optional
        Design matrix used for Morris analysis (stored in `sa_config.json`
        when `is_sobol` is False).
    calc_second_order : bool | None, optional
        Whether second-order Sobol indices are computed (stored only when
        `is_sobol` is True).
    num_levels : int | None, optional
        Number of levels in Morris design (stored only when `is_sobol` is False).
    seed : int | None, optional
        Random seed used during sampling (stored in SA config for Morris).
    simulation_seed : int or None, optional
        Root seed for simulator randomness. Replication ``i`` uses
        ``simulation_seed + i - 1`` across every configuration in that run.
    start_iso : str, optional
        ISO timestamp from which simulations start case arrivals.
    disk_format : str, optional
        File format for KPI chunks, "parquet" (default) or "csv".
    simulator : str, optional
        Must be "prosimos".
    n_jobs : int, optional
        Positive maximum number of simulation workers.

    Returns
    -------
    None
        Results and SA configuration are written to disk under
        `simulation_results_folder`.
    """

    if simulator.lower() != "prosimos":
        raise ValueError(
            "This standalone Configuration G package supports Prosimos 2.0.6 only."
        )
    if resume_completed_chunks and completion_diagnostics:
        raise ValueError("Completion diagnostics cannot yet be combined with checkpoint resume.")
    if isinstance(n_jobs, bool) or not isinstance(n_jobs, int) or n_jobs < 1:
        raise ValueError("n_jobs must be a positive integer.")
    sim = ProsimosSimulator()
    
    print(f"Using simulator: {sim.name}\n")

    # --- 1) Find chunk JSON files ---
    input_folder = os.path.join(simulation_results_folder, "samples")

    chunk_files = sorted(glob.glob(os.path.join(input_folder, "*.json")))
    if not chunk_files:
        raise FileNotFoundError("[ERROR] No chunk files found in the expected samples folder.")

    print(f"Found {len(chunk_files)} chunks.\n")
    print("First/last:", chunk_files[0], "...", chunk_files[-1], "\n")

    # --- 1b) Determine the total number of intended samples from chunk filenames ---
    # Chunk files are named "samples_{sobol|morris}_<lo>_<hi>.json" where <lo>/<hi>
    # are the *global* 0-based sample indices contained in that chunk. The overall
    # intended sample count is therefore (max hi across all chunks) + 1. This is
    # recorded independently of what actually completed, so the sensitivity-analysis
    # step can later detect missing samples instead of silently producing null results.
    chunk_range_pattern = re.compile(r"_(\d+)_(\d+)\.json$")
    max_hi = -1
    for cf in chunk_files:
        m = chunk_range_pattern.search(os.path.basename(cf))
        if not m:
            raise RuntimeError(f"Could not parse sample index range from chunk filename: {cf}")
        hi = int(m.group(2))
        if hi > max_hi:
            max_hi = hi
    expected_total_samples = max_hi + 1
    print(f"Expected total intended samples (from chunk filenames): {expected_total_samples}\n")

    # --- 2) Resolve paths for BPMN + OUT_DIR ---
    output_folder = os.path.join(simulation_results_folder, "simulation_results")
    os.makedirs(output_folder, exist_ok=True)

    OUT_DIR = Path(output_folder)
    BPMN_PATH = Path(bpmn_path)

    # --- 3) Check problem dict sanity ---
    try:
        assert isinstance(problem, dict) and "num_vars" in problem and "names" in problem
    except Exception:
        raise RuntimeError(
            "Please define `problem = {'num_vars': D, 'names': names, 'bounds': [[0,1]]*D, 'groups': groups}` before running."
        )

    # --- 4) Run for each TOTAL_CASES ---
    for total_cases in cases_list:
        simulate_all_samples(
            total_cases=total_cases,
            bpmn_path=BPMN_PATH,
            start_iso=start_iso,
            base_out_dir=OUT_DIR,
            problem=problem,
            chunk_files=chunk_files,
            replication_runs=replication_runs,
            disk_format=disk_format,
            simulator=sim,
            simulation_seed=simulation_seed,
            resume_completed_chunks=resume_completed_chunks,
            completion_diagnostics=completion_diagnostics,
            n_jobs=n_jobs,
            recovery_context=recovery_context,
        )

    # --- 5) Merge and average out KPIs to single files and save to sensitivity analysis folder ---
    sensitivity_analyis_input_folder = os.path.join(simulation_results_folder, "sensitivity_analysis_inputs")
    os.makedirs(sensitivity_analyis_input_folder, exist_ok=True)

    SA_INPUT_DIR = Path(sensitivity_analyis_input_folder)

    merge_parquet_chunks(is_sobol, cases_list, read_dir=OUT_DIR, write_dir=SA_INPUT_DIR)

    # --- 6) Create and save sensitivity-analysis config dictionary ---
    # Rule: If is_sobol -> samples, num_levels, seed, conf_level = None
    #       If not sobol -> calc_second_order = None

    def _make_json_safe(x):
        """Convert numpy arrays, numpy ints, etc. into JSON serializable objects."""
        if isinstance(x, np.ndarray):
            return x.tolist()
        if isinstance(x, (np.integer, np.floating)):
            return float(x) if isinstance(x, np.floating) else int(x)
        if isinstance(x, dict):
            return {k: _make_json_safe(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [_make_json_safe(v) for v in x]
        return x

    if is_sobol:
        sa_config = {
            "is_sobol": is_sobol,
            "is_groups": is_groups,
            "cases_list": cases_list,
            "problem": problem,
            "calc_second_order": calc_second_order,
            "samples": None,
            "num_levels": None,
            "seed": seed,
            "simulation_seed": simulation_seed,
            "conf_level": None,
            "expected_total_samples": expected_total_samples,
        }
    else:
        sa_config = {
            "is_sobol": is_sobol,
            "is_groups": is_groups,
            "cases_list": cases_list,
            "problem": problem,
            "calc_second_order": None,
            "samples": _make_json_safe(samples),
            "num_levels": num_levels,
            "seed": seed,
            "simulation_seed": simulation_seed,
            "conf_level": 0.95,
            "expected_total_samples": expected_total_samples,
        }

    # Save dictionary
    sa_config_path = SA_INPUT_DIR / "sa_config.json"
    with open(sa_config_path, "w") as f:
        json.dump(sa_config, f, indent=2)

    print(f"SA configuration saved to: {sa_config_path}\n")


def simulate_all_samples(
    total_cases: int,
    bpmn_path: str | Path,
    start_iso: str,
    base_out_dir: str | Path,
    problem: Dict[str, Any],
    chunk_files: Iterable[str | Path],
    replication_runs: int,
    disk_format: str = "parquet",
    simulator: BaseSimulator = None,
    simulation_seed: int | None = None,
    resume_completed_chunks: bool = False,
    completion_diagnostics: bool = False,
    n_jobs: int = 1,
    recovery_context: Dict[str, Any] | None = None,
) -> None:
    """
    Simulate all sample-chunk JSON files for a given case volume and
    store detailed KPIs per run.

    For each `total_cases` value this function:
      - Creates a folder `sim_results_<total_cases>_cases` under `base_out_dir`.
      - Saves the SA `problem` definition as problem.json.
      - Repeats simulations `replication_runs` times (run_1, run_2, ...).
      - For each run, iterates over all chunk JSON files, simulating every
        sample in parallel via `simulate_sample`.
      - Writes per-chunk KPI tables (process, tasks, resources, cases, errors)
        in the selected `disk_format`.

    Parameters
    ----------
    total_cases : int
        Number of cases to simulate in each run.
    bpmn_path : str | Path
        Path to the BPMN model.
    start_iso : str
        ISO timestamp for the start of the simulation.
    base_out_dir : str | Path
        Root folder where per-case simulation result folders are created.
    problem : dict
        SA problem dictionary, stored for traceability in each case folder.
    chunk_files : Iterable[str | Path]
        List of sample JSON chunk files produced by the sampling step.
    replication_runs : int
        Number of replication runs (run_1, run_2, ...).
    simulation_seed : int or None, optional
        Root seed used to derive one common random-number seed per replication.
    disk_format : str, optional
        Output format for KPI chunks, "parquet" (default) or "csv".
    simulator : BaseSimulator, optional
        Simulator instance to use. If None, defaults to Prosimos.
    n_jobs : int, optional
        Positive maximum number of simulation workers.

    Returns
    -------
    None
        All outputs are written under `<base_out_dir>/sim_results_<total_cases>_cases/`.
    """
    base_out_dir = Path(base_out_dir)
    if recovery_context is not None and resume_completed_chunks:
        raise ValueError("Individual recovery cannot be combined with chunk checkpoints.")
    chunk_files = [Path(cf) for cf in chunk_files]
    if isinstance(n_jobs, bool) or not isinstance(n_jobs, int) or n_jobs < 1:
        raise ValueError("n_jobs must be a positive integer.")
    if (
        isinstance(replication_runs, bool)
        or not isinstance(replication_runs, int)
        or replication_runs < 1
    ):
        raise ValueError("replication_runs must be a positive integer.")
    if simulation_seed is not None and (
        isinstance(simulation_seed, bool)
        or not isinstance(simulation_seed, int)
        or simulation_seed < 0
        or simulation_seed + replication_runs - 1 > 2**32 - 1
    ):
        raise ValueError(
            "simulation_seed must be a nonnegative integer that leaves room "
            "for all replication seeds within NumPy's uint32 range."
        )

    root_dir = base_out_dir / f"sim_results_{total_cases}_cases"
    root_dir.mkdir(parents=True, exist_ok=True)
    recovery_counts = {"scheduled": 0, "reused": 0, "executed": 0, "failed": 0,
                       "invalidated": 0, "invalidation_reasons": []}
    bpmn_digest = (
        hashlib.sha256(Path(bpmn_path).read_bytes()).hexdigest()
        if resume_completed_chunks
        else None
    )

    # Save / overwrite problem.json
    (root_dir / "problem.json").write_text(
        json.dumps(problem, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    for run_idx in range(1, replication_runs + 1):
        replication_seed = (
            simulation_seed + run_idx - 1
            if simulation_seed is not None
            else None
        )
        start_time = time.perf_counter()
        results_dir = root_dir / f"run_{run_idx}"
        results_dir.mkdir(parents=True, exist_ok=True)

        total_proc = total_task = total_res = total_case = 0

        for i, chunk_file in enumerate(chunk_files, start=1):
            with open(chunk_file, "r", encoding="utf-8") as f:
                all_samples = json.load(f)

            sample_ids = sorted(all_samples.keys(), key=lambda x: int(x))
            checkpoint_path = results_dir / f"checkpoint_chunk_{i:05d}.json"
            chunk_digest = hashlib.sha256(chunk_file.read_bytes()).hexdigest()
            checkpoint_data = {
                "sample_ids": [int(sample_id) for sample_id in sample_ids],
                "chunk_sha256": chunk_digest,
                "total_cases": int(total_cases),
                "simulation_seed": replication_seed,
                "simulator": getattr(simulator, "name", None),
                "bpmn_sha256": bpmn_digest,
                "starting_at": start_iso,
            }

            if resume_completed_chunks and checkpoint_path.exists():
                persisted_checkpoint = json.loads(
                    checkpoint_path.read_text(encoding="utf-8")
                )
                if persisted_checkpoint != checkpoint_data:
                    raise RuntimeError(
                        f"Checkpoint {checkpoint_path} does not match the current "
                        "sample chunk, case count, replication seed, or simulator."
                    )
                process_path = results_dir / (
                    f"process_chunk_{i:05d}."
                    f"{'parquet' if disk_format == 'parquet' else 'csv'}"
                )
                if not _process_chunk_is_complete(
                    process_path, sample_ids, disk_format
                ):
                    raise RuntimeError(
                        f"Checkpoint {checkpoint_path} exists but its process "
                        "results are missing or incomplete."
                    )
                print(
                    f"[RESUME] Skipping completed chunk {i}/{len(chunk_files)} "
                    f"for run {run_idx}."
                )
                continue

            print(
                f"[CHUNK {i}/{len(chunk_files)}] "
                f"{chunk_file} ({len(sample_ids)} samples) "
                f"TOTAL_CASES={total_cases} RUN={run_idx}"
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
                    n_jobs=n_jobs,
                    backend="loky",
                    prefer="processes",
                    verbose=0,
                )(
                    delayed(_recoverable_sample if recovery_context is not None else simulate_sample)(
                        sample_id=int(sample_id),
                        sample_data=all_samples[sample_id],
                        bpmn_path=bpmn_path,
                        total_cases=total_cases,
                        start_iso=start_iso,
                        simulator=simulator,
                        simulation_seed=replication_seed,
                        capture_completion_summary=completion_diagnostics,
                        **({"recovery_context": recovery_context, "replication": run_idx}
                           if recovery_context is not None else {}),
                    )
                    for sample_id in sample_ids
                )

            # ---- aggregate this chunk & write to disk ----
            if recovery_context is not None:
                for out in outs:
                    recovery_counts["scheduled"] += 1
                    recovery_counts[out["recovery_status"]] += 1
                    if out.get("recovery_invalidated"):
                        recovery_counts["invalidated"] += 1
                        recovery_counts["invalidation_reasons"].append({
                            "sample_id": out["sample_id"], "replication": run_idx,
                            "reason": out["recovery_invalidated"],
                        })
                atomic_json(root_dir / "recovery_summary.json", recovery_counts)
            err_rows = [
                {
                    "sample_id": o["sample_id"],
                    "error": o["error"],
                    "traceback": o.get("traceback"),
                }
                for o in outs
                if o["error"]
            ]
            if completion_diagnostics:
                summaries = []
                for out in outs:
                    summary = out.get("completion_summary")
                    if not out["error"] and summary is None:
                        raise RuntimeError(f"Missing completion diagnostics for sample {out['sample_id']}")
                    if summary is not None:
                        summaries.append({"sample_id": out["sample_id"],
                                          "replication": run_idx,
                                          "simulation_seed": replication_seed,
                                          **summary})
                path = results_dir / f"completion_chunk_{i:05d}.json"
                temporary = path.with_suffix(".json.tmp")
                temporary.write_text(json.dumps(summaries, indent=2, allow_nan=False), encoding="utf-8")
                temporary.replace(path)

            # Log simulation errors
            if err_rows:
                print(f"[WARNING] SIMULATION ERRORS in chunk {i}: {len(err_rows)} failed simulations")
                for err in err_rows[:3]:  # Print first 3 errors
                    print(f"  Sample {err['sample_id']}: {err['error'][:200]}")
                failures_path = results_dir / "simulation_failures.jsonl"
                with failures_path.open("a", encoding="utf-8") as failures_file:
                    for err in err_rows:
                        failures_file.write(
                            json.dumps(
                                {
                                    "timestamp_utc": datetime.now(
                                        timezone.utc
                                    ).isoformat(),
                                    "sample_id": int(err["sample_id"]),
                                    "total_cases": int(total_cases),
                                    "replication": int(run_idx),
                                    "simulation_seed": replication_seed,
                                    "chunk": int(i),
                                    "error": err["error"],
                                    "traceback": err["traceback"],
                                    "warnings": next(
                                        (o.get("simulation_warnings", []) for o in outs
                                         if o["sample_id"] == err["sample_id"]), []
                                    ),
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )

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
            # Commenting out tasks, resources, cases to reduce disk usage
            # write_dataframe_chunk(df_task, "tasks", i, results_dir, disk_format=disk_format)
            # write_dataframe_chunk(df_res, "resources", i, results_dir, disk_format=disk_format)
            # write_dataframe_chunk(df_case, "cases", i, results_dir, disk_format=disk_format)
            # Errors are always persisted so failed samples are diagnosable after the run.
            if not df_err.empty:
                write_dataframe_chunk(df_err, "errors", i, results_dir, disk_format=disk_format)
            else:
                stale_error_path = results_dir / (
                    f"errors_chunk_{i:05d}."
                    f"{'parquet' if disk_format == 'parquet' else 'csv'}"
                )
                if stale_error_path.exists():
                    stale_error_path.unlink()

            if resume_completed_chunks and not err_rows:
                checkpoint_tmp = checkpoint_path.with_suffix(".json.tmp")
                checkpoint_tmp.write_text(
                    json.dumps(checkpoint_data, indent=2),
                    encoding="utf-8",
                )
                checkpoint_tmp.replace(checkpoint_path)

            total_proc += len(df_proc)
            total_task += len(df_task)
            total_res += len(df_res)
            total_case += len(df_case)

            print(f"[OK] Finished chunk {i}/{len(chunk_files)} [{results_dir.name}]")
            print(
                f" process_chunk_{i:05d}.{disk_format}: +{len(df_proc)} rows\n"
                f" Totals so far -> process:{total_proc:,} "
                f"tasks:{total_task:,} resources:{total_res:,} cases:{total_case:,}\n"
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
        runtime_path = results_dir / "runtime_attempts.jsonl"
        with runtime_path.open("a", encoding="utf-8") as runtime_file:
            runtime_file.write(
                json.dumps(
                    {
                        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                        "replication": int(run_idx),
                        "simulation_seed": replication_seed,
                        "total_cases": int(total_cases),
                        "elapsed_seconds": total_time,
                        "resume_completed_chunks": bool(resume_completed_chunks),
                    }
                )
                + "\n"
            )
        print(
            f"[TIME] TOTAL_CASES={total_cases} RUN={run_idx} "
            f"finished in {total_time/60:.2f} min ({total_time:.1f} s)\n"
        )
        print(f"All chunks written to: {results_dir}\n")

    print(f"All runs complete for TOTAL_CASES={total_cases}. Root: {root_dir}\n")


def _recoverable_sample(*, recovery_context, replication, **kwargs):
    sample_id = kwargs["sample_id"]
    event_dir = recovery_context.get("events_directory")
    try:
        config_hash = digest(kwargs["sample_data"])
        if recovery_context["samples"].get(str(sample_id)) != config_hash:
            raise ValueError(f"Generated configuration differs from preflight for sample {sample_id}")
        identity = sample_identity(recovery_context, sample_id, config_hash, replication,
                                   kwargs["simulation_seed"], kwargs["total_cases"],
                                   kwargs["start_iso"], kwargs["capture_completion_summary"])
        path = Path(recovery_context["directory"]) / f"replication_{replication}" / f"sample_{sample_id}.json"
        models = recovery_context["identity"]["models"]

        def verify_models():
            for kind in ("bpmn", "json"):
                model_path = Path(models[kind])
                actual = hashlib.sha256(model_path.read_bytes()).hexdigest()
                if actual != models[f"{kind}_sha256"]:
                    raise ValueError(f"{kind} model changed during recoverable execution")
            if Path(kwargs["bpmn_path"]).resolve() != Path(models["bpmn"]).resolve():
                raise ValueError("Simulation BPMN differs from the verified model")

        def execute():
            result = simulate_sample(**kwargs)
            verify_models()
            return result

        verify_models()
        result, status, invalidated = execute_or_reuse(path, identity, execute)
    except (ValueError, TypeError, RuntimeError, OSError) as error:
        if event_dir is not None:
            atomic_json(Path(event_dir) / f"r{replication}_s{sample_id}.json",
                        {"sample_id": sample_id, "replication": replication,
                         "status": "failed", "error": str(error), "invalidated": None})
        raise
    if event_dir is not None:
        atomic_json(Path(event_dir) / f"r{replication}_s{sample_id}.json",
                    {"sample_id": sample_id, "replication": replication,
                     "status": status, "invalidated": invalidated,
                     "error": result.get("error")})
    return {**result, "recovery_status": status, "recovery_invalidated": invalidated}


def _process_chunk_is_complete(
    process_path: Path,
    sample_ids: list[str],
    disk_format: str,
) -> bool:
    if not process_path.exists():
        return False
    process_rows = (
        pd.read_parquet(process_path)
        if disk_format == "parquet"
        else pd.read_csv(process_path)
    )
    required_metrics = {
        "cycle_time",
        "processing_time",
        "waiting_time",
        "idle_cycle_time",
        "idle_processing_time",
        "idle_time",
    }
    if not {"sample_id", "metric"}.issubset(process_rows.columns):
        return False
    try:
        process_rows["sample_id"] = pd.to_numeric(
            process_rows["sample_id"], errors="raise"
        ).astype(int)
    except (TypeError, ValueError):
        return False
    expected_ids = {int(sample_id) for sample_id in sample_ids}
    if set(process_rows["sample_id"]) != expected_ids:
        return False
    if process_rows.duplicated(["sample_id", "metric"]).any():
        return False
    metrics_by_sample = process_rows.groupby("sample_id")["metric"].agg(set)
    return all(metrics_by_sample.get(sample_id, set()) == required_metrics for sample_id in expected_ids)


# ---- worker: simulate ONE sample and return row lists ----
def simulate_sample(
    sample_id: int,
    sample_data: Dict[str, Any],
    bpmn_path: str | Path,
    total_cases: int,
    start_iso: str,
    simulator: BaseSimulator = None,
    simulation_seed: int | None = None,
    diagnostics_dir: str | Path | None = None,
    configuration_sha256: str | None = None,
    capture_completion_summary: bool = False,
) -> Dict[str, Any]:
    """
    Simulate a single sampled configuration and return all collected KPI rows.

    The function writes `sample_data` to a temporary JSON file, runs
    the simulator, then reshapes the resulting KPIs into row lists
    for process, tasks, resources and cases. Any exception is caught and
    returned via the "error" field.

    Parameters
    ----------
    sample_id : int
        Index of the sample in the design matrix.
    sample_data : dict
        Simulation configuration JSON for this sample.
    bpmn_path : str | Path
        Path to the BPMN model.
    total_cases : int
        Number of cases to simulate.
    start_iso : str
        ISO timestamp at which the simulation starts.
    simulator : BaseSimulator, optional
        Simulator instance to use. If None, defaults to Prosimos.

    Returns
    -------
    dict
        {
            "sample_id": int,
            "process_rows": list[dict],
            "task_rows": list[dict],
            "resource_rows": list[dict],
            "case_rows": list[dict],
            "error": str | None
        }
        If an error occurs, all row lists are empty and "error"
        contains the exception message.
    """

    # Default to Prosimos if no simulator provided
    if simulator is None:
        simulator = ProsimosSimulator()

    tmp_path = None

    try:
        # Write this sample's JSON config to a temp file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tmp:
            json.dump(sample_data, tmp, ensure_ascii=False, indent=2)
            tmp_path = Path(tmp.name)

        # Run simulation using the provided simulator
        sim_result = simulator.simulate(
            bpmn_path=str(bpmn_path),
            json_path=str(tmp_path),
            total_cases=total_cases,
            starting_at=start_iso,
            seed=simulation_seed,
            **({"capture_completion_summary": True} if capture_completion_summary else {}),
            **(
                {
                    "capture_diagnostics": True,
                    "diagnostics_dir": str(diagnostics_dir),
                    "sample_id": int(sample_id),
                    "configuration_sha256": configuration_sha256,
                }
                if diagnostics_dir is not None
                else {}
            ),
        )

        # Check for simulation errors
        diagnostic_errors = sim_result.get("diagnostic_validation_errors", [])
        if sim_result.get("error") or diagnostic_errors:
            error = sim_result.get("error")
            if diagnostic_errors:
                error = (
                    "Per-case KPI diagnostics failed validation: "
                    + "; ".join(diagnostic_errors)
                )
            return {
                "sample_id": sample_id,
                "process_rows": [],
                "task_rows": [],
                "resource_rows": [],
                "case_rows": [],
                "error": error,
                "traceback": sim_result.get("traceback") or error,
                "diagnostic_manifest": sim_result.get("diagnostic_manifest"),
                "simulation_warnings": sim_result.get("simulation_warnings", []),
            }

        # Add sample_id to all rows
        proc_rows = [{"sample_id": sample_id, **r} for r in sim_result["process_rows"]]
        task_rows = [{"sample_id": sample_id, **r} for r in sim_result["task_rows"]]
        resource_rows = [{"sample_id": sample_id, **r} for r in sim_result["resource_rows"]]
        case_rows = [{"sample_id": sample_id, **r} for r in sim_result["case_rows"]]

        return {
            "sample_id": sample_id,
            "process_rows": proc_rows,
            "task_rows": task_rows,
            "resource_rows": resource_rows,
            "case_rows": case_rows,
            "error": None,
            "traceback": None,
            "diagnostic_manifest": sim_result.get("diagnostic_manifest"),
            "completion_summary": sim_result.get("completion_summary"),
        }

    except Exception as e:
        import traceback
        return {
            "sample_id": sample_id,
            "process_rows": [],
            "task_rows": [],
            "resource_rows": [],
            "case_rows": [],
            "error": f"{str(e)}\n{traceback.format_exc()}",
            "traceback": traceback.format_exc(),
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
    Write a single KPI DataFrame chunk to disk in parquet or CSV format.

    Files are named as:
        `<metric_type>_chunk_<chunk_idx>.parquet` or `.csv`
    and stored in `results_dir`. Empty DataFrames still produce an
    empty file so schemas remain consistent.

    Parameters
    ----------
    simulated_chunk : pd.DataFrame
        DataFrame to persist for this chunk (may be empty).
    metric_type : str
        Logical type of the data, e.g. "process", "tasks",
        "resources", or "cases".
    chunk_idx : int
        Chunk index used for zero-padded numbering in the filename.
    results_dir : Path
        Directory where the file will be written.
    disk_format : str
        Output format: "parquet" or "csv".

    Returns
    -------
    Path | None
        Path to the written file if successful. May return None in
        the non-empty case for historical/backwards-compatibility.
    """

    ext = "parquet" if disk_format == "parquet" else "csv"
    out = results_dir / f"{metric_type}_chunk_{chunk_idx:05d}.{ext}"
    if os.name == "nt":
        # Deeply-nested output paths (e.g. under a long OneDrive-synced repo
        # path) can exceed Windows' 260-char MAX_PATH once the filename is
        # appended, even though the parent directory itself was created
        # successfully. The \\?\ prefix opts this specific open() into the
        # extended-length path API so writes still succeed.
        abs_out = os.path.abspath(str(out))
        if not abs_out.startswith("\\\\?\\"):
            abs_out = "\\\\?\\" + abs_out
        out = Path(abs_out)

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




def merge_parquet_chunks(is_sobol: bool, cases_list: list[int], read_dir: str | Path, write_dir: str | Path) -> None:
    """
    Merge per-run KPI chunks into averaged KPI tables for each case size.

    For every `<read_dir>/sim_results_<cases>_cases` folder this function:
      - Collects all `run_*` subfolders.
      - Reads process/tasks/resources/cases chunk files (parquet or CSV).
      - Concatenates chunks across runs.
      - Aggregates KPIs by averaging over runs using:
          * Cases:     group by (sample_id, case_id) → mean(cycle_time_s)
          * Process:   group by (sample_id, metric) → mean of
                       [min, max, avg, total, count]
          * Resources: group by (sample_id, resource_name) → mean of
                       [tasks_allocated, available_time_s, utilization]
          * Tasks:     group by (sample_id, task_name) → mean of the
                       task KPI columns.
      - Writes the aggregated results as parquet files into
        `<write_dir>/run_avg_<cases>_cases/`.

    Parameters
    ----------
    is_sobol : bool
        Currently unused in merging logic; kept for symmetry with
        upstream calls (Sobol vs Morris). Reserved for future branching.
    cases_list : list[int]
        List of case sizes (e.g. [100, 500, 1000]) whose result folders
        will be merged.
    read_dir : str | Path
        Base directory containing `sim_results_<cases>_cases` folders.
    write_dir : str | Path
        Target directory where `run_avg_<cases>_cases` folders with
        averaged KPIs will be created.

    Returns
    -------
    None
        All merged KPI tables are saved as parquet files in `write_dir`.
    """

    # ---------------- helpers ---------------- #

    def _detect_ext(base: Path) -> str:
        """Detect file extension ('parquet' or 'csv') in a run_* folder."""
        if list(base.glob("process_chunk_*.parquet")):
            return "parquet"
        if list(base.glob("process_chunk_*.csv")):
            return "csv"
        # Default/fallback
        return "parquet"

    def _sorted_chunk_paths(base: Path, kind: str, ext: str) -> list[Path]:
        """Return chunk file paths for a kind, sorted by chunk index."""
        paths = list(base.glob(f"{kind}_chunk_*.{ext}"))

        def idx(p: Path) -> int:
            m = re.search(r"_chunk_(\d{5})\.", p.name)
            return int(m.group(1)) if m else 10**9

        return sorted(paths, key=idx)

    def _read_one(path: Path, ext: str) -> pd.DataFrame:
        if ext == "parquet":
            return pd.read_parquet(path)
        return pd.read_csv(path)

    def _concat_kind(base: Path, kind: str, ext: str) -> pd.DataFrame:
        files = _sorted_chunk_paths(base, kind, ext)
        if not files:
            return pd.DataFrame()
        return pd.concat((_read_one(p, ext) for p in files), ignore_index=True)

    # ---------------- per-case loop ---------------- #

    for cases in cases_list:
        read_folder = read_dir / f"sim_results_{cases}_cases"
        if not read_folder.exists():
            print(f"[WARNING] Missing case folder: {read_folder}\n")
            continue

        print(f"[INFO] Merging runs for {read_folder}\n")

        # run_avg folder handling
        write_folder = write_dir / f"run_avg_{cases}_cases"
        if write_folder.exists():
            shutil.rmtree(write_folder)
        write_folder.mkdir(parents=True, exist_ok=True)

        # find run_* read_folders
        run_dirs = sorted(
            [d for d in read_folder.iterdir() if d.is_dir() and re.match(r"run_\d+$", d.name)],
            key=lambda d: int(d.name.split("_")[1]),
        )
        if not run_dirs:
            print(f"[WARNING] No run_* read_folders found in {read_folder}\n")
            continue

        all_proc, all_tasks, all_res, all_cases = [], [], [], []

        # -------- collect all runs -------- #
        for rd in run_dirs:
            run_idx = int(rd.name.split("_")[1])
            ext = _detect_ext(rd)

            proc = _concat_kind(rd, "process", ext)
            if not proc.empty:
                proc.insert(0, "run", run_idx)
                all_proc.append(proc)

            tsk = _concat_kind(rd, "tasks", ext)
            if not tsk.empty:
                tsk.insert(0, "run", run_idx)
                all_tasks.append(tsk)

            res = _concat_kind(rd, "resources", ext)
            if not res.empty:
                res.insert(0, "run", run_idx)
                all_res.append(res)

            cas = _concat_kind(rd, "cases", ext)
            if not cas.empty:
                cas.insert(0, "run", run_idx)
                all_cases.append(cas)

        if not any([all_proc, all_tasks, all_res, all_cases]):
            print(f"[WARNING] No data found in runs for {read_folder}\n")
            continue

        process_df = pd.concat(all_proc, ignore_index=True) if all_proc else pd.DataFrame()
        tasks_df = pd.concat(all_tasks, ignore_index=True) if all_tasks else pd.DataFrame()
        resources_df = pd.concat(all_res, ignore_index=True) if all_res else pd.DataFrame()
        cases_df = pd.concat(all_cases, ignore_index=True) if all_cases else pd.DataFrame()

        # -------- averaging -------- #

        # df_cases: group by sample_id, case_id; average cycle_time_s
        if not cases_df.empty:
            if {"sample_id", "case_id", "cycle_time_s"} <= set(cases_df.columns):
                cases_kpis = (
                    cases_df
                    .groupby(["sample_id", "case_id"], as_index=False)["cycle_time_s"]
                    .mean()
                )
            else:
                print(f"[WARNING] cases_df missing required columns in {read_folder}, skipping cases_kpis\n")
                cases_kpis = pd.DataFrame()
        else:
            cases_kpis = pd.DataFrame()

        # df_process: group by sample_id, metric; average min, max, avg, total, count
        if not process_df.empty:
            proc_cols = ["min", "max", "avg", "total", "count"]
            present_proc_cols = [c for c in proc_cols if c in process_df.columns]
            if {"sample_id", "metric"} <= set(process_df.columns) and present_proc_cols:
                process_kpis = (
                    process_df
                    .groupby(["sample_id", "metric"], as_index=False)[present_proc_cols]
                    .mean()
                )
            else:
                print(f"[WARNING] process_df missing required columns in {read_folder}, skipping process_kpis\n")
                process_kpis = pd.DataFrame()
        else:
            process_kpis = pd.DataFrame()

        # df_resources: group by sample_id, resource_name; average tasks_allocated, available_time_s, utilization
        if not resources_df.empty:
            res_cols = ["tasks_allocated", "available_time_s", "utilization"]
            present_res_cols = [c for c in res_cols if c in resources_df.columns]
            if {"sample_id", "resource_name"} <= set(resources_df.columns) and present_res_cols:
                resources_kpis = (
                    resources_df
                    .groupby(["sample_id", "resource_name"], as_index=False)[present_res_cols]
                    .mean()
                )
            else:
                print(f"[WARNING] resources_df missing required columns in {read_folder}, skipping resources_kpis\n")
                resources_kpis = pd.DataFrame()
        else:
            resources_kpis = pd.DataFrame()

        # df_tasks: group by sample_id + task_name; average KPIs
        if not tasks_df.empty:
            group_keys = ["sample_id", "task_name"]
            task_kpi_cols = [
                "count",
                "waiting_min", "waiting_max", "waiting_avg", "waiting_total",
                "processing_min", "processing_max", "processing_avg", "processing_total",
                "cycle_min", "cycle_max", "cycle_avg", "cycle_total",
                "idle_min", "idle_max", "idle_avg", "idle_total",
                "idle_cycle_min", "idle_cycle_max", "idle_cycle_avg", "idle_cycle_total",
                "idle_proc_min", "idle_proc_max", "idle_proc_avg", "idle_proc_total",
            ]

            # keep only columns actually present
            present_cols = [c for c in task_kpi_cols if c in tasks_df.columns]

            if all(k in tasks_df.columns for k in group_keys) and present_cols:
                tasks_kpis = (
                    tasks_df
                    .groupby(group_keys, as_index=False)[present_cols]
                    .mean()
                )
            else:
                print(f"[WARNING] tasks_df missing required columns in {read_folder}, skipping tasks_kpis\n")
                tasks_kpis = pd.DataFrame()
        else:
            tasks_kpis = pd.DataFrame()


        # -------- write outputs to run_avg as parquet -------- #

        if not cases_kpis.empty:
            cases_kpis.to_parquet(write_folder / f"cases_kpis_{cases}_cases.parquet", index=False)
        if not process_kpis.empty:
            process_kpis.to_parquet(write_folder / f"process_kpis_{cases}_cases.parquet", index=False)
        if not resources_kpis.empty:
            resources_kpis.to_parquet(write_folder / f"resources_kpis_{cases}_cases.parquet", index=False)
        if not tasks_kpis.empty:
            tasks_kpis.to_parquet(write_folder / f"tasks_kpis_{cases}_cases.parquet", index=False)

        print(
            f"[OK] Averaged KPIs for {cases} cases -> {write_folder} "
            f"(cases:{len(cases_kpis)}, process:{len(process_kpis)}, "
            f"resources:{len(resources_kpis)}, tasks:{len(tasks_kpis)})\n"
        )
