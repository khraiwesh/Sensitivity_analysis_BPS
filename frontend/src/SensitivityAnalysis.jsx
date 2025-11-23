import { useState } from "react";

export default function SensitivityAnalysis() {
  const [processKpisFile, setProcessKpisFile] = useState(null);
  const [saConfigFile, setSaConfigFile] = useState(null);
  const [kpi, setKpi] = useState("cycle_time");
  const [statType, setStatType] = useState("avg");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const pickProcessKpis = (e) => setProcessKpisFile(e.target.files?.[0] ?? null);
  const pickSaConfig = (e) => setSaConfigFile(e.target.files?.[0] ?? null);

  const handleRun = async () => {
    setError(null);
    setResult(null);

    // Must upload both files
    if (!processKpisFile) {
      setError("Please upload the process_kpis.parquet file.");
      return;
    }
    if (!saConfigFile) {
      setError("Please upload the sa_config.json file.");
      return;
    }

    // 🔒 Strict filename rule for process_kpis file
    const pkName = processKpisFile.name;
    if (pkName !== "process_kpis.parquet") {
      setError("The first file must be named EXACTLY: process_kpis.parquet");
      return;
    }

    // 🔒 Strict filename rule for sa_config.json
    const saName = saConfigFile.name;
    if (saName !== "sa_config.json") {
      setError("The second file must be named EXACTLY: sa_config.json");
      return;
    }

    // Build the form payload
    const formData = new FormData();
    formData.append("process_kpis", processKpisFile);
    formData.append("sa_config", saConfigFile);
    formData.append("kpi", kpi);
    formData.append("stat_type", statType);

    setLoading(true);
    try {
      const resp = await fetch("http://localhost:5000/sensitivity-analysis", {
        method: "POST",
        body: formData,
      });

      if (!resp.ok) {
        let msg = "Sensitivity analysis failed.";
        try {
          const data = await resp.json();
          if (data?.error) msg = data.error;
        } catch {}
        throw new Error(msg);
      }

      const data = await resp.json();
      setResult(data);
    } catch (e) {
      setError(e.message || "Something went wrong while running analysis.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 text-sm text-gray-700">
      {/* process_kpis.parquet upload */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Process KPIs (process_kpis.parquet)
        </label>
        <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
          <span className="text-sm text-gray-600 truncate">
            {processKpisFile ? processKpisFile.name : "Choose process_kpis.parquet"}
          </span>
          <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
            Browse
          </span>
          <input
            type="file"
            accept=".parquet"
            onChange={pickProcessKpis}
            className="hidden"
          />
        </label>
      </div>

      {/* sa_config.json upload */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Sensitivity Analysis Config (sa_config.json)
        </label>
        <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
          <span className="text-sm text-gray-600 truncate">
            {saConfigFile ? saConfigFile.name : "Choose sa_config.json"}
          </span>
          <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
            Browse
          </span>
          <input
            type="file"
            accept=".json"
            onChange={pickSaConfig}
            className="hidden"
          />
        </label>
      </div>

      {/* KPI selection */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Process KPI
        </label>
        <select
          value={kpi}
          onChange={(e) => setKpi(e.target.value)}
          className="w-full rounded-xl border border-gray-300 bg-white px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          <option value="cycle_time">Cycle Time</option>
          <option value="waiting_time">Waiting Time</option>
          <option value="processing_time">Processing Time</option>
          <option value="idle_time">Idle Time</option>
          <option value="idle_cycle_time">Idle-Cycle Time</option>
          <option value="idle_processing_time">Idle-Processing Time</option>
        </select>
      </div>

      {/* Stat type */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Statistic Type
        </label>
        <select
          value={statType}
          onChange={(e) => setStatType(e.target.value)}
          className="w-full rounded-xl border border-gray-300 bg-white px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          <option value="min">Min</option>
          <option value="max">Max</option>
          <option value="avg">Avg</option>
          <option value="total">Total</option>
        </select>
      </div>

      {/* Run button */}
      <button
        onClick={handleRun}
        disabled={loading || !processKpisFile || !saConfigFile}
        className="w-full inline-flex items-center justify-center gap-2 bg-indigo-600 text-white py-3 rounded-xl font-medium hover:bg-indigo-700 disabled:bg-gray-400 transition"
      >
        {loading ? (
          <>
            <span className="w-5 h-5 border-2 border-white/70 border-t-transparent rounded-full animate-spin" />
            Running Sensitivity Analysis…
          </>
        ) : (
          "Run Sensitivity Analysis"
        )}
      </button>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <p className="font-semibold mb-1">Error</p>
          <p>{error}</p>
        </div>
      )}

      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <p className="font-semibold mb-1">Sensitivity analysis completed.</p>
          <pre className="mt-2 text-xs whitespace-pre-wrap break-all">
            {JSON.stringify(result, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
