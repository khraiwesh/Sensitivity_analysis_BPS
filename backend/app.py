import sys
from flask import Flask, request, jsonify
from flask_cors import CORS

# Import from the src/simulation package
from src.simulation.file_handler import extract_uploaded_files, cleanup_files
from src.simulation.simulation_runner import run_process_simulation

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

        flags = {
            "is_gateway":             get_flag(request.form, "is_gateway", True),
            "is_arrival_distribution":get_flag(request.form, "is_arrival_distribution", True),
            "is_arrival_calendar":    get_flag(request.form, "is_arrival_calendar", True),
            "is_tasks_resources":     get_flag(request.form, "is_tasks_resources", True),
            "is_resource_calendars":  get_flag(request.form, "is_resource_calendars", True),
            "is_resource_numbers":    get_flag(request.form, "is_resource_numbers", True),
        }

        # 3) Run simulation (extend your runner to accept these)
        result = run_process_simulation(
            bpmn_path=bpmn_path,
            json_path=json_path,
            is_sobol=is_sobol,
            is_groups=is_groups,
            **flags
        )

        return jsonify(result), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        cleanup_files(bpmn_path, json_path)

@app.route("/health")
def health():
    return jsonify({"status": "healthy", "python": sys.version})

if __name__ == "__main__":
    app.run(debug=True, port=5000)
