import sys

# Check Python version
if sys.version_info < (3, 11):
    raise RuntimeError("Python 3.11 or higher is required")
print(f"Running with Python {sys.version}")

from flask import Flask, request, jsonify
from flask_cors import CORS
import tempfile
import os
from prosimos.simulation_engine import run_simulation

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend communication

@app.route('/simulate', methods=['POST'])
def simulate():
    try:
        # Check if files are present
        if 'bpmn' not in request.files or 'json' not in request.files:
            return jsonify({'error': 'Both BPMN and JSON files are required'}), 400
        
        bpmn_file = request.files['bpmn']
        json_file = request.files['json']
        
        # Create temporary files
        bpmn_temp = tempfile.NamedTemporaryFile(delete=False, suffix='.bpmn')
        json_temp = tempfile.NamedTemporaryFile(delete=False, suffix='.json')
        
        try:
            # Save uploaded files to temp files
            bpmn_file.save(bpmn_temp.name)
            json_file.save(json_temp.name)
            
            # Close the temp files so prosimos can read them
            bpmn_temp.close()
            json_temp.close()
            
            # Run simulation
            BPMN_PATH = bpmn_temp.name
            JSON_PATH = json_temp.name
            START_ISO = "2023-01-01T00:00:00+02:00"
            
            res = run_simulation(
                bpmn_path=str(BPMN_PATH),
                json_path=str(JSON_PATH),
                total_cases=100,
                starting_at=START_ISO,
                stat_out_path=None,
                log_out_path=None,
            )
            
            process_kpi, task_kpi, resource_kpi, started, ended = res[0][:5]
            max_value = process_kpi.cycle_time.max
            
            return jsonify({
                'max_cycle_time': float(max_value),
                'status': 'success'
            })
            
        finally:
            # Clean up temporary files
            os.unlink(bpmn_temp.name)
            os.unlink(json_temp.name)
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'healthy', 'python_version': sys.version})

if __name__ == '__main__':
    app.run(debug=True, port=5000)