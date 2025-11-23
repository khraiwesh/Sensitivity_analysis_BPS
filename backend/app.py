import sys
import json
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import pandas as pd

# Import from the src/simulation package
from src.run_pipeline.upload_file_handler import extract_uploaded_files, cleanup_files
from src.run_pipeline.run_pipeline import run_process_simulation
from src.sensitivity_analysis.run_sensitivity_analysis import run_sensitivity_analysis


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

        # Prepend the 'output/' directory
        if simulation_results_folder:
            simulation_results_folder = os.path.join("output", simulation_results_folder)
        else:
            # If empty, assign automatic name inside output/
            simulation_results_folder = os.path.join(
                "output",
                f"Simulation Results {datetime.now().strftime('%Y%m%d_%H%M%S')}"
            )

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


@app.route("/sensitivity-analysis", methods=["POST"])
def sensitivity_analysis():
    try:
        # 1) Get uploaded files
        process_kpis_file = request.files.get("process_kpis")
        sa_config_file = request.files.get("sa_config")

        if process_kpis_file is None:
            return jsonify({"error": "Missing file: process_kpis"}), 400
        if sa_config_file is None:
            return jsonify({"error": "Missing file: sa_config"}), 400

        # 2) Get form fields
        kpi = request.form.get("kpi", "").strip()
        stat_type = request.form.get("stat_type", "").strip()

        if not kpi:
            return jsonify({"error": "Missing parameter: kpi"}), 400
        if not stat_type:
            return jsonify({"error": "Missing parameter: stat_type"}), 400

        # 3) Enforce exact filenames (as you wanted)
        if process_kpis_file.filename != "process_kpis.parquet":
            return (
                jsonify(
                    {
                        "error": "process_kpis file must be named exactly 'process_kpis.parquet'"
                    }
                ),
                400,
            )

        if sa_config_file.filename != "sa_config.json":
            return (
                jsonify(
                    {
                        "error": "sa_config file must be named exactly 'sa_config.json'"
                    }
                ),
                400,
            )

        # 4) Read Parquet into a DataFrame
        #    Note: this assumes pyarrow or fastparquet is installed.
        process_kpis_df = pd.read_parquet(process_kpis_file)

        # 5) Read JSON config into a dict
        sa_config = json.load(sa_config_file.stream)

        # 6) Call the sensitivity analysis runner
        result = run_sensitivity_analysis(
            kpi=kpi,
            stat_type=stat_type,
            process_kpis=process_kpis_df,
            sa_config=sa_config,
        )

        # 7) Return whatever run_sensitivity_analysis produced
        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "python": sys.version})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
