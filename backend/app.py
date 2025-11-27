import sys
import json
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import pandas as pd
from pathlib import Path
import re

from src.run_pipeline.upload_file_handler import extract_uploaded_files, cleanup_files
from src.run_pipeline.run_pipeline import run_process_simulation
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis
from src.simod.run_simod import run_simod


app = Flask(__name__)
CORS(app)


def to_bool(v):
    """Coerce incoming form values ('true'/'false'/bool/None) to bool."""
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in {"1", "true", "yes", "on"}


def get_flag(form, key, default=True):
    """Read a boolean analysis flag, defaulting to True if not present."""
    return to_bool(form.get(key, default))


def get_int_param(form, key, *, default=None, min_value=None, allow_empty=False):
    """
    Read an integer parameter from form data.

    - If not present and default is not None -> returns default.
    - If allow_empty and value is empty -> returns None.
    - Otherwise parses as int and optionally enforces min_value.
    """
    raw = form.get(key, None)

    if raw is None or raw == "":
        if allow_empty:
            return None
        if default is not None:
            return default
        raise ValueError(f"Missing required integer parameter: {key}")

    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be an integer.")

    if min_value is not None and value < min_value:
        raise ValueError(f"{key} must be >= {min_value}.")

    return value


@app.route("/simulate", methods=["POST"])
def simulate():
    bpmn_path = json_path = None
    try:
        # 1) Extract uploaded files (BPMN + JSON)
        bpmn_path, json_path = extract_uploaded_files(request)

        # 2) Read analysis method + flags (sent by the frontend as booleans)
        # Frontend sends: is_sobol (true/false). If false -> Morris.
        is_sobol = to_bool(request.form.get("is_sobol", True))
        # Frontend sends: is_groups (true/false). If false -> within groups.
        is_groups = to_bool(request.form.get("is_groups", True))

        # 3) Dimension flags
        flags = {
            "is_gateway":              get_flag(request.form, "is_gateway", True),
            "is_arrival_distribution": get_flag(request.form, "is_arrival_distribution", True),
            "is_arrival_calendar":     get_flag(request.form, "is_arrival_calendar", True),
            "is_tasks_resources":      get_flag(request.form, "is_tasks_resources", True),
            "is_resource_calendars":   get_flag(request.form, "is_resource_calendars", True),
            "is_resource_numbers":     get_flag(request.form, "is_resource_numbers", True),
        }

        # 4) Sensitivity-analysis-specific parameters
        # ---- Sobol ----
        n_samples = None
        calc_second_order = False

        # ---- Morris ----
        n_trajectories = None
        num_levels = None

        # Seed (optional)
        seed = None

        if is_sobol:
            # If not present, default to 256; must be integer > 1
            n_samples = get_int_param(
                request.form,
                "n_samples",
                default=256,
                min_value=2,
                allow_empty=False,
            )
            calc_second_order = to_bool(
                request.form.get("calc_second_order", False)
            )
        else:
            # Morris: number of trajectories (default 30, >1)
            n_trajectories = get_int_param(
                request.form,
                "n_trajectories",
                default=30,
                min_value=2,
                allow_empty=False,
            )
            # Morris: number of levels (default 6, >=4)
            num_levels = get_int_param(
                request.form,
                "num_levels",
                default=6,
                min_value=4,
                allow_empty=False,
            )

        # Seed (optional, integer > 1 if provided)
        raw_seed = request.form.get("seed", "").strip()
        if raw_seed != "":
            seed = get_int_param(
                request.form,
                "seed",
                default=None,
                min_value=2,
                allow_empty=True,
            )

        # 5) Common sensitivity parameters: cases_list and mc_runs
        # Frontend sends case_counts as JSON string, e.g. "[100, 500, 3000]"
        raw_cases = request.form.get("cases_list", "").strip()
        if not raw_cases:
            # If frontend somehow sends nothing, fall back to [100]
            cases_list = [100]
        else:
            try:
                tmp = json.loads(raw_cases)
            except json.JSONDecodeError:
                raise ValueError(
                    "case_counts must be a JSON-encoded list of positive integers."
                )

            if not isinstance(tmp, list) or len(tmp) == 0:
                raise ValueError(
                    "case_counts must be a non-empty JSON list of positive integers."
                )

            cases_list = []
            for v in tmp:
                # Accept int or numeric string
                if isinstance(v, str):
                    try:
                        v_int = int(v)
                    except ValueError:
                        raise ValueError(
                            "case_counts must contain only positive integers."
                        )
                elif isinstance(v, (int, float)):
                    v_int = int(v)
                    if v_int != v:
                        raise ValueError(
                            "case_counts values must be integers (no decimals)."
                        )
                else:
                    raise ValueError(
                        "case_counts must contain only integers or numeric strings."
                    )

                if v_int <= 0:
                    raise ValueError(
                        "case_counts must contain only positive integers."
                    )
                cases_list.append(v_int)

        # Number of Monte Carlo Runs (n_mc_runs / mc_runs)
        mc_runs = get_int_param(
            request.form,
            "mc_runs",
            default=1,
            min_value=1,
            allow_empty=False,
        )

        simulation_results_folder = request.form.get(
            "simulation_results_folder", ""
        ).strip()

        # Base directory for simulation + sensitivity analysis
        base_output = os.path.join("output", "simulation_and_sensitivity_analysis_outputs")

        # If user gives a name, prepend the base path
        if simulation_results_folder:
            simulation_results_folder = os.path.join(base_output, simulation_results_folder)
        else:
            # Auto-generate if user didn't provide a name
            simulation_results_folder = os.path.join(
                base_output,
                f"Simulation and Sensitivity Analysis Results {datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )

        # Abort if such folder already exists
        if os.path.exists(simulation_results_folder):
            return jsonify({
                "error": (
                    f'Simulation and sensitivity analysis results folder "{simulation_results_folder}" already exists. '
                    f'Please choose another name.'
                )
            }), 400

        # 6) Run simulation (runner extended to accept mc_runs and cases_list)
        result = run_process_simulation(
            bpmn_path=bpmn_path,
            json_path=json_path,
            is_sobol=is_sobol,
            is_groups=is_groups,
            n_samples=n_samples,
            calc_second_order=calc_second_order,
            n_trajectories=n_trajectories,
            num_levels=num_levels,
            seed=seed,
            mc_runs=mc_runs,
            cases_list=cases_list,
            simulation_results_folder=simulation_results_folder,
            **flags,
        )

        return jsonify(result), 200

    except Exception as e:
        # Any error -> return JSON with message
        return jsonify({"error": str(e)}), 500

    finally:
        cleanup_files(bpmn_path, json_path)


def get_latest_simulation_folder(base_dir="output/simulation_and_sensitivity_analysis_outputs"):
    """
    Returns the latest folder in ./output/simulation_and_sensitivity_analysis_outputs
    """
    base = Path(base_dir)
    if not base.exists():
        raise ValueError("Output directory does not exist.")

    candidates = [
        p for p in base.iterdir()
        if p.is_dir()
    ]

    if not candidates:
        raise ValueError("No simulation results folder found inside output/")

    # Sort by modification time descending
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0].name

