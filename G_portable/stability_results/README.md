# Stability results

This folder contains portable corrected aggregate analysis outputs and the
evidence available for the standalone package. Some copied development
per-profile CSVs are intentionally preserved with historical, pre-correction
scores; see the correction-status note below before using those detailed files.

- [`Configuration_G_technical_report.md`](Configuration_G_technical_report.md)
  is the final technical report.
- `selected/` contains the five selected datasets: ACR
  (`ACR_ConsultaDataMining201618`), BPIC 2017, BPIC 2012, Sepsis, and
  CallCenter. Each dataset folder includes settings, allocation-aware indices,
  machine-readable analyses, and portable provenance.
- `selected/Academic_Credentials_NOT_EVALUATED/` identifies Academic
  Credentials as a separate, unevaluated alternative model; it is not the ACR
  model used in the selected results.
- `supplementary/` retains BPIC 2013 and Production, separate from the selected
  five.
- `selected/five_dataset_indices.csv` contains the final allocation-averaged
  T20/K3 table (90 rows). `supplementary/supplementary_final_indices.csv`
  contains the supplementary allocation-averaged table (36 rows).
- [`selected/corrected_development_morris_score_comparison.csv`](selected/corrected_development_morris_score_comparison.csv)
  contains the historical and corrected Morris score/rank rows for the audited
  ACR and BPIC 2017 allocation and perturbation-range campaigns.
- [`reconciliation/experiment1_current_3000/report.md`](reconciliation/experiment1_current_3000/report.md)
  records the offline comparison of the corrected results with the current
  3,000-case ACR and BPIC 2017 outputs. Its companion CSVs retain pair-level
  KPI comparisons and the matched Morris index comparisons.
- [`experiment2_replication/report.md`](experiment2_replication/report.md)
  documents the offline all-seed-subset replication analysis for K1/K2/K3/K5
  and K8 reference coverage, including KPI precision, tie-aware ranking
  stability, index magnitudes, process context, and practical guidance.
- [`reconciliation/trajectory_summary_reconciliation/report.md`](reconciliation/trajectory_summary_reconciliation/report.md)
  documents the offline audit of ACR and BPIC 2017 Morris trajectory summaries,
  including the corrected combined comparison table, tolerance-aware stability,
  cross-design-seed results, and validation of earlier corrected summaries.
- `reproduction/experiment_matrix.csv` records the evaluated settings.
  `../scripts/build_stability_indexes.py` rebuilds the two consolidated
  machine-readable tables from the packaged per-dataset index files.
- `provenance/` records source fingerprints and model checksums without
  machine-specific filesystem paths.

The superseded five-dataset consolidation is preserved at
`supplementary/superseded/previous_five_dataset_indices.csv`; it includes
BPIC 2013 and Production in place of Sepsis and CallCenter and must not be used
as the final selected-five table.

Raw simulation outputs and generated-configuration caches are not bundled.
They are large and remain dependent on a separately provisioned archive;
`archive_manifest.json` lists the known namespaces, sizes, gaps, and checksum
requirements. Curated analyses are included, but they are not a substitute for
the raw archive.

**Correction status:** the copied ACR and BPIC 2017
`morris_statistics.csv`, `mu_star_comparisons.csv`, and
`ranking_comparisons.csv` files for the allocation/replication and
perturbation-range campaigns were verified against the historical side of the
offline audit. Preserve them as historical artifacts; do not cite them as
corrected scores or rankings. Other copied KPI-derived comparison files in
those campaign folders have not been replaced by corrected per-profile
outputs; use them only when their historical status is appropriate. The
input-only allocation/realized-perturbation and pair-provenance files are
separate from KPI accounting. The corrected comparison table above is
authoritative for the audited `mu*` values and ranks. In addition, the
packaged `selected/morris_kpi_robustness_comparisons.csv` contains trajectory
comparison fields; 80 fields were found inconsistent with the reconstructed
corrected mean-KPI indices. Preserve the source unchanged and use
[`reconciliation/trajectory_summary_reconciliation/morris_kpi_robustness_comparisons_reconciled.csv`](reconciliation/trajectory_summary_reconciliation/morris_kpi_robustness_comparisons_reconciled.csv)
for corrected trajectory comparisons. The saved T20/T40/T80 indices and four
trajectory-convergence summary files validated against the same corrected
mean-KPI accounting. The exact producer defect for the inconsistent packaged
fields could not be established from retained code or provenance. The
technical report's trajectory statements and summary cells in Sections 9.4,
9.5, and 17.5 have been reconciled to those corrected artifacts; the original
combined table and all historical fields remain unchanged. The report now
distinguishes directional relative-error means, symmetric median/P90 changes,
maximum individual differences, and averages of per-design maxima.

Reproducibility remains limited by the unavailable producer code for the
inconsistent combined-table fields, the lack of a separately retained T10
statistics file (T10 was reconstructed from corrected traces and nested T80
designs), and external raw simulation/configuration archives. Sepsis Stage 0
configuration, raw case/event, and separate KPI artifacts were not found in
the inspected roots; its detailed execution and baseline values cannot be
independently recomputed from this package. The reconciliation is offline:
no simulations were launched and Configuration G was not modified.
