import sys
from flask import Flask, request, jsonify
from flask_cors import CORS

# Import from the src/simulation package
from src.run_pipeline.upload_file_handler import extract_uploaded_files, cleanup_files
from src.run_pipeline.run_pipeline import run_process_simulation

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
            "is_gateway":             get_flag(request.form, "is_gateway", True),
            "is_arrival_distribution":get_flag(request.form, "is_arrival_distribution", True),
            "is_arrival_calendar":    get_flag(request.form, "is_arrival_calendar", True),
            "is_tasks_resources":     get_flag(request.form, "is_tasks_resources", True),
            "is_resource_calendars":  get_flag(request.form, "is_resource_calendars", True),
            "is_resource_numbers":    get_flag(request.form, "is_resource_numbers", True),
        }

        # 4) Sensitivity-analysis-specific parameters
        # ---- Sobol ----
        n_samples = None
        calc_second_order = False

        # ---- Morris ----
        n_trajectories = None
        num_levels = None

        # Read seed (optional)
        # Frontend sends seed only if user fills it; we allow empty -> None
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
            # Morris: number of levels (default 6, >1)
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

        # 5) Run simulation (extend your runner to accept these)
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
            **flags,
        )

        return jsonify(result), 200

    except Exception as e:
        # Any error -> return JSON with message
        return jsonify({"error": str(e)}), 500

    finally:
        cleanup_files(bpmn_path, json_path)


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "python": sys.version})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
