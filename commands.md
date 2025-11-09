Step 1: Create Project Folder

Press Windows Key + R
Type cmd and press Enter (this opens Command Prompt)
Create a folder on your Desktop:

cd Desktop
mkdir bpmn-simulator
cd bpmn-simulator

Step 2: Verify Python 3.11 is Available
Let's check that Python 3.11 is installed:

py -3.11 --version


You should see something like: Python 3.11.x
If you see an error, try:

You should see something like: Python 3.11.x
If you see an error, try:

or
cmdwhere python
(This shows all Python installations)

Step 3: Create Virtual Environment with Python 3.11
Use the py launcher to create a venv specifically with Python 3.11:
se the py launcher to create a venv specifically with Python 3.11:
cmdpy -3.11 -m venv venv
This creates a venv folder using Python 3.11.

Step 4: Activate the Virtual Environment
cmdvenv\Scripts\activate
```

You should now see `(venv)` at the beginning of your command prompt line, like:
```
(venv) C:\Users\YourName\Desktop\bpmn-simulator>

Step 5: Verify You're Using Python 3.11
cmdpython --version
It should show Python 3.11.x now (not 3.13).

Step 6: Create the Backend File (app.py)

In the same Command Prompt, type:

cmdnotepad app.py

Click "Yes" when it asks "Do you want to create a new file?"
Copy and paste this entire code into Notepad:

pythonimport sys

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

Click File → Save
Close Notepad
Back in Command Prompt, verify the file was created:

cmddir
You should see app.py in the list.

Step 7: Create requirements.txt File

Type:

cmdnotepad requirements.txt

Click "Yes" to create new file
Copy and paste these 3 lines:

txtflask>=3.0.0
flask-cors>=4.0.0
git+https://github.com/AutomatedProcessImprovement/prosimos.git

Click File → Save
Close Notepad


Step 8: Install Dependencies
Make sure you see (venv) in your command prompt, then run:
cmdpython -m pip install --upgrade pip
Wait for it to finish, then:
cmdpip install -r requirements.txt
⏳ This will take 5-10 minutes. You'll see lots of text scrolling. Wait until you see the command prompt again.

Step 9: Start the Backend
cmdpython app.py
```

You should see:
```
Running with Python 3.11...
 * Serving Flask app 'app'
 * Debug mode: on
 * Running on http://127.0.0.1:5000
✅ Backend is running! Keep this Command Prompt window open.

Step 10: Create the Frontend (index.html)

Open a NEW Command Prompt window (keep the old one running!)
Navigate to your project:

cmdcd Desktop\bpmn-simulator

Create the HTML file:

cmdnotepad index.html

Click "Yes" to create new file
Copy and paste this entire code:

html<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>BPMN Simulation Tool</title>
    <script crossorigin src="https://cdnjs.cloudflare.com/ajax/libs/react/18.2.0/umd/react.production.min.js"></script>
    <script crossorigin src="https://cdnjs.cloudflare.com/ajax/libs/react-dom/18.2.0/umd/react-dom.production.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/babel-standalone/7.23.5/babel.min.js"></script>
    <script src="https://cdn.tailwindcss.com"></script>
