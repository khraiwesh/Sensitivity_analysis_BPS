# CallCenter stability results

Role: selected dataset.

Experiment settings: [`experiment_settings.json`](experiment_settings.json).
Allocation-aware T20/K3 indices: [`allocation_aware_indices.csv`](allocation_aware_indices.csv).
Consolidated table: [`five_dataset_indices.csv`](../five_dataset_indices.csv).
Machine-readable artifact hashes and source namespace: [`analysis_provenance.json`](analysis_provenance.json).

## Included analysis outputs

- `analysis/T20_K3/allocation_aware_indices.csv`
- `analysis/T20_K3/morris_statistics.csv`
- `analysis/T20_K3/provenance.csv`
- `analysis/T20_K3/ranking_comparisons.csv`
- `analysis/T20_K3/resource_realizations.csv`
- `analysis/T20_K3/summary.json`

Runtime benchmark measurements are included in `runtime_benchmarks/summary.json`; the full K3 campaign outputs and generated profiles remain external.

Raw generated configurations, simulation traces, and pair caches are not bundled. See the [technical report](../../Configuration_G_technical_report.md) and [`../archive_manifest.json`](../../archive_manifest.json) for experiment context and external archive requirements.
