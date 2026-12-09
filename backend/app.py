"""Flask API and local web application for standalone Configuration G."""

from __future__ import annotations

from datetime import datetime
import json
import logging
import math
import os
from pathlib import Path, PurePosixPath
import re
import zipfile

from flask import Flask, jsonify, request, send_file, send_from_directory
from flask_cors import CORS

from src.sensitivity_analysis.run_sensitivity_analysis import (
    run_sensitivity_analysis,
)
from src.sensitivity_analysis.load_process_kpis import load_process_kpis
from src.simulation_pipeline.run_simulation_pipeline import (
    run_simulation_pipeline,
)
from src.simulation_pipeline.upload_file_handler import (
    cleanup_files,
    extract_uploaded_files,
)


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = PACKAGE_ROOT / "outputs"
FRONTEND_DIST = PACKAGE_ROOT / "frontend" / "dist"
DEFAULT_MAGNITUDES = {
    "trd_f": 0.20,
    "ad_f": 0.20,
    "rc_f": 0.20,
    "ac_f": 0.20,
    "gateway_aitchison_step": 0.230,
    "resource_quantity_f": 0.20,
}

app = Flask(__name__)
CORS(app)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("configuration_g")


def _form_bool(key: str, default: bool = False) -> bool:
    value = request.form.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _form_int(key: str, *, default: int, minimum: int = 0) -> int:
    raw = request.form.get(key, "").strip()
    value = default if raw == "" else int(raw)
    if value < minimum:
        raise ValueError(f"{key} must be greater than or equal to {minimum}.")
    return value


def _form_allocation_seeds() -> list[int]:
    raw = request.form.get("resource_allocation_seeds", "").strip()
    if not raw:
        return [_form_int("resource_allocation_seed", default=1, minimum=0)]
    values = json.loads(raw)
    if not isinstance(values, list) or not values:
        raise ValueError("resource_allocation_seeds must be a non-empty JSON list.")
    seeds = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(
                "Each resource-allocation seed must be a nonnegative integer."
            )
        seeds.append(value)
    if len(set(seeds)) != len(seeds):
        raise ValueError("resource_allocation_seeds must not contain duplicates.")
    return seeds


def _safe_name(value: str, *, field: str) -> str:
    name = value.strip()
    if not name or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", name):
        raise ValueError(
            f"{field} must contain 1-100 letters, digits, periods, underscores, or hyphens."
        )
    if name in {".", ".."}:
        raise ValueError(f"{field} is not a valid name.")
    return name


def _resolve_run_folder(value: str) -> Path:
    normalized = value.replace("\\", "/").strip("/")
    relative = PurePosixPath(normalized)
    if not normalized or relative.is_absolute() or any(
        part in {"", ".", ".."} for part in relative.parts
    ):
        raise ValueError("run_folder must be a relative path inside outputs/.")
    run_dir = (OUTPUT_ROOT / Path(*relative.parts)).resolve()
    if not run_dir.is_relative_to(OUTPUT_ROOT.resolve()):
        raise ValueError("run_folder must remain inside outputs/.")
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Run folder was not found: {normalized}")
    return run_dir


def _latest_analyzable_run() -> Path:
    candidates = [
        path.parent
        for path in OUTPUT_ROOT.rglob("sa_config.json")
        if path.parent.name == "sensitivity_analysis_inputs"
    ]
    if not candidates:
        raise FileNotFoundError("No completed simulation output was found under outputs/.")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def _load_kpis(run_dir: Path):
    input_dir = run_dir / "sensitivity_analysis_inputs"
    return load_process_kpis(input_dir)


@app.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "configuration_mode": "G",
            "simulator": "Prosimos 2.0.6",
        }
    )