</head>
<body>
    <div id="root"></div>

    <script type="text/babel">
        const { useState } = React;

        function ProsimosSimulator() {
            const [bpmnFile, setBpmnFile] = useState(null);
            const [jsonFile, setJsonFile] = useState(null);
            const [maxValue, setMaxValue] = useState(null);
            const [loading, setLoading] = useState(false);
            const [error, setError] = useState(null);

            const handleBpmnChange = (e) => {
                setBpmnFile(e.target.files[0]);
                setError(null);
            };

            const handleJsonChange = (e) => {
                setJsonFile(e.target.files[0]);
                setError(null);
            };

            const handleSubmit = async () => {
                if (!bpmnFile || !jsonFile) {
                    setError('Please upload both BPMN and JSON files');
                    return;
                }

                setLoading(true);
                setError(null);
                setMaxValue(null);

                const formData = new FormData();
                formData.append('bpmn', bpmnFile);
                formData.append('json', jsonFile);

                try {
                    const response = await fetch('http://localhost:5000/simulate', {
                        method: 'POST',
                        body: formData,
                    });

                    if (!response.ok) {
                        const errorData = await response.json();
                        throw new Error(errorData.error || 'Simulation failed');
                    }

                    const data = await response.json();
                    setMaxValue(data.max_cycle_time);
                } catch (err) {
                    setError(err.message);
                } finally {
                    setLoading(false);
                }
            };

            return (
                <div className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 p-8">
                    <div className="max-w-2xl mx-auto">
                        <div className="bg-white rounded-lg shadow-xl p-8">
                            <h1 className="text-3xl font-bold text-gray-800 mb-2">
                                BPMN Simulation
                            </h1>
                            <p className="text-gray-600 mb-8">
                                Upload your BPMN and JSON files to run a simulation
                            </p>

                            <div className="space-y-6">
                                <div>
                                    <label className="block text-sm font-medium text-gray-700 mb-2">
                                        BPMN File
                                    </label>
                                    <div className="flex items-center gap-3">
                                        <label className="flex-1 flex items-center justify-center px-4 py-3 border-2 border-dashed border-gray-300 rounded-lg cursor-pointer hover:border-indigo-500 transition-colors">
                                            <span className="text-sm text-gray-600">
                                                {bpmnFile ? bpmnFile.name : 'Choose BPMN file (.bpmn or .xml)'}
                                            </span>
                                            <input
                                                type="file"
                                                accept=".bpmn,.xml"
                                                onChange={handleBpmnChange}
                                                className="hidden"
                                            />
                                        </label>
                                    </div>
                                </div>

                                <div>
                                    <label className="block text-sm font-medium text-gray-700 mb-2">
                                        JSON Configuration
                                    </label>
                                    <div className="flex items-center gap-3">
                                        <label className="flex-1 flex items-center justify-center px-4 py-3 border-2 border-dashed border-gray-300 rounded-lg cursor-pointer hover:border-indigo-500 transition-colors">
                                            <span className="text-sm text-gray-600">
                                                {jsonFile ? jsonFile.name : 'Choose JSON file'}
                                            </span>
                                            <input
                                                type="file"
                                                accept=".json"
                                                onChange={handleJsonChange}
                                                className="hidden"
                                            />
                                        </label>
                                    </div>
                                </div>

                                <button
                                    onClick={handleSubmit}
                                    disabled={loading || !bpmnFile || !jsonFile}
                                    className="w-full bg-indigo-600 text-white py-3 px-6 rounded-lg font-medium hover:bg-indigo-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
                                >
                                    {loading ? (
                                        <>
                                            <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                                            Running Simulation...
                                        </>
                                    ) : (
                                        'Run Simulation'
                                    )}
                                </button>

                                {error && (
                                    <div className="bg-red-50 border border-red-200 rounded-lg p-4">
                                        <p className="text-red-800 text-sm font-medium">Error:</p>
                                        <p className="text-red-700 text-sm">{error}</p>
                                    </div>
                                )}

                                {maxValue !== null && (
                                    <div className="bg-green-50 border border-green-200 rounded-lg p-6">
                                        <h2 className="text-lg font-semibold text-green-900 mb-2">
                                            ✓ Simulation Complete
                                        </h2>
                                        <p className="text-gray-700">
                                            Maximum Cycle Time:{' '}
                                            <span className="font-mono font-bold text-2xl text-green-700 block mt-2">
                                                {maxValue.toFixed(2)}
                                            </span>
                                        </p>
                                    </div>
                                )}
                            </div>
                        </div>

                        <div className="mt-6 bg-white rounded-lg shadow p-6">
                            <h3 className="font-semibold text-gray-800 mb-3">Instructions:</h3>
                            <ol className="list-decimal list-inside space-y-2 text-sm text-gray-600">
                                <li>Make sure the backend is running (python app.py)</li>
                                <li>Upload your BPMN file (.bpmn or .xml format)</li>
                                <li>Upload your JSON configuration file</li>
                                <li>Click "Run Simulation" to process</li>
                                <li>View the maximum cycle time result</li>
                            </ol>
                        </div>
                    </div>
                </div>
            );
        }

        ReactDOM.render(<ProsimosSimulator />, document.getElementById('root'));
    </script>
</body>
</html>

Click File → Save
Close Notepad


Step 11: Open the Frontend

Go to your Desktop → bpmn-simulator folder
Double-click index.html
It will open in your default web browser

You should now see a beautiful blue interface with upload buttons!

Step 12: Test It

Click "Choose BPMN file" and select your .bpmn or .xml file
Click "Choose JSON file" and select your .json file
Click "Run Simulation"
Wait for the result (it will show the maximum cycle time)


Summary - Your Setup
You now have:

Backend: Running on http://localhost:5000 using Python 3.11
Frontend: index.html file that connects to the backend

To use it again later:

Open Command Prompt
cd Desktop\bpmn-simulator
venv\Scripts\activate
python app.py
Double-click index.html


Let me know if you get stuck at any step and I'll help you!RetryClaude can make mistakes. Please double-check responses.



FRONTEND

Step 1 — Create React app using Vite (recommended)

In your project folder, run:

npm create vite@latest frontend -- --template react
cd frontend
npm install
npm run dev

This launches your frontend at:

http://localhost:5173

