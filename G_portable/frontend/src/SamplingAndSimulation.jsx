import { useState } from "react";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:5000";

const DEFAULT_MAGNITUDES = {
  trd_f: "0.20",
  ad_f: "0.20",
  rc_f: "0.20",
  ac_f: "0.20",
  gateway_aitchison_step: "0.230",
  resource_quantity_f: "0.20",
};

function parseInteger(value, label, minimum = 0) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < minimum) {
    throw new Error(`${label} must be an integer >= ${minimum}.`);
  }
  return parsed;
}

export default function SamplingAndSimulation({ setIsRunning }) {
  const [bpmnFile, setBpmnFile] = useState(null);
  const [jsonFile, setJsonFile] = useState(null);
  const [method, setMethod] = useState("morris");
  const [trajectories, setTrajectories] = useState("20");
  const [levels, setLevels] = useState("4");
  const [sobolSamples, setSobolSamples] = useState("256");
  const [secondOrder, setSecondOrder] = useState(false);
  const [cases, setCases] = useState("3000");
  const [replications, setReplications] = useState("3");
  const [samplingSeed, setSamplingSeed] = useState("100");
  const [simulationSeed, setSimulationSeed] = useState("100");
  const [allocationSeeds, setAllocationSeeds] = useState("1");
  const [gatewayDelta, setGatewayDelta] = useState("");
  const [magnitudes, setMagnitudes] = useState(DEFAULT_MAGNITUDES);
  const [runName, setRunName] = useState("");
  const [generateOnly, setGenerateOnly] = useState(false);
  const [resume, setResume] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  const updateMagnitude = (key, value) =>
    setMagnitudes((current) => ({ ...current, [key]: value }));

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError(null);
    setResult(null);

    if (!bpmnFile || !jsonFile) {
      setError("Choose both a BPMN model and its Prosimos JSON configuration.");
      return;
    }

    let payload;
    try {
      const caseList = cases
        .split(",")
        .map((value) => parseInteger(value.trim(), "Case count", 1));
      if (caseList.length === 0) {
        throw new Error("Provide at least one case count.");
      }
      const allocationSeedList = allocationSeeds
        .split(",")
        .map((value) => {
          if (!value.trim()) {
            throw new Error("Provide at least one resource-allocation seed.");
          }
          return parseInteger(value.trim(), "Allocation seed", 0);
        });
      if (new Set(allocationSeedList).size !== allocationSeedList.length) {
        throw new Error("Resource-allocation seeds must be unique.");
      }
      const magnitudesAsNumbers = Object.fromEntries(
        Object.entries(magnitudes).map(([key, value]) => {
          const number = Number(value);
          if (!Number.isFinite(number) || number <= 0) {
            throw new Error(`${key} must be a positive finite number.`);
          }
          return [key, number];
        })
      );
      payload = {
        cases: caseList,
        replicationRuns: parseInteger(replications, "Replications", 1),
        samplingSeed: parseInteger(samplingSeed, "Sampling seed", 0),
        simulationSeed: parseInteger(simulationSeed, "Simulation seed", 0),
        allocationSeeds: allocationSeedList,
        magnitudes: magnitudesAsNumbers,
      };
      if (method === "morris") {
        payload.trajectories = parseInteger(trajectories, "Trajectories", 1);
        payload.levels = parseInteger(levels, "Levels", 4);
      } else {
        payload.samples = parseInteger(sobolSamples, "Sobol samples", 2);
        if (gatewayDelta.trim() === "" || !Number.isFinite(Number(gatewayDelta))) {
          throw new Error(
            "Sobol requires the gateway step from a reference Morris design."
          );
        }
        payload.gatewayDelta = Number(gatewayDelta);
      }
    } catch (validationError) {
      setError(validationError.message);
      return;
    }

    const formData = new FormData();
    formData.append("bpmn", bpmnFile);
    formData.append("json", jsonFile);
    formData.append("method", method);
    formData.append("cases_list", JSON.stringify(payload.cases));
    formData.append("replication_runs", String(payload.replicationRuns));
    formData.append("seed", String(payload.samplingSeed));
    formData.append("simulation_seed", String(payload.simulationSeed));
    formData.append(
      "resource_allocation_seeds",
      JSON.stringify(payload.allocationSeeds)
    );
    formData.append("configuration_g", JSON.stringify(payload.magnitudes));
    formData.append("generate_only", String(generateOnly));
    formData.append("resume_completed_chunks", String(resume));
    if (runName.trim()) {
      formData.append("simulation_results_folder", runName.trim());
    }
    if (method === "morris") {
      formData.append("n_trajectories", String(payload.trajectories));
      formData.append("num_levels", String(payload.levels));
    } else {
      formData.append("n_samples", String(payload.samples));
      formData.append("calc_second_order", String(secondOrder));
      formData.append(
        "gateway_reference_morris_delta",
        String(payload.gatewayDelta)
      );
    }

    setLoading(true);
    setIsRunning(true);
    try {
      const response = await fetch(`${API_BASE}/simulate`, {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error ?? "Configuration G run failed.");
      }
      setResult(data);
    } catch (requestError) {
      setError(requestError.message || "Configuration G run failed.");
    } finally {
      setLoading(false);
      setIsRunning(false);
    }
  };

  return (
    <form className="space-y-6" onSubmit={handleSubmit}>
      <p className="text-sm text-gray-600">
        Upload a Prosimos BPMN/JSON pair. Configuration G always evaluates all
        six parameter groups using the selected magnitudes.
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-sm font-medium text-gray-700">
          BPMN model
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-2 text-sm"
            type="file"
            accept=".bpmn"
            onChange={(event) => setBpmnFile(event.target.files?.[0] ?? null)}
            required
          />
        </label>
        <label className="block text-sm font-medium text-gray-700">
          Prosimos JSON
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-2 text-sm"
            type="file"
            accept=".json,application/json"
            onChange={(event) => setJsonFile(event.target.files?.[0] ?? null)}
            required
          />
        </label>
      </div>

      <label className="block text-sm font-medium text-gray-700">
        Sampling method
        <select
          className="mt-2 block w-full rounded-lg border border-gray-300 bg-white p-3"
          value={method}
          onChange={(event) => setMethod(event.target.value)}
        >
          <option value="morris">Morris</option>
          <option value="sobol">Sobol</option>
        </select>
      </label>

      {method === "morris" ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-medium text-gray-700">
            Trajectories
            <input
              className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
              type="number"
              min="1"
              value={trajectories}
              onChange={(event) => setTrajectories(event.target.value)}
            />
          </label>
          <label className="text-sm font-medium text-gray-700">
            Sampling levels
            <input
              className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
              type="number"
              min="4"
              value={levels}
              onChange={(event) => setLevels(event.target.value)}
            />
          </label>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-medium text-gray-700">
            Sobol base sample size
            <input
              className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
              type="number"
              min="2"
              value={sobolSamples}
              onChange={(event) => setSobolSamples(event.target.value)}
            />
          </label>
          <label className="text-sm font-medium text-gray-700">
            Reference Morris gateway step
            <input
              className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
              type="number"
              min="0"
              step="any"
              value={gatewayDelta}
              onChange={(event) => setGatewayDelta(event.target.value)}
              required
            />
            <span className="mt-1 block text-xs font-normal text-gray-500">
              Generate a reference Morris design first; copy
              `reference_morris_delta` from its diagnostics.
            </span>
          </label>
          <label className="flex items-center gap-2 text-sm text-gray-700 sm:col-span-2">
            <input
              type="checkbox"
              checked={secondOrder}
              onChange={(event) => setSecondOrder(event.target.checked)}
            />
            Calculate second-order Sobol indices
          </label>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className="text-sm font-medium text-gray-700">
          Cases (comma-separated)
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            value={cases}
            onChange={(event) => setCases(event.target.value)}
            placeholder="3000"
          />
        </label>
        <label className="text-sm font-medium text-gray-700">
          Simulation replications
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            type="number"
            min="1"
            value={replications}
            onChange={(event) => setReplications(event.target.value)}
          />
        </label>
        <label className="text-sm font-medium text-gray-700">
          Sampling seed
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            type="number"
            min="0"
            value={samplingSeed}
            onChange={(event) => setSamplingSeed(event.target.value)}
          />
        </label>
        <label className="text-sm font-medium text-gray-700">
          Simulation seed
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            type="number"
            min="0"
            value={simulationSeed}
            onChange={(event) => setSimulationSeed(event.target.value)}
          />
        </label>
        <label className="text-sm font-medium text-gray-700">
          Resource-allocation seeds (comma-separated)
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            value={allocationSeeds}
            onChange={(event) => setAllocationSeeds(event.target.value)}
            placeholder="1, 7, 13, 29, 53, 97"
          />
        </label>
        <label className="text-sm font-medium text-gray-700">
          Output run name (optional)
          <input
            className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
            value={runName}
            onChange={(event) => setRunName(event.target.value)}
            placeholder="Automatically generated"
          />
        </label>
      </div>

      <details className="rounded-xl border border-gray-200 p-4">
        <summary className="cursor-pointer font-semibold text-gray-800">
          Configuration G perturbation magnitudes
        </summary>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(magnitudes).map(([key, value]) => (
            <label key={key} className="text-sm font-medium text-gray-700">
              {key}
              <input
                className="mt-2 block w-full rounded-lg border border-gray-300 p-3"
                type="number"
                min="0"
                step="any"
                value={value}
                onChange={(event) => updateMagnitude(key, event.target.value)}
              />
            </label>
          ))}
        </div>
      </details>

      <div className="space-y-3">
        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            checked={generateOnly}
            onChange={(event) => setGenerateOnly(event.target.checked)}
          />
          Generate configurations only (do not run Prosimos)
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            checked={resume}
            onChange={(event) => setResume(event.target.checked)}
          />
          Resume completed simulation chunks
        </label>
      </div>

      <button
        className="w-full rounded-xl bg-indigo-600 px-4 py-3 font-semibold text-white hover:bg-indigo-700 disabled:bg-gray-400"
        type="submit"
        disabled={loading}
      >
        {loading ? "Running Configuration G…" : "Run Configuration G"}
      </button>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}
      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <p className="font-semibold">{result.message}</p>
          <p className="mt-1">
            Run folder: <code>outputs/{result.run_folder}</code>
          </p>
          <p className="mt-1">
            Allocation seeds: {result.allocation_seeds.join(", ")}
          </p>
          {!result.generate_only && (
            <a
              className="mt-3 inline-block underline"
              href={`${API_BASE}/export?run_folder=${encodeURIComponent(result.run_folder)}`}
            >
              Download run bundle
            </a>
          )}
        </div>
      )}
    </form>
  );
}
