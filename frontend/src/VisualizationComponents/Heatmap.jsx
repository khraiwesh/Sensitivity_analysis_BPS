import React from "react";

/**
 * Heatmap
 * -------
 * Renders one upper-triangular S2 heatmap per `cases` value (no diagonal).
 * Input rows are expected like: { cases, group_i, group_j, S2, S2_conf }.
 */
const Heatmap = ({ data }) => {
  if (!data || data.length === 0) {
    return (
      <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm text-gray-700">
        No data available for heatmap.
      </div>
    );
  }

  // --- helpers ---
  const uniq = (arr) => Array.from(new Set(arr));

  const fmt = (v) =>
    typeof v === "number" && Number.isFinite(v) ? v.toFixed(3) : "n/a";

  // Symmetric key so (i,j) == (j,i) for lookup
  const pairKey = (a, b) => (a < b ? `${a}__${b}` : `${b}__${a}`);

  // Color scale (diverging): negative -> blue, positive -> red, 0 -> white
  const makeColor = (val, maxAbs) => {
    if (val == null || !Number.isFinite(val) || maxAbs <= 0) return "transparent";
    const t = Math.min(1, Math.abs(val) / maxAbs); // 0..1
    const light = 95 - t * 45; // 95..50
    const hue = val >= 0 ? 5 : 215; // red-ish vs blue-ish
    return `hsl(${hue}, 70%, ${light}%)`;
  };

  // --- group by cases ---
  const casesList = uniq(data.map((d) => d.cases)).sort((a, b) => b - a); // decreasing
  const allGroups = uniq(
    data.flatMap((d) => [d.group_i, d.group_j]).filter(Boolean)
  ).sort((a, b) => a.localeCompare(b));

  // Global max abs for consistent coloring across all heatmaps
  const maxAbs = Math.max(
    0,
    ...data.map((d) => (Number.isFinite(d.S2) ? Math.abs(d.S2) : 0))
  );

  // Build per-case lookup map: key -> row
  const byCasesLookup = {};
  casesList.forEach((c) => {
    const m = new Map();
    data
      .filter((d) => d.cases === c)
      .forEach((d) => {
        m.set(pairKey(d.group_i, d.group_j), d);
      });
    byCasesLookup[c] = m;
  });

  // Custom tooltip (simple absolute-positioned div)
  const [tip, setTip] = React.useState(null);

  const onCellEnter = (evt, payload) => {
    const rect = evt.currentTarget.getBoundingClientRect();
    setTip({
      x: rect.right + 12,
      y: rect.top,
      ...payload,
    });
  };
  const onCellLeave = () => setTip(null);

  return (
    <div className="mt-8 space-y-8 relative">
      <h3 className="text-sm font-semibold text-gray-900">
        Sobol Second Order Effects Heatmaps (S2)
      </h3>
      <p className="text-xs text-gray-600">
        Upper-triangular matrix per <code className="font-mono">cases</code>.
        Cell value = S2.
      </p>

      {/* tooltip */}
      {tip && (
        <div
          className="fixed z-50 rounded-lg border bg-white px-3 py-2 text-xs shadow-md"
          style={{ left: tip.x, top: tip.y, maxWidth: 280 }}
        >
          <div className="font-semibold mb-1">Cases: {tip.cases}</div>
          <div className="flex justify-between gap-4">
            <span className="text-gray-600">Pair</span>
            <span className="font-mono">{tip.i} × {tip.j}</span>
          </div>
          <div className="flex justify-between gap-4">
            <span className="text-gray-600">S2</span>
            <span className="font-mono">{fmt(tip.s2)}</span>
          </div>
          <div className="flex justify-between gap-4">
            <span className="text-gray-600">S2_conf</span>
            <span className="font-mono">{fmt(tip.s2conf)}</span>
          </div>
        </div>
      )}

      {casesList.map((casesVal) => {
        const lookup = byCasesLookup[casesVal];

        return (
          <div
            key={casesVal}
            className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
          >
            <div className="mb-3 flex items-baseline justify-between">
              <h4 className="text-sm font-semibold text-gray-900">
                Cases: {casesVal}
              </h4>
              <div className="text-[11px] text-gray-500">
                Color scale: ±{maxAbs.toFixed(3)}
              </div>
            </div>

            {/* heatmap grid */}
            <div className="overflow-auto">
              <div
                className="grid"
                style={{
                  gridTemplateColumns: `180px repeat(${allGroups.length}, minmax(42px, 1fr))`,
                  gap: "6px",
                  minWidth: 180 + allGroups.length * 48,
                }}
              >
                {/* top-left empty */}
                <div />

                {/* column headers */}
                {allGroups.map((g) => (
                  <div
                    key={`col_${casesVal}_${g}`}
                    className="text-[10px] text-gray-600 font-medium truncate text-center"
                    title={g}
                  >
                    {g}
                  </div>
                ))}

                {/* rows */}
                {allGroups.map((rowG, i) => (
                  <React.Fragment key={`row_${casesVal}_${rowG}`}>
                    {/* row header */}
                    <div
                      className="text-[10px] text-gray-600 font-medium truncate pr-2"
                      title={rowG}
                    >
                      {rowG}
                    </div>

                    {/* cells */}
                    {allGroups.map((colG, j) => {
                      // upper triangular only, and hide diagonal:
                      // show cell when j > i
                      if (j <= i) {
                        return (
                          <div
                            key={`cell_${casesVal}_${rowG}_${colG}`}
                            className="h-10 rounded-md"
                          />
                        );
                      }

                      const rec = lookup.get(pairKey(rowG, colG));
                      const s2 = rec?.S2;
                      const s2conf = rec?.S2_conf;

                      const bg = makeColor(s2, maxAbs);

                      return (
                        <div
                          key={`cell_${casesVal}_${rowG}_${colG}`}
                          className="h-10 rounded-md border border-gray-200 flex items-center justify-center text-[10px] font-mono cursor-default"
                          style={{ backgroundColor: bg }}
                          onMouseEnter={(e) =>
                            onCellEnter(e, {
                              cases: casesVal,
                              i: rowG,
                              j: colG,
                              s2,
                              s2conf,
                            })
                          }
                          onMouseLeave={onCellLeave}
                          title={rec ? `S2=${fmt(s2)} | conf=${fmt(s2conf)}` : "no data"}
                        >
                          {rec ? fmt(s2) : ""}
                        </div>
                      );
                    })}
                  </React.Fragment>
                ))}
              </div>
            </div>

            {/* little legend */}
            <div className="mt-4 flex items-center gap-3 text-[11px] text-gray-600">
              <span className="font-medium">Legend</span>
              <div className="flex items-center gap-2">
                <span>negative</span>
                <span
                  className="inline-block h-3 w-10 rounded"
                  style={{ background: "hsl(215, 70%, 60%)" }}
                />
                <span
                  className="inline-block h-3 w-10 rounded border border-gray-200"
                  style={{ background: "hsl(0, 0%, 98%)" }}
                />
                <span
                  className="inline-block h-3 w-10 rounded"
                  style={{ background: "hsl(5, 70%, 60%)" }}
                />
                <span>positive</span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default Heatmap;
