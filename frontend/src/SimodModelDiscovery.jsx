import { useState } from "react";
const API_BASE = import.meta.env.VITE_API_BASE_URL;

/**
 * SimodModelDiscovery
 * -------------------
 * UI panel for running a full SIMOD model discovery job from the browser.
 *
 * What it does:
 *  - Lets the user upload:
 *      • a train event log (CSV)
 *  - Lets the user optionally provide:
 *      • a results folder name
 *  - Sends the file (and optional folder name) in a FormData POST request
 *    to the backend `/simod` endpoint.
 *  - Shows loading state, error messages, and the raw JSON response from
 *    the backend (e.g., output folder paths and metadata).
 *
 * This component **does not** visualize the discovered model; it only
 * triggers the SIMOD run and reports what the backend did.
 */
export default function SimodModelDiscovery() {
  const [trainFile, setTrainFile] = useState(null);

  // Optional user-defined results folder name
  const [resultsFolderName, setResultsFolderName] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const pickTrain = (e) => setTrainFile(e.target.files?.[0] ?? null);

  const handleSubmit = async () => {
    if (!trainFile) {
      setError("Please upload train data CSV.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    const formData = new FormData();
    // 📝 These field names must match what you expect in the backend:
    // e.g. request.files["train_csv"]
    formData.append("train_csv", trainFile);

    // 📝 Optional field:
    // Only send results_folder_name if the user actually provided one.
    // Backend should handle the case where it is missing.
    const trimmedFolder = resultsFolderName.trim();
    if (trimmedFolder) {
      formData.append("results_folder_name", trimmedFolder);
    }

    try {
      const resp = await fetch(`${API_BASE}/simod`, {
        method: "POST",
        body: formData,
      });

      let data = null;
      try {
        data = await resp.json();
      } catch {
        data = null;
      }

      if (!resp.ok) {
        let msg = "SIMOD model discovery failed.";
        if (data?.error_type && data?.error) {
          msg = `${data.error_type}: ${data.error}`;
        } else if (data?.error) {
          msg = data.error;
        }
        if (data?.trace) {
          console.error("Traceback:\n", data.trace);
        }
        throw new Error(msg);
      }

      // success
      setResult(data);
    } catch (e) {
      setError(e.message || "Something went wrong while running SIMOD.");
    } finally {
      setLoading(false);
    }
  };

  const disabled = loading || !trainFile;

  return (
    <div className="space-y-6">
      {/* Title */}
      <div>
        <h2 className="text-xl font-semibold text-gray-900">
          SIMOD – Model Discovery
        </h2>
        <p className="text-sm text-gray-600 mt-1">
          Upload your train log. Optionally specify a results folder name;
          otherwise the backend will generate one automatically.
        </p>
      </div>

      {/* Train CSV */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Train Dataset (CSV)
        </label>
        <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
          <span className="text-sm text-gray-600 truncate">
            {trainFile ? trainFile.name : "Choose train CSV file"}
          </span>
          <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
            Browse
          </span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={pickTrain}
            className="hidden"
          />
        </label>
      </div>

      {/* Results folder name (optional) */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Results Folder Name (optional)
        </label>
        <input
          type="text"
          value={resultsFolderName}
          onChange={(e) => setResultsFolderName(e.target.value)}
          placeholder="e.g. simod_run_2025_12_12"
          className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
        />
        <p className="mt-1 text-xs text-gray-500">
          Leave empty to let the backend choose a default folder name.
        </p>
      </div>

      {/* Run button */}
      <button
        type="button"
        onClick={handleSubmit}
        disabled={disabled}
        className="w-full inline-flex items-center justify-center gap-2 bg-indigo-600 text-white py-3 rounded-xl font-medium hover:bg-indigo-700 disabled:bg-gray-400 transition"
      >
        {loading ? (
          <>
            <span className="w-5 h-5 border-2 border-white/70 border-t-transparent rounded-full animate-spin" />
            Running SIMOD Model Discovery…
          </>
        ) : (
          "Run SIMOD"
        )}
      </button>

      {/* Error message */}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <p className="font-semibold mb-1">Error</p>
          <p>{error}</p>
        </div>
      )}

      {/* Result block */}
      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 space-y-1">
          <p className="font-semibold">✓ SIMOD run completed</p>
          <pre className="mt-2 text-xs text-emerald-900 bg-emerald-100/60 rounded-lg p-2 overflow-x-auto">
            {JSON.stringify(result, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