@app.route("/sensitivity-analysis", methods=["POST"])
def sensitivity_analysis():
    try:
        data = request.get_json(force=True)

        run_folder = data.get("run_folder", "").strip()
        kpi = data.get("kpi", "").strip()
        stat_type = data.get("stat_type", "").strip()
        output_folder = data.get("output_folder", "").strip()

        if not kpi:
            return jsonify({"error": "Missing parameter: kpi"}), 400
        if not stat_type:
            return jsonify({"error": "Missing parameter: stat_type"}), 400

        # If no folder given → choose latest simulation results automatically
        if not run_folder:
            run_folder = get_latest_simulation_folder()
            print("Auto-selected latest simulation folder:", run_folder)

        # Build the input folder path
        base_output = Path("output/simulation_and_sensitivity_analysis_outputs")
        sa_dir = base_output / run_folder / "sensitivity_analysis_inputs"

        if not sa_dir.exists():
            return jsonify({"error": f"sensitivity_analysis_inputs not found at {sa_dir}"}), 400

        # Gather sa_config.json file
        config_files = list(sa_dir.rglob("sa_config.json"))

        # Load sa_config.json
        with open(config_files[0], "r") as f:
            sa_config = json.load(f)

        # Build output path for sensitivity analysis outputs
        is_sobol = sa_config["is_sobol"]
        if is_sobol:
            output_dir = base_output / run_folder / "sensitivity_analysis_outputs" / "sobol"
        else:
            output_dir = base_output / run_folder / "sensitivity_analysis_outputs" / "morris"

        if output_folder:
            output_folder = os.path.join(output_dir, output_folder)
        else:
            output_folder = os.path.join(
                output_dir,
                f"Sensitivity Analysis Results {datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )

        # Abort if such folder already exists
        if os.path.exists(output_folder):
            return jsonify({
                "error": (
                    f'Sensitivity analysis results folder "{output_folder}" already exists. '
                    f'Please choose another name.'
                )
            }), 400
        
        # Recursively gather all parquet files
        parquet_files = list(sa_dir.rglob("process_kpis_*.parquet"))

        if not parquet_files:
            return jsonify({"error": "No process_kpis_*.parquet found inside sensitivity_analysis_inputs"}), 400
        if not config_files:
            return jsonify({"error": "No sa_config.json found inside sensitivity_analysis_inputs"}), 400

        parquet_files_processed = []

        for pfile in parquet_files:
            # Read parquet
            df = pd.read_parquet(pfile)

            # Drop 'count' if present
            if "count" in df.columns:
                df = df.drop(columns=["count"])

            # Extract case number from filename
            # Example filenames:
            #   process_kpis_100_cases.parquet
            #   process_kpis_3000_cases.parquet
            # Regex: find a group of digits between underscores
            match = re.search(r"process_kpis_(\d+)_cases", pfile.stem)
            if not match:
                raise ValueError(f"Could not extract num_cases from filename: {pfile.name}")

            num_cases = int(match.group(1))

            # Add the num_cases column
            df["num_cases"] = num_cases

            # Accumulate
            parquet_files_processed.append(df)

        # Concat all process_kpis
        process_kpis = pd.concat(parquet_files_processed, ignore_index=True)

        # Call your analysis runner
        result = run_sensitivity_analysis(
            kpi=kpi,
            stat_type=stat_type,
            process_kpis=process_kpis,
            sa_config=sa_config,
            output_folder=output_folder,
        )

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    

@app.route("/simod", methods=["POST"])
def simod():
    """
    Handle SIMOD model discovery requests.
    Expects three uploaded files:
      - train_csv  (CSV)
      - test_csv   (CSV)
      - config_yml (YAML)

    Saves them under:
      output/simod_outputs/SIMOD YYYYMMDD_HHMMSS/
    and passes their paths + output folder to run_simod().
    """
    try:
        train_file = request.files.get("train_csv")
        test_file = request.files.get("test_csv")
        config_file = request.files.get("config_yml")

        if not train_file or not train_file.filename:
            return jsonify({"error": "Missing train_csv file."}), 400
        if not test_file or not test_file.filename:
            return jsonify({"error": "Missing test_csv file."}), 400
        if not config_file or not config_file.filename:
            return jsonify({"error": "Missing config_yml file."}), 400

        # Build output folder name, but don't create it here
        base_output = Path("output") / "simod_outputs"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_folder = base_output / f"SIMOD {timestamp}"

        output_folder = Path(output_folder)
        if output_folder.exists():
            raise ValueError(f'Output folder "{output_folder}" already exists.')

        # Pass raw files + folder target into run_simod
        result = run_simod(
            train_file=train_file,
            test_file=test_file,
            config_file=config_file,
            output_folder=output_folder,
        )

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "python": sys.version})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
