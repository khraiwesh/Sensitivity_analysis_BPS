import BumpChart from "./VisualizationComponents/BumpChart";

const Visualization = ({
  is_sobol,
  is_groups,
  calc_second_order, // currently unused, but kept for future
  sobol_results_first_and_total_order,
  sobol_results_second_order, // currently unused
  morris_results_first_order,
}) => {
  // --------------------------------------------
  // Non-group mode → no bump chart
  // --------------------------------------------

  if (!is_groups) {
    if (is_sobol) {
      return (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold mb-1">Sobol analysis (non-group mode)</p>
          <p>
            The bump chart is only available for{" "}
            <code className="font-mono">group</code>-based total order effects.
            No group-level aggregation was detected for this analysis.
          </p>
        </div>
      );
    }

    return (
      <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
        <p className="font-semibold mb-1">Morris analysis (non-group mode)</p>
        <p>
          The bump chart is only available for{" "}
          <code className="font-mono">group</code>-based Morris μ* effects. No
          group-level aggregation was detected for this analysis.
        </p>
      </div>
    );
  }

  // --------------------------------------------
  // Group mode → choose Sobol vs Morris
  // --------------------------------------------

  const dataForChart = is_sobol
    ? sobol_results_first_and_total_order
    : morris_results_first_order;

  if (!dataForChart || dataForChart.length === 0) {
    return (
      <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700">
        {is_sobol
          ? "No Sobol results available."
          : "No Morris results available."}
      </div>
    );
  }

  const groupField = is_sobol ? "group" : "name";
  const valueField = is_sobol ? "ST" : "mu_star";

  const title = is_sobol
    ? "Sobol Total Order Effects Bump Chart"
    : "Morris First Order Effecs Bump Chart";

  const effectLabel = is_sobol
    ? "total order effects (ST)"
    : "first order effects (mu_star)";

  return (
    <BumpChart
      data={dataForChart}
      groupField={groupField}
      valueField={valueField}
      isSobol={is_sobol}
      title={title}
      effectLabel={effectLabel}
    />
  );
};

export default Visualization;
