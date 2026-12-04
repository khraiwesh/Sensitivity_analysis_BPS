export default function InstructionsPanel() {
  return (
    <div className="space-y-5 rounded-2xl border border-gray-100 bg-white/90 p-6">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">
          Configuration G workflow
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-gray-700">
          Configuration G perturbs six BPS parameter groups while preserving
          the model's stochastic distributions: task-resource durations,
          arrival distributions, resource calendars, arrival calendars,
          gateway probabilities, and resource quantities.
        </p>
      </div>

      <ol className="list-decimal space-y-2 pl-5 text-sm text-gray-700">
        <li>
          Upload a Prosimos BPMN file together with its matching simulation JSON.
        </li>
        <li>
          Select Morris or Sobol, set cases, replication and random seeds, and
          retain the medium perturbation magnitudes unless a study specifies
          otherwise.
        </li>
        <li>
          Use generate-only mode to validate sampled configurations and
          `configuration_g_diagnostics.json` before an expensive simulation.
        </li>
        <li>
          Run Prosimos, then use the Sensitivity Analysis tab to compute indices
          for ACT (`cycle_time`), APT (`processing_time`), or AWT (`waiting_time`).
        </li>
        <li>
          Download the run bundle to retain generated configurations, KPI data,
          diagnostics and sensitivity outputs.
        </li>
      </ol>

      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        <p className="font-semibold">Sobol Configuration G</p>
        <p className="mt-1">
          Sobol requires a reference Morris gateway step. Generate a reference
          Morris design first and copy `reference_morris_delta` from its
          Configuration G diagnostics into the Sobol form.
        </p>
      </div>

      <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
        <p className="font-semibold">Recommended comparison settings</p>
        <p className="mt-1">
          Medium G, Morris T20, four levels, sampling seed 100, 3,000 cases,
          simulation seeds 100–102, and resource-allocation seeds 1, 7, 13, 29,
          53, and 97. K5 is supported but is not a universal stability
          guarantee.
        </p>
      </div>

      <p className="text-xs text-gray-500">
        Full input requirements, limitations and the corrected stability
        evidence are documented in the package README and
        `stability_results/Configuration_G_technical_report.md`.
      </p>
    </div>
  );
}