@app.post("/simulate")
def simulate():
    bpmn_path = json_path = None
    try:
        bpmn_path, json_path = extract_uploaded_files(request)
        method = request.form.get("method", "morris").strip().lower()
        if method not in {"morris", "sobol"}:
            raise ValueError("method must be 'morris' or 'sobol'.")

        raw_cases = request.form.get("cases_list", "[3000]")
        cases = json.loads(raw_cases)
        if not isinstance(cases, list) or not cases:
            raise ValueError("cases_list must be a non-empty JSON list.")
        cases_list = []
        for item in cases:
            if isinstance(item, bool) or not isinstance(item, int) or item < 1:
                raise ValueError("Each cases_list entry must be a positive integer.")
            cases_list.append(item)

        raw_magnitudes = request.form.get("configuration_g", "").strip()
        magnitudes = (
            json.loads(raw_magnitudes) if raw_magnitudes else DEFAULT_MAGNITUDES.copy()
        )
        if not isinstance(magnitudes, dict):
            raise ValueError("configuration_g must be a JSON object.")

        run_name = request.form.get("simulation_results_folder", "").strip()
        if not run_name:
            run_name = datetime.now().strftime("configuration_g_%Y%m%d_%H%M%S")
        run_name = _safe_name(run_name, field="simulation_results_folder")
        run_dir = OUTPUT_ROOT / run_name
        generate_only = _form_bool("generate_only")
        resume = _form_bool("resume_completed_chunks")
        if run_dir.exists() and not resume:
            raise FileExistsError(
                f"Run folder already exists: {run_name}. Choose another name or enable resume."
            )

        if method == "morris":
            n_trajectories = _form_int("n_trajectories", default=20, minimum=1)
            num_levels = _form_int("num_levels", default=4, minimum=4)
            n_samples = None
            second_order = False
        else:
            n_samples = _form_int("n_samples", default=256, minimum=2)
            n_trajectories = None
            num_levels = None
            second_order = _form_bool("calc_second_order")

        delta_text = request.form.get("gateway_reference_morris_delta", "").strip()
        gateway_delta = float(delta_text) if delta_text else None
        if method == "sobol" and gateway_delta is None:
            raise ValueError(
                "Sobol Configuration G requires gateway_reference_morris_delta "
                "from a persisted reference Morris design."
            )
        if gateway_delta is not None and (
            not math.isfinite(gateway_delta) or gateway_delta <= 0
        ):
            raise ValueError(
                "gateway_reference_morris_delta must be a positive finite number."
            )

        simulation_seed = _form_int("simulation_seed", default=100, minimum=0)
        sampling_seed = _form_int("seed", default=100, minimum=0)
        replications = _form_int("replication_runs", default=3, minimum=1)
        allocation_seeds = _form_allocation_seeds()

        OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)
        for allocation_seed in allocation_seeds:
            allocation_dir = run_dir / f"allocation_seed_{allocation_seed}"
            allocation_magnitudes = {
                **magnitudes,
                "resource_allocation_seed": allocation_seed,
            }
            run_simulation_pipeline(
                bpmn_path=str(bpmn_path),
                json_path=str(json_path),
                is_sobol=method == "sobol",
                is_groups=True,
                is_gateway=True,
                is_arrival_distribution=True,
                is_arrival_calendar=True,
                is_tasks_resources=True,
                is_resource_calendars=True,
                is_resource_numbers=True,
                n_samples=n_samples,
                calc_second_order=second_order,
                n_trajectories=n_trajectories,
                num_levels=num_levels,
                replication_runs=replications,
                cases_list=cases_list,
                simulation_results_folder=os.path.relpath(allocation_dir, Path.cwd()),
                seed=sampling_seed,
                simulation_seed=simulation_seed,
                simulator="prosimos",
                configuration_mode="G",
                configuration_g=allocation_magnitudes,
                generate_only=generate_only,
                gateway_reference_morris_delta=gateway_delta,
                resume_completed_chunks=resume,
            )
        return (
            jsonify(
                {
                    "status": "success",
                    "message": (
                        "Configurations generated."
                        if generate_only
                        else "Simulation completed."
                    ),
                    "run_folder": run_name,
                    "allocation_seeds": allocation_seeds,
                    "generate_only": generate_only,
                }
            ),
            200,
        )
    except (ValueError, TypeError, json.JSONDecodeError, FileNotFoundError, FileExistsError) as exc:
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 400
    except Exception as exc:
        logger.exception("Configuration G simulation request failed.")
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 500
    finally:
        cleanup_files(bpmn_path, json_path)


