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
