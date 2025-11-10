import sys
from flask import Flask, request, jsonify
from flask_cors import CORS

# Import from the src/simulation package
from src.simulation.file_handler import extract_uploaded_files, cleanup_files
from src.simulation.simulation_runner import run_process_simulation

app = Flask(__name__)
CORS(app)

@app.route("/simulate", methods=["POST"])
def simulate():
    bpmn_path = json_path = None
    try:
        bpmn_path, json_path = extract_uploaded_files(request)
        result = run_process_simulation(bpmn_path, json_path)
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