@app.post("/sensitivity-analysis")
def sensitivity_analysis():
    try:
        data = request.get_json(force=True)
        run_folder = str(data.get("run_folder", "")).strip()
        run_dir = _resolve_run_folder(run_folder) if run_folder else _latest_analyzable_run()
        kpi = str(data.get("kpi", "cycle_time"))
        stat_type = str(data.get("stat_type", "avg"))
        output_name = str(data.get("output_folder", "")).strip()
        if output_name:
            output_name = _safe_name(output_name, field="output_folder")
        else:
            output_name = f"sensitivity_analysis_{kpi}_{stat_type}"

        sa_config_path = run_dir / "sensitivity_analysis_inputs" / "sa_config.json"
        sa_config = json.loads(sa_config_path.read_text(encoding="utf-8"))
        result = run_sensitivity_analysis(
            kpi=kpi,
            stat_type=stat_type,
            process_kpis=_load_kpis(run_dir),
            sa_config=sa_config,
            output_folder=run_dir / output_name,
        )
        result["run_folder"] = run_dir.relative_to(OUTPUT_ROOT).as_posix()
        result["output_folder"] = (
            (run_dir / output_name).relative_to(PACKAGE_ROOT).as_posix()
        )
        return jsonify(result)
    except (ValueError, TypeError, FileNotFoundError, json.JSONDecodeError) as exc:
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 400
    except Exception as exc:
        logger.exception("Sensitivity analysis request failed.")
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 500


@app.get("/runs")
def list_runs():
    if not OUTPUT_ROOT.exists():
        return jsonify({"runs": []})
    runs = []
    for config_path in OUTPUT_ROOT.rglob("user_config.json"):
        run_dir = config_path.parent
        runs.append(
            {
                "run_folder": run_dir.relative_to(OUTPUT_ROOT).as_posix(),
                "updated_at": datetime.fromtimestamp(
                    config_path.stat().st_mtime
                ).isoformat(timespec="seconds"),
            }
        )
    return jsonify({"runs": sorted(runs, key=lambda row: row["updated_at"], reverse=True)})


@app.get("/export")
def export_run():
    try:
        run_dir = _resolve_run_folder(request.args.get("run_folder", ""))
        archive_root = OUTPUT_ROOT / "exports"
        archive_root.mkdir(parents=True, exist_ok=True)
        archive_path = archive_root / f"{run_dir.name}.zip"
        with zipfile.ZipFile(
            archive_path, mode="w", compression=zipfile.ZIP_DEFLATED
        ) as archive:
            for path in run_dir.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(run_dir))
        return send_file(
            archive_path,
            mimetype="application/zip",
            as_attachment=True,
            download_name=f"{run_dir.name}.zip",
        )
    except (ValueError, FileNotFoundError) as exc:
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 400


@app.post("/simod")
def simod_discovery():
    train_file = request.files.get("train_csv")
    if train_file is None:
        return jsonify({"error": "Upload an event log in train_csv."}), 400
    try:
        from src.simod.run_simod import run_simod

        folder_name = request.form.get("results_folder_name", "").strip()
        if not folder_name:
            folder_name = datetime.now().strftime("simod_%Y%m%d_%H%M%S")
        folder_name = _safe_name(folder_name, field="results_folder_name")
        output_dir = OUTPUT_ROOT / "simod" / folder_name
        result = run_simod(train_file=train_file, output_folder=output_dir)
        return str(result), 200
    except Exception as exc:
        logger.exception("SIMOD model discovery failed.")
        return jsonify({"error": str(exc), "error_type": type(exc).__name__}), 500


@app.get("/")
def frontend_index():
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        return (
            "Frontend build is missing. Run npm ci and npm run build in frontend/.",
            503,
        )
    return send_from_directory(FRONTEND_DIST, "index.html")


@app.get("/assets/<path:asset_path>")
def frontend_asset(asset_path: str):
    return send_from_directory(FRONTEND_DIST / "assets", asset_path)


if __name__ == "__main__":
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    app.run(host="127.0.0.1", port=5000, debug=False)
