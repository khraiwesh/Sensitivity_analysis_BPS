# Standalone verification

## Environment and scope

Verification was performed from the `Configuration_G` package using a
dedicated Python 3.11 virtual environment and the package's pinned Prosimos
2.0.6 / pix-framework 0.13.17 dependencies. The Python process and smoke
configuration resolved source, model, and output paths from this package; no
imports from the historical project were required. This was an isolated
environment on the same workstation, not a clean second computer.

No full stability experiment was rerun.

## Results

| Check | Result | Evidence / limitation |
|---|---|---|
| Backend unit tests | Passed: 67 tests. | `python -m unittest discover -s backend\tests` in the dedicated environment. |
| Prosimos end-to-end smoke | Passed: 14 Morris configurations × 10 cases = 140 simulated cases; no recorded simulation failures. | Quick example run generated ACT, APT, and AWT sensitivity outputs. It is an integration smoke fixture, not evidence that all six groups are meaningfully perturbable for every model. |
| Configuration G calendar regression | Passed. | The synthetic baseline calendar had 40 slots; generated levels were 32, 35, 38, and 40, preserving all baseline slots at full retention. |
| KPI pipeline integration | Passed. | The package loader found case-count-specific nested process-KPI files and mapped `count` to `num_cases` for sensitivity analysis. |
| Flask/UI and export | Passed for tested flows. | Health and UI routes returned HTTP 200; Morris analysis completed; export returned a ZIP with 33 files including sensitivity outputs. Landing page and sampling/sensitivity forms rendered in the browser. |
| Frontend lint and production build | Passed. | Vite emitted a bundle-size advisory (>500 kB); build output is retained at `frontend/dist` because Flask serves it at runtime. |
| Stability-results tables | Passed after packaging correction. | Final selected allocation-aware table: 90 rows (five datasets × three KPIs × six parameter groups). Supplementary table: 36 rows (BPIC 2013 and Production). The former 5,886-row table is preserved only as an explicitly superseded legacy comparison. |
| Final offline reconciliation | Passed on saved artifacts; no simulations rerun. | All 840 matched ACR/BPIC 2017 pairs match exactly for case-level ACT/APT/AWT, and all 144 corrected/current Morris index comparisons have matching ranks. The copied per-profile `morris_statistics.csv`, `mu_star_comparisons.csv`, and `ranking_comparisons.csv` files remain historical; corrected score comparisons and reconciliation outputs are separately retained under `reconciliation/` and `selected/`. |
| Local paths, links, and checksums | Passed. | `python scripts\verify_stability_artifacts.py` validates selected/supplementary row shapes, the preserved legacy table, packaged analysis hashes, CallCenter model hashes, local Markdown links, and package-manifest hashes. |

## Not verified or not included

- SIMOD discovery and a complete browser-based upload-to-results workflow were
  not run end to end.
- Sobol has implementation-level and focused validation, but no complete
  Prosimos Sobol campaign or cross-dataset stability experiment was run.
- BIMP execution is not included in this standalone package.
- Raw historical simulation traces, generated configuration archives, and
  pair caches are external; the package does not independently reproduce
  historical runs without the separately archived artifacts and exact model
  inputs.
- Sepsis Stage 0 raw configurations, simulation results, and processed KPI
  files were unavailable and are not reconstructed.
- Redistribution rights for the historical ACR, BPIC, Sepsis, and other
  external model files were not established. Only the CallCenter model pair
  is bundled under the declared Apache-2.0 source license.
- The source archive has no stable retrieval URI yet. See
  [`archive_manifest.json`](archive_manifest.json) and
  [`../models/model_manifest.json`](../models/model_manifest.json).
- The package inventory is in [`../package_manifest.json`](../package_manifest.json);
  it excludes this self-referential manifest from its own hash list.

The tested environment demonstrates that the standalone implementation and
included smoke model operate without importing the historical project. It
does not establish cross-machine compatibility, equivalence with BIMP, or
reproducibility of the external historical campaign caches.
