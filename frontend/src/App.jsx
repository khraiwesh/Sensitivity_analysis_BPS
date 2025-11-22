import { useState, useMemo } from "react";

export default function App() {
  const [bpmnFile, setBpmnFile] = useState(null);
  const [jsonFile, setJsonFile] = useState(null);
  const [maxValue, setMaxValue] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Sensitivity method
  const [analysisType, setAnalysisType] = useState("Sobol"); // "Sobol" | "Morris"

  // Group scope
  // true  -> Between groups (need >= 2 tiles)
  // false -> Within group  (need exactly 1 tile)
  const [is_groups, setIsGroups] = useState(true);

  // Dimension flags
  const [flags, setFlags] = useState({
    is_gateway: true,
    is_arrival_distribution: true,
    is_arrival_calendar: true,
    is_tasks_resources: true,
    is_resource_calendars: true,
    is_resource_numbers: true,
  });

  // --- Sensitivity Analysis Parameters ---

  // Sobol
  const [nOfSamples, setNOfSamples] = useState("256"); // n_samples
  const [calcSecondOrder, setCalcSecondOrder] = useState(false); // calc_second_order

  // Morris
  const [nOfTrajectories, setNOfTrajectories] = useState("30"); // n_trajectories
  const [nOfLevels, setNOfLevels] = useState("6"); // num_levels

  // Common sensitivity parameters
  // Number of cases (comma-separated integers: "100,200,3000")
  const [caseCounts, setCaseCounts] = useState("100");
  // Number of Monte Carlo Runs (single positive int)
  const [nMcRuns, setNMcRuns] = useState("1");

  // Seed (optional, default None)
  const [seed, setSeed] = useState(""); // seed

  // NEW: Folder name to save results
  const [resultsFolder, setResultsFolder] = useState("");

  const pickBPMN = (e) => setBpmnFile(e.target.files?.[0] ?? null);
  const pickJSON = (e) => setJsonFile(e.target.files?.[0] ?? null);

  const selectedCount = useMemo(
    () => Object.values(flags).filter(Boolean).length,
    [flags]
  );

  // Validity according to scope rule
  const selectionValid = is_groups ? selectedCount >= 2 : selectedCount === 1;

  // Helper: set all flag keys to a single boolean
  const setAllFlags = (prev, value) =>
    Object.fromEntries(Object.keys(prev).map((k) => [k, value]));

  // Toggle behavior obeys scope:
  // - Within group: exactly 1 -> clicking a tile selects it and deselects others.
  // - Between groups: free multi-select.
  const toggle = (key) => {
    setFlags((prev) => {
      if (!is_groups) {
        // Within group -> exactly 1 selected
        const next = setAllFlags(prev, false);
        next[key] = true;
        return next;
      }
      // Between groups -> free toggle
      return { ...prev, [key]: !prev[key] };
    });
  };

  // Switch scope with normalization
  const handleScopeChange = (value) => {
    const nextIsGroups = value === "groups";
    setIsGroups(nextIsGroups);

    setFlags((prev) => {
      if (nextIsGroups) {
        // Between groups: select ALL by default
        return setAllFlags(prev, true);
      } else {
        // Within group: force exactly 1 (keep first selected or default one)
        const firstTrue =
          Object.entries(prev).find(([_, v]) => v)?.[0] ?? "is_gateway";
        const next = setAllFlags(prev, false);
        next[firstTrue] = true;
        return next;
      }
    });
  };

  // helper: parse + validate integer > 1
  const parseIntGreaterThanOne = (value, fieldLabel) => {
    const n = Number(value);
    if (!Number.isInteger(n) || n <= 1) {
      throw new Error(`${fieldLabel} must be an integer greater than 1.`);
    }
    return n;
  };

  const handleSubmit = async () => {
    if (!bpmnFile || !jsonFile) {
      setError("Please upload both BPMN and JSON files.");
      return;
    }
    if (!selectionValid) {
      setError(
        is_groups
          ? "Please select at least two dimensions for ‘Between groups’."
          : "Please select exactly one dimension for ‘Within group’."
      );
      return;
    }

    // --- Validate sensitivity parameters ---
    let nSamples = null;
    let nTraj = null;
    let nLevels = null;
    let seedInt = null;
    let caseList = null;
    let nMcRunsInt = null;

    try {
      // Sobol / Morris specific
      if (analysisType === "Sobol") {
        nSamples = parseIntGreaterThanOne(
          nOfSamples,
          "Number of Samples (Sobol)"
        );
      } else {
        nTraj = parseIntGreaterThanOne(
          nOfTrajectories,
          "Number of Trajectories (Morris)"
        );
        nLevels = parseIntGreaterThanOne(
          nOfLevels,
          "Number of Levels (Morris)"
        );
      }

      // Seed (optional)
      if (seed.trim() !== "") {
        seedInt = parseIntGreaterThanOne(seed, "Seed");
      }

      // --- Number of Cases: comma-separated list of positive integers ---
      const rawCases = caseCounts.trim();
      if (!rawCases) {
        throw new Error("Number of Cases cannot be empty.");
      }
      const parts = rawCases.split(",").map((s) => s.trim()).filter(Boolean);
      if (parts.length === 0) {
        throw new Error(
          "Number of Cases must contain at least one positive integer."
        );
      }
      const parsedCases = parts.map((p) => {
        const v = Number(p);
        if (!Number.isInteger(v) || v <= 0) {
          throw new Error(
            "Number of Cases must be a comma-separated list of positive integers (e.g., 100,200,3000)."
          );
        }
        return v;
      });
      caseList = parsedCases;

      // --- Number of Monte Carlo Runs: single positive integer ---
      const mc = Number(nMcRuns);
      if (!Number.isInteger(mc) || mc <= 0) {
        throw new Error("Number of Monte Carlo Runs must be a positive integer.");
      }
      nMcRunsInt = mc;
    } catch (e) {
      setError(e.message || "Invalid sensitivity analysis parameters.");
      return;
    }

    setLoading(true);
    setError(null);
    setMaxValue(null);

    const formData = new FormData();
    formData.append("bpmn", bpmnFile);
    formData.append("json", jsonFile);

    // Analysis flags — send as strings "true"/"false" for reliability
    formData.append("is_sobol", analysisType === "Sobol" ? "true" : "false");
    formData.append("is_groups", is_groups ? "true" : "false");
    Object.entries(flags).forEach(([key, value]) => {
      formData.append(key, value ? "true" : "false");
    });

    // Sensitivity-analysis-specific parameters
    if (analysisType === "Sobol") {
      formData.append("n_samples", String(nSamples));
      formData.append(
        "calc_second_order",
        calcSecondOrder ? "true" : "false"
      );
    } else {
      formData.append("n_trajectories", String(nTraj));
      formData.append("num_levels", String(nLevels));
    }

    // Common parameters (both Sobol and Morris)
    // Number of cases: send as JSON-encoded list
    formData.append("cases_list", JSON.stringify(caseList));
    // Number of Monte Carlo runs
    formData.append("mc_runs", String(nMcRunsInt));

    // Optional seed
    if (seedInt !== null) {
      formData.append("seed", String(seedInt));
    }

    // NEW: Optional results folder name
    if (resultsFolder.trim() !== "") {
      formData.append("simulation_results_folder", resultsFolder.trim());
    }

    try {
      const resp = await fetch("http://localhost:5000/simulate", {
        method: "POST",
        body: formData,
      });
      if (!resp.ok) {
        let msg = "Simulation failed";
        try {
          msg = (await resp.json())?.error ?? msg;
        } catch {}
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
            Upload your BPMN and JSON files, choose sensitivity options, and
            run a simulation.
          </p>

          <div className="space-y-6">
            {/* BPMN */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                BPMN File
              </label>
              <label className="flex items-center justify-between gap-4 px-4 py-3 border-2 border-dashed border-gray-300 rounded-xl cursor-pointer hover:border-indigo-500 transition">
                <span className="text-sm text-gray-600 truncate">
                  {bpmnFile ? bpmnFile.name : "Choose BPMN (.bpmn )"}
                </span>
                <span className="text-xs px-2 py-1 rounded bg-gray-100 text-gray-700">
                  Browse
                </span>
                <input
                  type="file"
                  accept=".bpmn"
                  onChange={pickBPMN}
                  className="hidden"
                />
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
                <input
                  type="file"
                  accept=".json"
                  onChange={pickJSON}
                  className="hidden"
                />
              </label>
            </div>

            {/* Sensitivity Analysis Method */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Sensitivity Analysis Method
              </label>
              <select
                value={analysisType}
                onChange={(e) => setAnalysisType(e.target.value)}
                className="w-full rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm text-gray-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="Sobol">Sobol (Global)</option>
                <option value="Morris">Morris (Local)</option>
              </select>
              <p className="mt-2 text-xs text-gray-500">
                If you select{" "}
                <span className="font-medium">Sobol</span>, the frontend sends{" "}
                <code>is_sobol = true</code>, otherwise <code>false</code>.
              </p>
            </div>

            {/* Sensitivity Analysis Parameters */}
            <div>
              <h3 className="block text-sm font-medium text-gray-700 mb-2">
                Sensitivity Analysis Parameters
              </h3>

              {analysisType === "Sobol" ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
                  {/* Number of Samples */}
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">
                      Number of Samples (default 256)
                    </label>
                    <input
                      type="number"
                      min={2}
                      step={1}
                      value={nOfSamples}
                      onChange={(e) => setNOfSamples(e.target.value)}
                      className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>

                  {/* Second Order Calculation as toggle */}
                  <button
                    type="button"
                    onClick={() => setCalcSecondOrder((v) => !v)}
                    className={[
                      "w-full text-left rounded-xl border px-4 py-3 text-sm transition flex items-center justify-between",
                      calcSecondOrder
                        ? "border-emerald-300 bg-emerald-50"
                        : "border-gray-300 bg-white hover:border-gray-400",
                    ].join(" ")}
                    aria-pressed={calcSecondOrder}
                  >
                    <div>
                      <p className="font-medium text-gray-900">
                        Second Order Calculation
                      </p>
                      <p className="text-xs text-gray-500">
                        Calculate second order interaction
                      </p>
                    </div>
                    <span
                      className={[
                        "inline-flex h-6 w-10 items-center rounded-full transition",
                        calcSecondOrder ? "bg-emerald-500" : "bg-gray-300",
                      ].join(" ")}
                    >
                      <span
                        className={[
                          "h-5 w-5 rounded-full bg-white shadow transform transition",
                          calcSecondOrder ? "translate-x-5" : "translate-x-1",
                        ].join(" ")}
                      />
                    </span>
                  </button>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Number of Trajectories */}
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">
                      Number of Trajectories (default 30)
                    </label>
                    <input
                      type="number"
                      min={2}
                      step={1}
                      value={nOfTrajectories}
                      onChange={(e) => setNOfTrajectories(e.target.value)}
                      className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                  {/* Number of Levels */}
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">
                      Number of Levels (default 6)
                    </label>
                    <input
                      type="number"
                      min={4}
                      step={1}
                      value={nOfLevels}
                      onChange={(e) => setNOfLevels(e.target.value)}
                      className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                </div>
              )}

              {/* Common sensitivity parameters (both Sobol & Morris) */}
              <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
                {/* Number of Cases */}
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Number of Cases (comma-separated)
                  </label>
                  <input
                    type="text"
                    value={caseCounts}
                    onChange={(e) => setCaseCounts(e.target.value)}
                    placeholder="e.g. 100 or 100,500,3000"
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                  <p className="mt-1 text-xs text-gray-500">
                    Enter one or more positive integers, separated by commas.
                    Each value will be used as a separate simulation case size
                    (e.g., 100, 500, 3000).
                  </p>
                </div>

                {/* Number of Monte Carlo Runs */}
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">
                    Number of Monte Carlo Runs
                  </label>
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={nMcRuns}
                    onChange={(e) => setNMcRuns(e.target.value)}
                    className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                  <p className="mt-1 text-xs text-gray-500">
                    Positive integer. For each case size, simulations will be
                    repeated this many times.
                  </p>
                </div>
              </div>
            </div>

            {/* Seed for reproducible results */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Seed for reproducible results
              </label>
              <input
                type="number"
                min={2}
                step={1}
                value={seed}
                onChange={(e) => setSeed(e.target.value)}
                placeholder="Optional. Leave empty for no fixed seed."
                className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <p className="mt-1 text-xs text-gray-500">
                If provided, the seed must be an integer greater than 1. Leave
                empty for non-deterministic runs.
              </p>
            </div>

            {/* Analysis Scope */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Analysis Scope
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => handleScopeChange("groups")}
                  className={[
                    "rounded-xl border px-4 py-3 text-sm transition",
                    is_groups
                      ? "border-indigo-400 bg-indigo-50 text-indigo-800"
                      : "border-gray-300 bg-white hover:border-gray-400",
                  ].join(" ")}
                  aria-pressed={is_groups}
                >
                  Between groups
                </button>
                <button
                  type="button"
                  onClick={() => handleScopeChange("within")}
                  className={[
                    "rounded-xl border px-4 py-3 text-sm transition",
                    !is_groups
                      ? "border-indigo-400 bg-indigo-50 text-indigo-800"
                      : "border-gray-300 bg-white hover:border-gray-400",
                  ].join(" ")}
                  aria-pressed={!is_groups}
                >
                  Within group
                </button>
              </div>
              <p className="mt-2 text-xs text-gray-500">
                {is_groups
                  ? "Select at least two dimensions to compare across groups."
                  : "Select exactly one dimension to analyze within a single group."}
              </p>
            </div>

            {/* Toggle Tiles */}
            <div>
              <p className="block text-sm font-medium text-gray-700 mb-3">
                Include in Sensitivity
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <ToggleTile
                  label="Gateways"
                  sub="Branching probabilities"
                  active={flags.is_gateway}
                  onClick={() => toggle("is_gateway")}
                />
                <ToggleTile
                  label="Arrival Distribution"
                  sub="Inter-arrival parameters"
                  active={flags.is_arrival_distribution}
                  onClick={() => toggle("is_arrival_distribution")}
                />
                <ToggleTile
                  label="Arrival Calendar"
                  sub="Daily/weekly arrival patterns"
                  active={flags.is_arrival_calendar}
                  onClick={() => toggle("is_arrival_calendar")}
                />
                <ToggleTile
                  label="Tasks ↔ Resources"
                  sub="Assignment rules/mapping"
                  active={flags.is_tasks_resources}
                  onClick={() => toggle("is_tasks_resources")}
                />
                <ToggleTile
                  label="Resource Calendars"
                  sub="Shifts & availability"
                  active={flags.is_resource_calendars}
                  onClick={() => toggle("is_resource_calendars")}
                />
                <ToggleTile
                  label="Resource Numbers"
                  sub="Capacity per role"
                  active={flags.is_resource_numbers}
                  onClick={() => toggle("is_resource_numbers")}
                />
              </div>
              {!selectionValid && (
                <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                  {is_groups
                    ? "Pick at least two dimensions for ‘Between groups’."
                    : "Pick exactly one dimension for ‘Within group’."}
                </div>
              )}
            </div>

            {/* Results folder input */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Results Folder Name
              </label>
              <input
                type="text"
                value={resultsFolder}
                onChange={(e) => setResultsFolder(e.target.value)}
                placeholder="Optional. e.g. experiment_01"
                className="w-full rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <p className="mt-1 text-xs text-gray-500">
                If provided, the backend can use this as the folder name to
                store sampling and simulation results.
              </p>
            </div>

            {/* Submit */}
            <button
              onClick={handleSubmit}
              disabled={loading || !bpmnFile || !jsonFile || !selectionValid}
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
                <p className="text-emerald-900 font-semibold">
                  ✓ Simulation Complete
                </p>
                <p className="text-gray-800 mt-1">
                  Maximum Cycle Time:
                  <span className="block mt-2 font-mono text-2xl font-bold text-emerald-700">
                    {Number.isFinite(maxValue)
                      ? maxValue.toFixed(2)
                      : String(maxValue)}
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
            <li>
              Select <em>Sensitivity Analysis</em> method and{" "}
              <em>Analysis Scope</em>.
            </li>
            <li>Configure sensitivity analysis parameters (and seed).</li>
            <li>Pick the dimensions (tiles) according to the scope rule.</li>
            <li>Click “Run Simulation”.</li>
            <li>See the result above.</li>
          </ol>
        </div>
      </div>
    </div>
  );
}

/** --- Small presentational component for toggle tiles --- */
function ToggleTile({ label, sub, active, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={[
        "w-full text-left rounded-xl border p-4 transition",
        active
          ? "border-emerald-300 bg-emerald-50"
          : "border-gray-300 bg-white hover:border-gray-400",
      ].join(" ")}
      aria-pressed={active}
    >
      <div className="flex items-center justify-between">
        <div>
          <p className="font-medium text-gray-900">{label}</p>
          {sub && <p className="text-xs text-gray-500">{sub}</p>}
        </div>
        <span
          className={[
            "inline-flex h-6 w-10 items-center rounded-full transition",
            active ? "bg-emerald-500" : "bg-gray-300",
          ].join(" ")}
        >
          <span
            className={[
              "h-5 w-5 rounded-full bg-white shadow transform transition",
              active ? "translate-x-5" : "translate-x-1",
            ].join(" ")}
          />
        </span>
      </div>
    </button>
  );
}
