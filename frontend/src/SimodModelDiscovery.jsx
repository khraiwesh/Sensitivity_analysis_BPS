import { useState } from "react";

/**
 * SimodModelDiscovery
 * -------------------
 * UI panel for running a full SIMOD model discovery job from the browser.
 *
 * What it does:
 *  - Lets the user upload:
 *      • a train event log (CSV),
 *      • a test event log (CSV),
 *      • a SIMOD configuration file (YAML).
 *  - Sends these three files in a FormData POST request to the backend
 *    `/simod` endpoint.
 *  - Shows loading state, error messages, and the raw JSON response from
 *    the backend (e.g., output folder paths and metadata).
 *
 * This component **does not** visualize the discovered model; it only
 * triggers the SIMOD run and reports what the backend did.
 */
export default function SimodModelDiscovery() {
  const [trainFile, setTrainFile] = useState(null);
  const [testFile, setTestFile] = useState(null);
  const [configFile, setConfigFile] = useState(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const pickTrain = (e) => setTrainFile(e.target.files?.[0] ?? null);
  const pickTest = (e) => setTestFile(e.target.files?.[0] ?? null);
  const pickConfig = (e) => setConfigFile(e.target.files?.[0] ?? null);

  const handleSubmit = async () => {
    if (!trainFile || !testFile || !configFile) {
      setError("Please upload train CSV, test CSV, and configuration YML.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    const formData = new FormData();
    // 📝 These field names must match what you expect in the backend:
    // e.g. request.files["train_csv"], request.files["test_csv"], request.files["config_yml"]
    formData.append("train_csv", trainFile);
    formData.append("test_csv", testFile);
    formData.append("config_yml", configFile);

    try {
      const resp = await fetch("http://localhost:5000/simod", {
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

  const disabled = loading || !trainFile || !testFile || !configFile;

  return (
    <div className="space-y-6">
      {/* Title */}
      <div>
        <h2 className="text-xl font-semibold text-gray-900">
          SIMOD – Model Discovery
        </h2>
        <p className="text-sm text-gray-600 mt-1">
          Upload your train and test event logs together with a SIMOD
          configuration file. The backend will use these to run model discovery.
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

      {/* Test CSV */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Test Dataset (CSV)
        </label>
        <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
          <span className="text-sm text-gray-600 truncate">
            {testFile ? testFile.name : "Choose test CSV file"}
          </span>
          <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
            Browse
          </span>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={pickTest}
            className="hidden"
          />
        </label>
      </div>

      {/* Config YML */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Configuration File (YAML)
        </label>
        <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
          <span className="text-sm text-gray-600 truncate">
            {configFile ? configFile.name : "Choose configuration .yml or .yaml"}
          </span>
          <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
            Browse
          </span>
          <input
            type="file"
            accept=".yml"
            onChange={pickConfig}
            className="hidden"
          />
        </label>
        <p className="mt-1 text-xs text-gray-500">
          This should be a SIMOD-compatible YAML configuration.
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