Step 2 — Move your React component into the new project

Open:

frontend/src/App.jsx

1) Install

Run in your frontend folder:

npm install @mui/material

2) Minimal main.jsx (adds a global CSS reset)
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import CssBaseline from "@mui/material/CssBaseline";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <CssBaseline />
    <App />
  </StrictMode>
);

2nd works I guess

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>
);

2.5)
change html.index- we added tailwind thingy

<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/vite.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <script src="https://cdn.tailwindcss.com"></script>
    <title>frontend</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>




3) Replace your App.jsx with this tailwind version


import { useState } from "react";

export default function App() {
  const [bpmnFile, setBpmnFile] = useState(null);
  const [jsonFile, setJsonFile] = useState(null);
  const [maxValue, setMaxValue] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const pickBPMN = (e) => setBpmnFile(e.target.files?.[0] ?? null);
  const pickJSON = (e) => setJsonFile(e.target.files?.[0] ?? null);

  const handleSubmit = async () => {
    if (!bpmnFile || !jsonFile) {
      setError("Please upload both BPMN and JSON files.");
      return;
    }
    setLoading(true);
    setError(null);
    setMaxValue(null);

    const formData = new FormData();
    formData.append("bpmn", bpmnFile);
    formData.append("json", jsonFile);

    try {
      const resp = await fetch("http://localhost:5000/simulate", {
        method: "POST",
        body: formData,
      });
      if (!resp.ok) {
        let msg = "Simulation failed";
        try { msg = (await resp.json())?.error ?? msg; } catch {}
        throw new Error(msg);
      }
      const data = await resp.json();
      setMaxValue(data.max_cycle_time);
    } catch (e) {
      setError(e.message || "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen grid place-items-center bg-gradient-to-br from-indigo-50 to-blue-100">
      <div className="w-full max-w-2xl px-4 space-y-6">
        {/* Card */}
        <div className="bg-white/90 backdrop-blur rounded-2xl shadow-xl p-8">
          <h1 className="text-3xl font-bold text-gray-900">BPMN Simulation</h1>
          <p className="text-gray-600 mt-1 mb-8">
            Upload your BPMN and JSON files to run a simulation.
          </p>

          <div className="space-y-6">
            {/* BPMN */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                BPMN File
              </label>
              <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
                <span className="text-sm text-gray-600 truncate">
                  {bpmnFile ? bpmnFile.name : "Choose BPMN (.bpmn / .xml)"}
                </span>
                <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
                  Browse
                </span>
                <input type="file" accept=".bpmn,.xml" onChange={pickBPMN} className="hidden" />
              </label>
            </div>

            {/* JSON */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                JSON Configuration
              </label>
              <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
                <span className="text-sm text-gray-600 truncate">
                  {jsonFile ? jsonFile.name : "Choose JSON file"}
                </span>
                <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
                  Browse
                </span>
                <input type="file" accept=".json" onChange={pickJSON} className="hidden" />
              </label>
            </div>

            {/* Submit */}
            <button
              onClick={handleSubmit}
              disabled={loading || !bpmnFile || !jsonFile}
              className="w-full inline-flex items-center justify-center gap-2 bg-indigo-600 text-white py-3 rounded-xl font-medium hover:bg-indigo-700 disabled:bg-gray-400 transition"
            >
              {loading ? (
                <>
                  <span className="w-5 h-5 border-2 border-white/70 border-t-transparent rounded-full animate-spin" />
                  Running Simulation…
                </>
              ) : (
                "Run Simulation"
              )}
            </button>

            {/* Error */}
            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <p className="font-semibold mb-1">Error</p>
                <p>{error}</p>
              </div>
            )}

            {/* Result */}
            {maxValue !== null && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5">
                <p className="text-emerald-900 font-semibold">✓ Simulation Complete</p>
                <p className="text-gray-800 mt-1">
                  Maximum Cycle Time:
                  <span className="block mt-2 font-mono text-2xl font-bold text-emerald-700">
                    {Number.isFinite(maxValue) ? maxValue.toFixed(2) : String(maxValue)}
                  </span>
                </p>
              </div>
            )}
          </div>
        </div>

        {/* Instructions */}
        <div className="bg-white/90 backdrop-blur rounded-2xl shadow p-6">
          <h3 className="font-semibold text-gray-900 mb-2">Instructions</h3>
          <ol className="list-decimal list-inside space-y-1 text-sm text-gray-600">
            <li>Start the backend (e.g., <code>python app.py</code>).</li>
            <li>Upload BPMN (.bpmn/.xml) and JSON configuration files.</li>
            <li>Click “Run Simulation”.</li>
            <li>See the result above.</li>
          </ol>
        </div>
      </div>
    </div>
  );
}
