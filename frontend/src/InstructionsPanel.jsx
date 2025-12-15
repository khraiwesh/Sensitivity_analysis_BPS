/**
 * InstructionsPanel
 * ------------------
 * Pure presentational component: no state, no side effects.
 */

export default function InstructionsPanel() {
  return (
    <div className="bg-white/90 rounded-2xl border border-gray-100 p-6 space-y-4">

      <h3 className="font-semibold text-gray-900">
        BPS Sensitivity Analysis Tool
      </h3>

      <p className="text-sm text-gray-600">
        <strong>Overview &amp; Usage</strong>
      </p>

      <p className="text-sm text-gray-600">
        The BPS Sensitivity Analysis Tool helps you understand how uncertainty in
        process parameters affects simulation results and KPIs.
        It combines process discovery, simulation, and sensitivity analysis into a single workflow.
      </p>

      <hr />

      <h4 className="font-medium text-gray-900">
        Workflow at a Glance
      </h4>

      <p className="text-sm text-gray-600">
        The tool consists of three modules, typically used in sequence:
      </p>

      <ol className="list-decimal list-inside text-sm text-gray-600 space-y-1">
        <li>
          <strong>SIMOD – Model Discovery</strong><br />
          Discover a BPMN model and parameters from an event log.
        </li>
        <li>
          <strong>Sampling &amp; Simulation</strong><br />
          Perturb parameters, run simulations, and compute KPIs.
        </li>
        <li>
          <strong>Sensitivity Analysis</strong><br />
          Quantify how much each parameter (or parameter group) influences the results.
        </li>
      </ol>

      <p className="text-sm text-gray-600">
        Each module can also be run independently.
      </p>

      <hr />

      <h4 className="font-medium text-gray-900">
        1. SIMOD – Model Discovery
      </h4>

      <p className="text-sm text-gray-600">
        Discovers a BPMN process model and its parameters from an event log.
      </p>

      <p className="text-sm text-gray-600 font-medium">
        Event Log Requirements
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li><code>case_id</code></li>
        <li><code>activity</code></li>
        <li><code>resource</code></li>
        <li><code>start_time</code></li>
        <li><code>end_time</code></li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
        Outputs
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>A BPMN model</li>
        <li>A parameters JSON file</li>
      </ul>

      <p className="text-sm text-gray-600">
        Saved under:
      </p>

      <pre className="bg-gray-50 text-sm p-2 rounded">
output/simod_outputs/{`{folder_name}`}
      </pre>

      <p className="text-sm text-gray-600">
        If no folder name is provided, it is created automatically.
      </p>

      <p className="text-sm text-gray-600 font-medium">
        Current Setup
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>SIMOD version: 5.1.6</li>
        <li>Calendars: Crisp (discrete)</li>
        <li>Extraneous delays: Disabled</li>
        <li>Model discovery includes optimization</li>
        <li>No test log or model evaluation is performed</li>
      </ul>

      <p className="text-sm text-gray-600">
        More information:
        <br />
        <a
          href="https://simod.readthedocs.io/en/latest/index.html"
          className="text-blue-600 underline"
          target="_blank"
          rel="noreferrer"
        >
          https://simod.readthedocs.io/en/latest/index.html
        </a>
      </p>

      <hr />

      <h4 className="font-medium text-gray-900">
        2. Sampling &amp; Simulation
      </h4>

      <p className="text-sm text-gray-600">
        Uses the BPMN model and parameters JSON to perform sampling and run simulations.
      </p>

      <p className="text-sm text-gray-600 font-medium">
        Sampling
      </p>

      <p className="text-sm text-gray-600">
        Sampling means systematically perturbing parameters within their defined ranges.
        Each sampled configuration is simulated and KPIs are stored for analysis.
      </p>

      <hr />

      <h4 className="font-medium text-gray-900">
        Sensitivity Analysis Methods
      </h4>

      <p className="text-sm text-gray-600 font-medium">
        Sobol (Global Sensitivity Analysis)
      </p>

      <p className="text-sm text-gray-600">
        Sobol measures how parameters influence output variance across the full parameter space.
      </p>

      <p className="text-sm text-gray-600 font-medium">
        Computed indices:
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>First-order (S₁): Direct effect of a single parameter.</li>
        <li>Total-order (Sₜ): Overall importance, including interactions.</li>
        <li>Second-order (Sᵢⱼ) (optional): Interaction effects between parameter pairs.</li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
        Number of samples
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>Determines how many model evaluations are required to estimate global sensitivity indices</li>
        <li>Controls accuracy</li>
        <li>Should be a power of 2</li>
        <li>Runtime increases linearly with number of samples</li>
      </ul>

      <hr />

      <p className="text-sm text-gray-600 font-medium">
        Morris (Local Sensitivity Analysis)
      </p>

      <p className="text-sm text-gray-600">
        Morris is a computationally cheaper method for identifying influential parameters with first order effects only.
      </p>

      <p className="text-sm text-gray-600 font-medium">
          Trajectories
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          Number of random paths through the parameter space<br />
        </li>
        <li>
          Each trajectory is one path where parameters are changed one at a time<br />
        </li>
        <li>
          More trajectories → more reliable results
        </li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
          Levels
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          This defines the grid on which parameters can move within their range<br />
        </li>
        <li>
          Affects resolution and slightly affects runtime
        </li>
      </ul>

      <hr />

      <h4 className="font-medium text-gray-900">
        Simulation Settings
      </h4>

      <h5 className="font-medium text-gray-800">
        Number of Cases
      </h5>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>One case = one full process execution</li>
        <li>Controls the number of simulated arrivals</li>
        <li>More cases → smoother KPIs, less noise</li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
        Recommendation:
      </p>

      <p className="text-sm text-gray-600">
        Use the same number of cases as in the original event log.
      </p>

      <h5 className="font-medium text-gray-800">
        Monte Carlo Runs
      </h5>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>Repeats simulations to average out randomness</li>
        <li>More runs → more stable KPIs</li>
        <li>Runtime increases linearly</li>
      </ul>

      <h5 className="font-medium text-gray-800">
        Seed
      </h5>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>Ensures reproducibility of sampling and sensitivity analysis</li>
        <li>
          However, the simulation engine (Prosimos) does not use a seed
          <br />
          → Run-to-run variations may remain
        </li>
      </ul>

      <hr />

      <h4 className="font-medium text-gray-900">
        Analysis Scope
      </h4>

      <p className="text-sm text-gray-600">
        Defines what counts as a dimension in sensitivity analysis.
      </p>

      <p className="text-sm text-gray-600">
        Examples:
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          Parameter groups (e.g. resources, gateways)
          <br />
          → Dimensions = number of groups
        </li>
        <li>
          Individual parameters (e.g. gateway 1, gateway 2 etc.)
          <br />
          → Dimensions = number of parameters
        </li>
      </ul>

      <p className="text-sm text-gray-600">
        More dimensions → longer runtime.
      </p>

      <hr />

      <h4 className="font-medium text-gray-900">
        Runtime Intuition
      </h4>

      <h5 className="font-medium text-gray-800">
        Sobol
      </h5>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          Runtime grows linearly with:
          <ul className="list-disc list-inside ml-4">
            <li>number of dimensions (D)</li>
            <li>samples (N)</li>
            <li>cases (C)</li>
            <li>Monte Carlo runs (M)</li>
          </ul>
        </li>
        <li>Enabling second-order effects roughly doubles runtime</li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
        Formula (simplified):
      </p>

      <pre className="bg-gray-50 text-sm p-2 rounded">
        Runtime ~ N × (D + 2) × C × M
      </pre>

      <h5 className="font-medium text-gray-800">
        Morris
      </h5>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          Runtime grows linearly with:
          <ul className="list-disc list-inside ml-4">
            <li>number of dimensions (D)</li>
            <li>trajectories (r)</li>
            <li>cases (C)</li>
            <li>Monte Carlo runs (M)</li>
          </ul>
        </li>
        <li>Significantly cheaper than Sobol</li>
      </ul>

      <p className="text-sm text-gray-600 font-medium">
        Formula (simplified):
      </p>

      <pre className="bg-gray-50 text-sm p-2 rounded">
        Runtime ~ r × (D + 1) × C × M
      </pre>

      <hr />

      <h4 className="font-medium text-gray-900">
        Outputs &amp; Results
      </h4>

      <p className="text-sm text-gray-600">
        All results are stored under:
      </p>

      <pre className="bg-gray-50 text-sm p-2 rounded">
        output/simulation_and_sensitivity_analysis_outputs/{`{folder_name}`}
      </pre>

      <p className="text-sm text-gray-600">
        Contents include:
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>
          <code>user_config.json</code> : Run configuration summary
        </li>
        <li>
          <code>samples/</code> : Sampled parameter values
        </li>
        <li>
          <code>simulation_results/</code> : Computed KPIs
        </li>
        <li>
          <code>sensitivity_analysis_inputs/</code> : Inputs used for analysis
        </li>
      </ul>

      <hr />

      <h4 className="font-medium text-gray-900">
        3. Sensitivity Analysis &amp; Visualization
      </h4>

      <p className="text-sm text-gray-600">
        In the final step, you can:
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>Select a simulation results folder</li>
        <li>Choose a KPI and statistic</li>
        <li>Run sensitivity analysis</li>
        <li>Visualize the results</li>
      </ul>

      <p className="text-sm text-gray-600">
        If no folder is selected, the latest run is used automatically.
      </p>

      <p className="text-sm text-gray-600 font-medium">
        Notes
      </p>

      <ul className="list-disc list-inside text-sm text-gray-600">
        <li>Sensitivity analysis currently supports process-level KPIs</li>
        <li>
          Simulation outputs also include case-, task-, and resource-level KPIs
          for advanced analysis
        </li>
      </ul>

      <p className="text-sm text-gray-600">
        Results are saved under:
      </p>

      <pre className="bg-gray-50 text-sm p-2 rounded">
        .../{`{simulation_results_folder}`}/sensitivity_analysis_outputs/{`{analysis_run}`}
      </pre>

    </div>
  );
}
