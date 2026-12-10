"""Run Configuration G from a portable JSON experiment configuration."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any

from src.sensitivity_analysis.run_sensitivity_analysis import (
    run_sensitivity_analysis,
)
from src.sensitivity_analysis.load_process_kpis import load_process_kpis
from src.simulation_pipeline.run_simulation_pipeline import (
    run_simulation_pipeline,
)


PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _nonnegative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer.")
    return value


def _load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("The experiment configuration must be a JSON object.")

    required = {
        "bpmn_path",
        "json_path",
        "output_dir",
        "method",
        "seed",
        "simulation_seed",
        "replication_runs",
        "cases_list",
        "resource_allocation_seeds",
        "configuration_g",
    }
    missing = required.difference(config)
    if missing:
        raise ValueError(f"Configuration is missing required fields: {sorted(missing)}.")

    for key in ("bpmn_path", "json_path"):
        model_path = (path.parent / config[key]).resolve()
        if not model_path.is_file():
            raise FileNotFoundError(f"{key} does not exist: {model_path}")
        config[key] = model_path

    config["output_dir"] = (path.parent / Path(config["output_dir"])).resolve()
    config["n_jobs"] = _positive_int(config.get("n_jobs", 1), "n_jobs")

    method = str(config["method"]).lower()
    if method not in {"morris", "sobol"}:
        raise ValueError("method must be 'morris' or 'sobol'.")
    config["method"] = method
    groups = config.get("parameter_groups", ["TRD", "AD", "RC", "AC", "RN", "GW"])
    if not isinstance(groups, list) or not all(isinstance(group, str) for group in groups):
        raise ValueError("parameter_groups must be a list of group identifiers.")
    required_groups = {"TRD", "AD", "RC", "AC", "RN"}
    if len(groups) != len(set(groups)) or set(groups) not in (
        required_groups, required_groups | {"GW"}
    ):
        raise ValueError("parameter_groups must contain TRD, AD, RC, AC and RN, optionally GW.")
    if "GW" not in groups and method == "sobol" and config.get("calc_second_order", False):
        raise ValueError("Gateway Sobol projection supports first/total order only.")
    config["parameter_groups"] = groups

    if not isinstance(config["cases_list"], list) or not config["cases_list"]:
        raise ValueError("cases_list must be a non-empty list of positive integers.")
    config["cases_list"] = [
        _positive_int(value, "cases_list entry") for value in config["cases_list"]
    ]

    if not isinstance(config["resource_allocation_seeds"], list) or not config[
        "resource_allocation_seeds"
    ]:
        raise ValueError("resource_allocation_seeds must be a non-empty list.")
    config["resource_allocation_seeds"] = [
        _nonnegative_int(value, "resource-allocation seed")
        for value in config["resource_allocation_seeds"]
    ]
    if len(set(config["resource_allocation_seeds"])) != len(
        config["resource_allocation_seeds"]
    ):
        raise ValueError("resource_allocation_seeds must not contain duplicates.")

    config["replication_runs"] = _positive_int(
        config["replication_runs"], "replication_runs"
    )
    config["seed"] = _nonnegative_int(config["seed"], "seed")
    if config.get("calendar_seed") is not None:
        config["calendar_seed"] = _nonnegative_int(
            config["calendar_seed"], "calendar_seed"
        )
    config["simulation_seed"] = _nonnegative_int(
        config["simulation_seed"], "simulation_seed"
    )
    if not isinstance(config.get("completion_diagnostics", False), bool):
        raise ValueError("completion_diagnostics must be a boolean.")
    if config.get("completion_diagnostics", False) and config.get("resume_completed_chunks", False):
        raise ValueError(
            "Completion diagnostics cannot yet be combined with checkpoint resume."
        )

    if method == "morris":
        config["n_trajectories"] = _positive_int(
            config.get("n_trajectories"), "n_trajectories"
        )
        config["num_levels"] = _positive_int(config.get("num_levels"), "num_levels")
        if config["num_levels"] < 4:
            raise ValueError("num_levels must be at least four.")
    else:
        config["n_samples"] = _positive_int(config.get("n_samples"), "n_samples")
        if "GW" not in groups and config["n_samples"] & (config["n_samples"] - 1):
            raise ValueError("Projected Sobol base sample size must be a power of two.")
        delta = config.get("gateway_reference_morris_delta")
        if delta is None:
            raise ValueError(
                "Sobol Configuration G requires gateway_reference_morris_delta "
                "from a persisted reference Morris design."
            )
        if isinstance(delta, bool) or not isinstance(delta, (int, float)):
            raise ValueError("gateway_reference_morris_delta must be a positive number.")
        if not math.isfinite(delta) or delta <= 0:
            raise ValueError("gateway_reference_morris_delta must be a positive finite number.")
        config["gateway_reference_morris_delta"] = float(delta)

    magnitudes = config["configuration_g"]
    if not isinstance(magnitudes, dict):
        raise ValueError("configuration_g must be a JSON object.")
    magnitude_keys = {
        "trd_f",
        "ad_f",
        "rc_f",
        "ac_f",
        "gateway_aitchison_step",
        "resource_quantity_f",
    }
    missing_magnitudes = magnitude_keys.difference(magnitudes)
    if missing_magnitudes:
        raise ValueError(
            "configuration_g is missing magnitudes: "
            f"{sorted(missing_magnitudes)}."
        )
    for key in magnitude_keys:
        value = magnitudes[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"configuration_g.{key} must be a positive number.")
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"configuration_g.{key} must be a positive finite number.")

    kpis = config.get(
        "kpis", ["cycle_time", "processing_time", "waiting_time"]
    )
    if not isinstance(kpis, list) or not kpis:
        raise ValueError("kpis must be a non-empty list.")
    config["kpis"] = [str(kpi) for kpi in kpis]
    return config


def _analyze_results(run_dir: Path, config: dict[str, Any]) -> list[dict[str, Any]]:
    sa_dir = run_dir / "sensitivity_analysis_inputs"
    process_kpis = load_process_kpis(sa_dir)
    sa_config_path = sa_dir / "sa_config.json"
    sa_config = json.loads(sa_config_path.read_text(encoding="utf-8"))

    summaries = []
    for kpi in config["kpis"]:
        output_folder = run_dir / f"sensitivity_analysis_{kpi}_avg"
        started = time.perf_counter()
        summary = run_sensitivity_analysis(
            kpi=kpi,
            stat_type="avg",
            process_kpis=process_kpis,
            sa_config=sa_config,
            output_folder=output_folder,
        )
        summaries.append(
            {
                "kpi": kpi,
                "output_dir": str(output_folder.resolve()),
                "method": config["method"],
                "wall_seconds": time.perf_counter() - started,
            }
        )
    return summaries


def run(
    config_path: Path,
    *,
    generate_only: bool | None = None,
    output_dir: Path | None = None,
    n_jobs: int | None = None,
) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = _load_config(config_path)
    should_generate_only = (
        bool(config.get("generate_only", False))
        if generate_only is None
        else generate_only
    )
    output_root: Path = output_dir.resolve() if output_dir is not None else config["output_dir"]
    workers = _positive_int(n_jobs, "n_jobs") if n_jobs is not None else config["n_jobs"]
    if output_root.exists() and not config.get("resume_completed_chunks", False):
        raise FileExistsError(
            f"Output directory already exists; choose a new path or enable "
            f"resume_completed_chunks: {output_root}"
        )
    output_root.mkdir(parents=True, exist_ok=True)

    results = []
    for allocation_seed in config["resource_allocation_seeds"]:
        run_dir = output_root / f"allocation_seed_{allocation_seed}"
        run_dir.mkdir(parents=True, exist_ok=True)
        magnitudes = dict(config["configuration_g"])
        magnitudes["resource_allocation_seed"] = allocation_seed
        pipeline_summary = run_simulation_pipeline(
            bpmn_path=str(config["bpmn_path"]),
            json_path=str(config["json_path"]),
            is_sobol=config["method"] == "sobol",
            is_groups=True,
            is_gateway="GW" in config["parameter_groups"],
            is_arrival_distribution=True,
            is_arrival_calendar=True,
            is_tasks_resources=True,
            is_resource_calendars=True,
            is_resource_numbers=True,
            n_samples=config.get("n_samples"),
            calc_second_order=bool(config.get("calc_second_order", False)),
            n_trajectories=config.get("n_trajectories"),
            num_levels=config.get("num_levels"),
            replication_runs=config["replication_runs"],
            cases_list=config["cases_list"],
            simulation_results_folder=str(run_dir),
            seed=config["seed"],
            calendar_seed=config.get("calendar_seed"),
            simulation_seed=config["simulation_seed"],
            simulator="prosimos",
            configuration_mode="G",
            configuration_g=magnitudes,
            generate_only=should_generate_only,
            expected_sampling_design_path=config.get(
                "expected_sampling_design_path"
            ),
            gateway_reference_morris_delta=config.get(
                "gateway_reference_morris_delta"
            ),
            resume_completed_chunks=bool(
                config.get("resume_completed_chunks", False)
            ),
            completion_diagnostics=config.get("completion_diagnostics", False),
            n_jobs=workers,
            recovery_context=config.get("recovery_context"),
        )

        result: dict[str, Any] = {
            "allocation_seed": allocation_seed,
            "run_dir": str(run_dir.resolve()),
            "pipeline": pipeline_summary,
        }
        if not should_generate_only:
            analysis_started = time.perf_counter()
            result["sensitivity_analyses"] = _analyze_results(run_dir, config)
            result["sensitivity_analysis_wall_seconds"] = time.perf_counter() - analysis_started
        results.append(result)

    summary = {
        "dataset": config.get("dataset", "unspecified"),
        "method": config["method"],
        "generate_only": should_generate_only,
        "allocation_runs": results,
    }
    summary_path = output_root / "run_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Configuration G.")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path, help="Override the output directory.")
    parser.add_argument("--jobs", type=int, help="Maximum number of simulation workers.")
    parser.add_argument(
        "--generate-only",
        action="store_true",
        help="Generate configurations and diagnostics without running Prosimos.",
    )
    args = parser.parse_args()
    result = run(
        args.config,
        generate_only=True if args.generate_only else None,
        output_dir=args.output_dir,
        n_jobs=args.jobs,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
